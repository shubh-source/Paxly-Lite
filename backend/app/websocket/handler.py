from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from datetime import datetime, timedelta, timezone
from sqlalchemy.future import select
from sqlalchemy import or_
from sqlalchemy.ext.asyncio import AsyncSession
from jose import JWTError, jwt
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.orm import User, Message, CallLog, Note
from app.websocket.manager import manager
from app.services.push_service import push_service
from app.core.encryption import encrypt_data, decrypt_data
import asyncio, json, uuid, logging

logger = logging.getLogger(__name__)

router = APIRouter(tags=["WebSocket"])

async def get_user_from_token(token: str, db: AsyncSession):
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id = payload.get("sub")
        if not user_id: return None
        result = await db.execute(select(User).filter(User.id == user_id))
        return result.scalars().first()
    except Exception: return None

last_presence_touch = {}
active_watch_parties = {}
_background_tasks = set()

@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    
    # Wait for the first authentication payload
    try:
        auth_msg = await websocket.receive_text()
        auth_payload = json.loads(auth_msg)
        if auth_payload.get("type") != "auth":
            await websocket.close(code=4001, reason="Expected auth message first")
            return
            
        token = auth_payload.get("token")
        if not token:
            await websocket.close(code=4001, reason="Unauthorized")
            return
            
    except Exception as e:
        await websocket.close(code=4001, reason="Invalid auth format")
        return

    user_id = None
    space_id = None
    partner_id = None
    partner_name = "Your partner"
    try:
        async with AsyncSessionLocal() as db:
            user = await get_user_from_token(token, db)
            if not user:
                await websocket.close(code=4001, reason="Unauthorized")
                return

            from app.api.routes.chat import resolve_and_sync_space
            space, partner = await resolve_and_sync_space(user, db)
            space_id = str(space.id)
            user_id = str(user.id)
            user_name = user.name or "Partner"
            partner_id = str(partner.id) if partner else (str(user.partner_id) if user.partner_id else None)
            if not partner_id and space:
                cand_partner = space.user2_id if str(space.user1_id) == user_id else space.user1_id
                if cand_partner:
                    partner_id = str(cand_partner)

            if partner and partner.name:
                partner_name = partner.name
            elif partner_id:
                p_res = await db.execute(select(User).filter(User.id == partner_id))
                p_user = p_res.scalars().first()
                if p_user and p_user.name:
                    partner_name = p_user.name

        await manager.connect(websocket, space_id, user_id)
        last_presence_touch[user_id] = datetime.utcnow()

        # Notify partner immediately that this user entered the space!
        await manager.send_to_space(space_id, {
            "type": "presence", "user_id": user_id, "online": True, "user_name": user_name
        }, exclude_user=user_id)

        # Check if partner is already online and notify this connecting socket immediately!
        if partner_id and manager.is_partner_online(space_id, user_id):
            try:
                await websocket.send_json({
                    "type": "presence", "user_id": partner_id, "online": True, "user_name": partner_name
                })
            except Exception:
                pass

        while True:
            data = await websocket.receive_text()
            try:
                payload = json.loads(data)
            except Exception:
                continue
            
            if not isinstance(payload, dict):
                continue
                
            p_type = payload.get("type")
            
            try:
                if p_type == "chat_message":
                    raw_text = payload.get("text", "")
                    encrypted_text = encrypt_data(raw_text)
                    temp_id = payload.get("temp_id")
                    now_ts = datetime.utcnow()
                    msg_id = str(uuid.uuid4())
                    msg_type = payload.get("message_type", "text")
                    media_url = payload.get("media_url")
                    is_once = payload.get("is_once_view", False)
                    v_limit = payload.get("view_limit", 1)
                    reply_id = payload.get("reply_to_id")

                    # Fast in-memory & database deduplication: if already processed via WebSocket/REST, echo existing immediately
                    if temp_id:
                        cached_msg = manager.get_processed_message(space_id, temp_id)
                        if not cached_msg:
                            async with AsyncSessionLocal() as db:
                                d_res = await db.execute(
                                    select(Message).filter(
                                        Message.couple_space_id == space_id,
                                        Message.temp_id == temp_id
                                    )
                                )
                                existing_m = d_res.scalars().first()
                                if existing_m:
                                    from app.api.routes.chat import safe_parse_reactions
                                    text_val = existing_m.text or ""
                                    try:
                                        text_val = decrypt_data(text_val)
                                    except Exception:
                                        pass
                                    cached_msg = {
                                        "type": "chat_message",
                                        "id": str(existing_m.id),
                                        "temp_id": temp_id,
                                        "sender_id": existing_m.sender_id,
                                        "sender_name": existing_m.sender_name,
                                        "message_type": existing_m.message_type or "text",
                                        "text": text_val,
                                        "media_url": existing_m.media_url,
                                        "reactions": safe_parse_reactions(existing_m.reactions),
                                        "is_once_view": existing_m.is_once_view,
                                        "view_limit": existing_m.view_limit,
                                        "views_used": existing_m.views_used,
                                        "reply_to_id": existing_m.reply_to_id,
                                        "timestamp": existing_m.timestamp.isoformat() + "Z" if existing_m.timestamp else now_ts.isoformat() + "Z"
                                    }
                                    manager.record_processed_message(space_id, temp_id, cached_msg)
                        if cached_msg:
                            try:
                                await websocket.send_json(cached_msg)
                            except Exception:
                                pass
                            continue

                    # Persist to database inside a transaction and commit BEFORE broadcasting (guarantees zero message loss)
                    valid_reply_id = reply_id
                    try:
                        async with AsyncSessionLocal() as db:
                            # Validate reply reference strictly within current space
                            if reply_id:
                                rep_res = await db.execute(
                                    select(Message.id).filter(
                                        Message.id == reply_id,
                                        Message.couple_space_id == space_id
                                    )
                                )
                                if not rep_res.scalar():
                                    try:
                                        await websocket.send_json({
                                            "type": "chat_message_error",
                                            "temp_id": temp_id,
                                            "message": "Referenced reply message not found in your couple space."
                                        })
                                    except Exception:
                                        pass
                                    continue

                            msg = Message(
                                id=msg_id, couple_space_id=space_id, sender_id=user_id,
                                sender_name=user_name,
                                message_type=msg_type, text=encrypted_text,
                                media_url=media_url, is_once_view=is_once,
                                view_limit=v_limit, timestamp=now_ts,
                                reply_to_id=valid_reply_id,
                                temp_id=temp_id
                            )
                            # Auto-save audio to voice notes
                            if msg.media_url and not msg.is_once_view and msg.message_type == "audio":
                                from app.models.orm import VoiceNote
                                vn = VoiceNote(
                                    id=str(uuid.uuid4()),
                                    couple_space_id=space_id,
                                    sender_id=user_id,
                                    url=msg.media_url,
                                    filename="voice_note.webm",
                                    custom_name="Chat Whisper",
                                    size=0,
                                    created_at=now_ts
                                )
                                db.add(vn)

                            # Auto-save non-ephemeral images and videos to couple's Memory Vault
                            if msg.media_url and not msg.is_once_view and msg.message_type in ("image", "video"):
                                from app.models.orm import Memory
                                mem = Memory(
                                    id=str(uuid.uuid4()),
                                    couple_space_id=space_id,
                                    title="Chat Photo" if msg.message_type == "image" else "Chat Video",
                                    description=raw_text or "",
                                    date=now_ts.strftime("%Y-%m-%d"),
                                    image_url=msg.media_url,
                                    created_by=user_id,
                                    created_at=now_ts
                                )
                                db.add(mem)

                            db.add(msg)
                            await db.commit()
                    except Exception as db_err:
                        logger.error(f"Failed to persist chat message: {db_err}")
                        try:
                            await websocket.send_json({
                                "type": "chat_message_error",
                                "temp_id": temp_id,
                                "message": "Failed to persist message to database"
                            })
                        except Exception:
                            pass
                        continue

                    broadcast_data = {
                        "type": "chat_message", 
                        "id": msg_id, 
                        "temp_id": temp_id,
                        "sender_id": user_id, 
                        "sender_name": user_name,
                        "message_type": msg_type, 
                        "text": raw_text, 
                        "media_url": media_url, 
                        "reactions": {},
                        "is_once_view": is_once,
                        "view_limit": v_limit,
                        "views_used": 0,
                        "reply_to_id": valid_reply_id,
                        "timestamp": now_ts.isoformat() + "Z"
                    }

                    if temp_id:
                        manager.record_processed_message(space_id, temp_id, broadcast_data)

                    # 1. IMMEDIATE DIRECT ACK TO SENDER (Zero wait, <10ms)
                    try:
                        await websocket.send_json(broadcast_data)
                    except Exception as ack_err:
                        logger.warning(f"Failed to ACK sender: {ack_err}")

                    # 2. CONFIRMED REAL-TIME BROADCAST TO PARTNER (<10ms)
                    try:
                        await manager.send_to_space(space_id, broadcast_data, exclude_socket=websocket)
                        partner_sockets_in_space = manager.spaces.get(space_id, {}).get(partner_id)
                        if partner_id and not partner_sockets_in_space:
                            await manager.send_to_user(partner_id, broadcast_data, exclude_socket=websocket)
                    except Exception as bcast_err:
                        logger.warning(f"Failed to broadcast to partner: {bcast_err}")

                    # 2b. Native Web Push to wake up partner's device if locked/offline
                    if partner_id:
                        async def _send_chat_push():
                            try:
                                await push_service.send_push_to_user(
                                    user_id=partner_id,
                                    title=f"{user_name or 'Partner'} ❤️",
                                    body="Sent you an encrypted message",
                                    url="/chat"
                                )
                            except Exception:
                                pass
                        t_push = asyncio.create_task(_send_chat_push())
                        _background_tasks.add(t_push)
                        t_push.add_done_callback(_background_tasks.discard)

                elif p_type == "ping":
                    try:
                        await websocket.send_json({"type": "pong"})
                    except Exception:
                        pass

                elif p_type == "presence_state":
                    await manager.send_to_space(space_id, {
                        "type": "presence_state", 
                        "user_id": user_id, 
                        "state": payload.get("state", "idle"), # peeking | typing | watching
                        "mood": payload.get("mood", "neutral") # happy | angry | loving | etc
                    }, exclude_user=user_id)

                elif p_type == "typing":
                    await manager.send_to_space(space_id, {
                        "type": "typing", "user_id": user_id, "is_typing": payload.get("is_typing", False)
                    }, exclude_user=user_id)

                elif p_type == "reaction":
                    message_id = payload.get("message_id")
                    temp_id = payload.get("temp_id")
                    emoji = payload.get("emoji")
                    if message_id or temp_id:
                        try:
                            async with AsyncSessionLocal() as db:
                                stmt = (
                                    select(Message)
                                    .filter(
                                        or_(
                                            Message.id == message_id if message_id else False,
                                            Message.temp_id == message_id if message_id else False,
                                            Message.id == temp_id if temp_id else False,
                                            Message.temp_id == temp_id if temp_id else False,
                                        ),
                                        Message.couple_space_id == space_id
                                    )
                                )
                                res = await db.execute(stmt)
                                msg = res.scalars().first()
                                if not msg:
                                    try:
                                        await websocket.send_json({
                                            "type": "error",
                                            "message": "Message not found in your couple space."
                                        })
                                    except Exception:
                                        pass
                                    continue

                                from app.api.routes.chat import safe_parse_reactions
                                from sqlalchemy.orm.attributes import flag_modified
                                curr_reactions = dict(safe_parse_reactions(msg.reactions))
                                if emoji:
                                    curr_reactions[user_id] = emoji
                                else:
                                    curr_reactions.pop(user_id, None)

                                msg.reactions = curr_reactions
                                flag_modified(msg, "reactions")
                                await db.commit()

                                # Authoritative confirmed state broadcast with full verified DB dictionary
                                confirmed_evt = {
                                    "type": "reaction",
                                    "message_id": msg.id,
                                    "temp_id": msg.temp_id,
                                    "user_id": user_id,
                                    "emoji": emoji,
                                    "reactions": curr_reactions
                                }
                                await manager.send_to_space(space_id, confirmed_evt)
                                partner_sockets = manager.spaces.get(space_id, {}).get(partner_id)
                                if partner_id and not partner_sockets:
                                    await manager.send_to_user(partner_id, confirmed_evt)
                        except Exception as db_r_err:
                            logger.error(f"Error persisting reaction: {db_r_err}")
                            try:
                                await websocket.send_json({
                                    "type": "error",
                                    "message": "Failed to update reaction"
                                })
                            except Exception:
                                pass

                elif p_type in ["message_edit", "message_edited"]:
                    message_id = payload.get("message_id")
                    raw_text = (payload.get("text") or "").strip()
                    if message_id and raw_text:
                        try:
                            async with AsyncSessionLocal() as db:
                                res = await db.execute(
                                    select(Message).filter(
                                        Message.id == message_id,
                                        Message.couple_space_id == space_id
                                    )
                                )
                                msg = res.scalars().first()
                                if not msg:
                                    try:
                                        await websocket.send_json({
                                            "type": "error",
                                            "message": "Message not found in your couple space."
                                        })
                                    except Exception:
                                        pass
                                elif msg.sender_id != user_id:
                                    try:
                                        await websocket.send_json({
                                            "type": "error",
                                            "message": "You can only edit your own messages."
                                        })
                                    except Exception:
                                        pass
                                elif msg.is_once_view:
                                    try:
                                        await websocket.send_json({
                                            "type": "error",
                                            "message": "View-once messages cannot be edited."
                                        })
                                    except Exception:
                                        pass
                                elif msg.message_type and msg.message_type != "text":
                                    try:
                                        await websocket.send_json({
                                            "type": "error",
                                            "message": "Only text messages can be edited."
                                        })
                                    except Exception:
                                        pass
                                else:
                                    msg.text = encrypt_data(raw_text)
                                    msg.is_edited = True
                                    msg.edited_at = datetime.utcnow()
                                    await db.commit()
                                    await manager.send_to_space(space_id, {
                                        "type": "message_edited",
                                        "message_id": message_id,
                                        "sender_id": user_id,
                                        "text": raw_text,
                                        "is_edited": True,
                                        "edited_at": (msg.edited_at.isoformat() + "Z") if msg.edited_at else None
                                    })
                        except Exception as e:
                            print(f"WS Edit Error: {e}")

                elif p_type in ["message_delete", "delete_message"]:
                    message_id = payload.get("message_id")
                    for_everyone = payload.get("for_everyone", True)
                    if message_id:
                        try:
                            async with AsyncSessionLocal() as db:
                                res = await db.execute(
                                    select(Message).filter(
                                        Message.id == message_id,
                                        Message.couple_space_id == space_id
                                    )
                                )
                                msg = res.scalars().first()
                                if not msg:
                                    try:
                                        await websocket.send_json({
                                            "type": "error",
                                            "message": "Message not found in your couple space."
                                        })
                                    except Exception:
                                        pass
                                elif for_everyone:
                                    if msg.sender_id != user_id:
                                        try:
                                            await websocket.send_json({
                                                "type": "error",
                                                "message": "You can only delete your own messages for everyone."
                                            })
                                        except Exception:
                                            pass
                                    else:
                                        media_url_to_clean = msg.media_url
                                        await db.delete(msg)
                                        await db.commit()

                                        if media_url_to_clean:
                                            from app.core.media_lifecycle import cleanup_message_media_if_unshared
                                            await cleanup_message_media_if_unshared(
                                                db, media_url_to_clean, exclude_message_id=message_id, space_id=space_id
                                            )

                                        await manager.send_to_space(space_id, {
                                            "type": "message_deleted",
                                            "message_id": message_id
                                        })
                                else:
                                    from sqlalchemy.orm.attributes import flag_modified
                                    deleted_list = list(msg.deleted_for or [])
                                    if user_id not in deleted_list:
                                        deleted_list.append(user_id)
                                        msg.deleted_for = deleted_list
                                        flag_modified(msg, "deleted_for")

                                    all_participants = {user_id}
                                    if partner_id:
                                        all_participants.add(partner_id)

                                    if all_participants.issubset(set(deleted_list)):
                                        media_url_to_clean = msg.media_url
                                        await db.delete(msg)
                                        await db.commit()
                                        if media_url_to_clean:
                                            from app.core.media_lifecycle import cleanup_message_media_if_unshared
                                            await cleanup_message_media_if_unshared(
                                                db, media_url_to_clean, exclude_message_id=message_id, space_id=space_id
                                            )
                                    else:
                                        await db.commit()
                        except Exception as e:
                            print(f"WS Delete Error: {e}")

                elif p_type == "mood_update":
                    await manager.send_to_space(space_id, {
                        "type": "mood_update",
                        "user_id": user_id,
                        "user_name": user_name,
                        "mood_type": payload.get("mood_type"),
                        "note": payload.get("note", "")
                    }, exclude_socket=websocket)

                elif p_type == "media_save_request":
                    payload["from"] = user_name
                    payload["sender_id"] = user_id
                    msg_id_target = payload.get("message_id")

                    # 1. Resolve true target partner (owner of the photo or current partner)
                    target_partner_id = partner_id
                    try:
                        async with AsyncSessionLocal() as db:
                            if msg_id_target:
                                m_res = await db.execute(select(Message).filter(or_(Message.id == msg_id_target, Message.temp_id == msg_id_target)))
                                m_obj = m_res.scalars().first()
                                if m_obj and m_obj.sender_id and str(m_obj.sender_id) != user_id:
                                    target_partner_id = str(m_obj.sender_id)

                            if not target_partner_id:
                                from app.api.routes.chat import resolve_and_sync_space
                                u_res = await db.execute(select(User).filter(User.id == user_id))
                                u_obj = u_res.scalars().first()
                                if u_obj:
                                    sp_obj, p_obj = await resolve_and_sync_space(u_obj, db)
                                    if p_obj:
                                        target_partner_id = str(p_obj.id)
                                    elif sp_obj:
                                        target_partner_id = str(sp_obj.user2_id if str(sp_obj.user1_id) == user_id else sp_obj.user1_id)
                    except Exception as pe:
                        logger.warning(f"Partner resolution error: {pe}")

                    # 2. Persist notification to partner's notification box in database
                    notif_id = None
                    if target_partner_id:
                        try:
                            async with AsyncSessionLocal() as db:
                                from app.models.orm import Notification
                                notif = Notification(
                                    user_id=str(target_partner_id),
                                    type="media_save_request",
                                    title="Photo Save Request",
                                    body=f"{user_name} requested permission to save a photo from chat.",
                                    data={
                                        "sender_id": user_id,
                                        "from": user_name,
                                        "message_id": payload.get("message_id"),
                                        "media_url": payload.get("media_url"),
                                        "status": "pending"
                                    }
                                )
                                db.add(notif)
                                await db.commit()
                                await db.refresh(notif)
                                notif_id = notif.id
                        except Exception as ne:
                            logger.warning(f"Failed to record media save notification: {ne}")

                    payload["notification_id"] = notif_id

                    # 3. Real-time broadcast to space & target partner
                    await manager.send_to_space(space_id, payload, exclude_user=user_id, exclude_socket=websocket)
                    if target_partner_id:
                        await manager.send_to_user(str(target_partner_id), payload, exclude_socket=websocket)

                elif p_type == "media_save_response":
                    allowed = payload.get("allowed", False)
                    request_id = payload.get("request_id")
                    msg_id = payload.get("message_id")
                    media_url = payload.get("media_url")
                
                    payload["partner_name"] = user_name

                    async with AsyncSessionLocal() as db:
                        try:
                            from app.models.orm import Notification
                            notifs_res = await db.execute(
                                select(Notification).filter(
                                    Notification.user_id == str(user_id),
                                    Notification.type == "media_save_request"
                                )
                            )
                            for n in notifs_res.scalars().all():
                                if n.data and (not msg_id or n.data.get("message_id") == msg_id):
                                    n.read = True
                                    n.data = { **(n.data or {}), "status": "allowed" if allowed else "denied" }

                            if allowed and msg_id:
                                # Security: Scope media lookup strictly to the authenticated couple space
                                res = await db.execute(
                                    select(Message).filter(Message.id == msg_id, Message.couple_space_id == space_id)
                                )
                                msg = res.scalars().first()
                                if msg and msg.media_url:
                                    if not media_url:
                                        payload["media_url"] = msg.media_url
                                    from app.models.orm import Memory
                                    mem = Memory(
                                        id=str(uuid.uuid4()),
                                        couple_space_id=space_id,
                                        title="Saved from Secure Chat",
                                        description=f"Saved with permission from {user_name}",
                                        date=datetime.utcnow().strftime("%Y-%m-%d"),
                                        image_url=msg.media_url,
                                        created_by=request_id,
                                        created_at=datetime.utcnow()
                                    )
                                    db.add(mem)
                            await db.commit()
                        except Exception as de:
                            logger.warning(f"Error persisting media save response: {de}")

                    await manager.send_to_space(space_id, payload, exclude_user=user_id, exclude_socket=websocket)
                    if request_id:
                        await manager.send_to_user(str(request_id), payload)

                elif p_type == "vault_download_request":
                    payload["from"] = user_name
                    payload["sender_id"] = user_id
                    await manager.send_to_space(space_id, payload, exclude_user=user_id, exclude_socket=websocket)
                    if partner_id:
                        await manager.send_to_user(str(partner_id), payload, exclude_socket=websocket)

                elif p_type == "vault_download_response":
                    request_id = payload.get("request_id")
                    payload["partner_name"] = user_name
                    await manager.send_to_space(space_id, payload, exclude_user=user_id, exclude_socket=websocket)
                    if request_id:
                        await manager.send_to_user(str(request_id), payload)

                elif p_type in ["webrtc_offer", "webrtc_answer", "webrtc_ice", "webrtc_reject", "webrtc_end"]:
                    # Relay to partner
                    payload["from_id"] = user_id
                    payload["from_name"] = user_name
                    await manager.send_to_user(partner_id, payload)

                    # Trigger instant wake-up call push if incoming offer
                    if p_type == "webrtc_offer" and partner_id:
                        call_type = payload.get("call_type", "video")
                        async def _send_call_push():
                            try:
                                await push_service.send_push_to_user(
                                    user_id=partner_id,
                                    title=f"Incoming {call_type.title()} Call 📞",
                                    body=f"{user_name} is calling you...",
                                    url="/calls"
                                )
                            except Exception:
                                pass
                        t_call_push = asyncio.create_task(_send_call_push())
                        _background_tasks.add(t_call_push)
                        t_call_push.add_done_callback(_background_tasks.discard)

                elif p_type == "webrtc_log":
                    # Save call history
                    async with AsyncSessionLocal() as db:
                        new_log = CallLog(
                            couple_space_id=space_id,
                            caller_id=payload.get("caller_id"),
                            recipient_id=payload.get("recipient_id"),
                            call_type=payload.get("call_type", "video"),
                            duration=payload.get("duration", 0)
                        )
                        db.add(new_log)
                        await db.commit()

                elif p_type == "capture_detected":
                    # Relay security breach alert to the partner
                    payload["from"] = user_name
                    payload["from_id"] = user_id
                    await manager.send_to_user(partner_id, payload)

                elif p_type == "presence_touch":
                    now_ts = datetime.utcnow()
                    last_time = last_presence_touch.get(user_id)
                    # Debounce: re-announce presence if at least 15s since last broadcast
                    if not last_time or (now_ts - last_time).total_seconds() > 15:
                        last_presence_touch[user_id] = now_ts
                        await manager.send_to_space(space_id, {
                            "type": "presence", "user_id": user_id, "online": True, "user_name": user_name
                        }, exclude_user=user_id)

                elif p_type == "watch_party_sync":
                    action = payload.get("action")  # "load", "play", "pause", "seek", "reaction", "close"
                    current_time = float(payload.get("time", 0.0) or 0.0)
                    video_id = payload.get("video_id")
                    video_title = payload.get("video_title", "")
                    reaction = payload.get("reaction")

                    now_time = datetime.utcnow().timestamp()

                    if action == "load":
                        active_watch_parties[space_id] = {
                            "video_id": video_id,
                            "video_title": video_title,
                            "is_playing": True,
                            "current_time": current_time,
                            "updated_at": now_time,
                            "last_user_name": user_name
                        }
                    elif action == "play":
                        if space_id in active_watch_parties:
                            active_watch_parties[space_id]["is_playing"] = True
                            active_watch_parties[space_id]["current_time"] = current_time
                            active_watch_parties[space_id]["updated_at"] = now_time
                    elif action == "pause":
                        if space_id in active_watch_parties:
                            active_watch_parties[space_id]["is_playing"] = False
                            active_watch_parties[space_id]["current_time"] = current_time
                            active_watch_parties[space_id]["updated_at"] = now_time
                    elif action == "seek":
                        if space_id in active_watch_parties:
                            active_watch_parties[space_id]["current_time"] = current_time
                            active_watch_parties[space_id]["updated_at"] = now_time
                    elif action == "close":
                        active_watch_parties.pop(space_id, None)

                    # Enrich and forward to partner in space
                    payload["from_id"] = user_id
                    payload["from_name"] = user_name
                    await manager.send_to_space(space_id, payload, exclude_socket=websocket)

                    # If this was a "load" (new watch party started) and partner is offline, send push notification
                    if action == "load" and partner_id:
                        async def _send_watch_push():
                            try:
                                await push_service.send_push_to_user(
                                    user_id=partner_id,
                                    title="Watch Party Started 🍿",
                                    body=f"{user_name} started watching '{video_title or 'a video'}' with you ❤️",
                                    url="/chat?watch=true"
                                )
                            except Exception:
                                pass
                        t_watch_push = asyncio.create_task(_send_watch_push())
                        _background_tasks.add(t_watch_push)
                        t_watch_push.add_done_callback(_background_tasks.discard)

                elif p_type == "watch_party_get_state":
                    # Partner requests room state upon joining
                    room_state = active_watch_parties.get(space_id)
                    if room_state:
                        calc_time = room_state.get("current_time", 0.0)
                        if room_state.get("is_playing"):
                            calc_time += (datetime.utcnow().timestamp() - room_state.get("updated_at", datetime.utcnow().timestamp()))
                        try:
                            await websocket.send_json({
                                "type": "watch_party_state",
                                "video_id": room_state.get("video_id"),
                                "video_title": room_state.get("video_title"),
                                "is_playing": room_state.get("is_playing"),
                                "time": max(0.0, calc_time),
                                "last_user_name": room_state.get("last_user_name")
                            })
                        except Exception:
                            pass

            except Exception as e:
                print(f"WS Handler Error: {e}")
                import traceback
                traceback.print_exc()

    except WebSocketDisconnect:
        if space_id and user_id:
            last_presence_touch.pop(user_id, None)
            manager.disconnect(space_id, user_id, websocket)
            if not manager.spaces.get(space_id, {}).get(user_id):
                await manager.send_to_space(space_id, {"type": "presence", "user_id": user_id, "online": False})
    except Exception as e:
        from app.main import last_error
        import traceback
        last_error["error"] = str(e)
        last_error["trace"] = traceback.format_exc()
        if space_id and user_id:
            last_presence_touch.pop(user_id, None)
            manager.disconnect(space_id, user_id, websocket)
            if not manager.spaces.get(space_id, {}).get(user_id):
                await manager.send_to_space(space_id, {"type": "presence", "user_id": user_id, "online": False})
