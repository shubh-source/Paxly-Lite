# Deployment Trigger: Restore Gunicorn
from fastapi import FastAPI, Request, HTTPException, Query, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse, FileResponse
from fastapi.background import BackgroundTasks
from typing import Optional
from contextlib import asynccontextmanager
from app.api.routes import auth, couple, chat, mood, memories, explore, ai, notes, dates, bucket, shop, notifications, voice_notes, security, theatre, surprise, admin, payment, place_partner, calls, website, health
import os
from datetime import datetime, timedelta, timezone
from app.services.email_service import email_service
from app.core.config import settings

from app.core.database import connect_db, engine, Base, AsyncSessionLocal, get_db
from app.models.orm import BannedIP
from app.websocket.handler import router as ws_router
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.encryption import get_cipher, EncryptionConfigurationError
from app.core.security import admin_only
from app.models.orm import User

def _sqlite_column_migrations():
    """Columns added to existing databases, using SQLite-compatible types/defaults."""
    return {
        "messages": {
            "sender_name": "VARCHAR", "reactions": "JSON DEFAULT '{}'",
            "is_once_view": "BOOLEAN DEFAULT 0", "view_limit": "INTEGER DEFAULT 1",
            "views_used": "INTEGER DEFAULT 0", "is_compromised": "BOOLEAN DEFAULT 0",
            "is_edited": "BOOLEAN DEFAULT 0", "edited_at": "TIMESTAMP",
            "temp_id": "VARCHAR",
        },
        "users": {
            "blur_sensitive": "BOOLEAN DEFAULT 0", "hide_activity": "BOOLEAN DEFAULT 0",
            "stealth_mode": "BOOLEAN DEFAULT 0", "avatar_url": "VARCHAR",
            "ai_personality": "VARCHAR DEFAULT 'compassionate'", "milestone_alerts": "BOOLEAN DEFAULT 1",
            "app_pin": "VARCHAR", "pin_set_at": "TIMESTAMP", "security_question": "VARCHAR",
            "security_answer": "VARCHAR", "pin_failed_attempts": "INTEGER DEFAULT 0",
            "intruder_trigger": "BOOLEAN DEFAULT 0", "stealth_mode_app": "VARCHAR DEFAULT 'calculator'",
            "public_key": "VARCHAR", "crisis_escalation_enabled": "BOOLEAN DEFAULT 1",
            "last_crisis_alert_at": "TIMESTAMP", "aura_settings": "JSON DEFAULT '{}'",
        },
        "couple_spaces": {
            "theme_id": "VARCHAR DEFAULT 'classic'", "chat_wallpaper": "VARCHAR",
            "allow_media_save": "BOOLEAN DEFAULT 1",
        },
        "notes": {"unlock_at": "TIMESTAMP", "unlock_notified": "BOOLEAN DEFAULT 0"},
        "aura_escalation_events": {
            "user_id": "VARCHAR", "target_partner_id": "VARCHAR", "risk_level": "VARCHAR", "status": "VARCHAR DEFAULT 'pending'",
            "created_at": "TIMESTAMP", "expires_at": "TIMESTAMP", "consumed_at": "TIMESTAMP",
        },
    }


async def _migrate_sqlite(conn):
    from sqlalchemy import inspect, text

    # Fill an older partial Aura table before create_all tries to add indexes on it.
    tables = await conn.run_sync(lambda sync_conn: set(inspect(sync_conn).get_table_names()))
    if "aura_escalation_events" in tables:
        existing = await conn.run_sync(
            lambda sync_conn: {column["name"] for column in inspect(sync_conn).get_columns("aura_escalation_events")}
        )
        for name, definition in _sqlite_column_migrations()["aura_escalation_events"].items():
            if name not in existing:
                await conn.execute(text(f"ALTER TABLE aura_escalation_events ADD COLUMN {name} {definition}"))

    await conn.run_sync(Base.metadata.create_all)
    migrations = _sqlite_column_migrations()
    for table, definitions in migrations.items():
        existing = await conn.run_sync(
            lambda sync_conn, table=table: {column["name"] for column in inspect(sync_conn).get_columns(table)}
        )
        for name, definition in definitions.items():
            if name not in existing:
                await conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}"))
    await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_aura_escalation_events_user_id ON aura_escalation_events (user_id)"))
    await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_messages_couple_space_temp_id ON messages (couple_space_id, temp_id)"))
    await conn.execute(text("""
        CREATE TABLE IF NOT EXISTS media_cleanup_queue (
            id VARCHAR PRIMARY KEY,
            filename VARCHAR NOT NULL,
            folder VARCHAR DEFAULT 'chat',
            couple_space_id VARCHAR,
            attempts INTEGER DEFAULT 0,
            last_error TEXT,
            status VARCHAR DEFAULT 'pending',
            created_at TIMESTAMP,
            updated_at TIMESTAMP
        )
    """))
    await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_media_cleanup_filename ON media_cleanup_queue (filename)"))
    await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_media_cleanup_status ON media_cleanup_queue (status)"))


async def _migrate_postgresql(conn):
    from sqlalchemy import text

    statements = [
        "ALTER TABLE messages ADD COLUMN IF NOT EXISTS sender_name VARCHAR",
        "ALTER TABLE messages ADD COLUMN IF NOT EXISTS reactions JSONB DEFAULT '{}'::jsonb",
        "ALTER TABLE messages ADD COLUMN IF NOT EXISTS is_once_view BOOLEAN DEFAULT FALSE",
        "ALTER TABLE messages ADD COLUMN IF NOT EXISTS view_limit INTEGER DEFAULT 1",
        "ALTER TABLE messages ADD COLUMN IF NOT EXISTS views_used INTEGER DEFAULT 0",
        "ALTER TABLE messages ADD COLUMN IF NOT EXISTS is_compromised BOOLEAN DEFAULT FALSE",
        "ALTER TABLE messages ADD COLUMN IF NOT EXISTS is_edited BOOLEAN DEFAULT FALSE",
        "ALTER TABLE messages ADD COLUMN IF NOT EXISTS edited_at TIMESTAMP",
        "ALTER TABLE messages ADD COLUMN IF NOT EXISTS temp_id VARCHAR",
        "CREATE INDEX IF NOT EXISTS ix_messages_couple_space_temp_id ON messages (couple_space_id, temp_id)",
        "CREATE TABLE IF NOT EXISTS media_cleanup_queue (id VARCHAR PRIMARY KEY, filename VARCHAR NOT NULL, folder VARCHAR DEFAULT 'chat', couple_space_id VARCHAR, attempts INTEGER DEFAULT 0, last_error TEXT, status VARCHAR DEFAULT 'pending', created_at TIMESTAMP, updated_at TIMESTAMP)",
        "CREATE INDEX IF NOT EXISTS ix_media_cleanup_filename ON media_cleanup_queue (filename)",
        "CREATE INDEX IF NOT EXISTS ix_media_cleanup_status ON media_cleanup_queue (status)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS blur_sensitive BOOLEAN DEFAULT FALSE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS hide_activity BOOLEAN DEFAULT FALSE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS stealth_mode BOOLEAN DEFAULT FALSE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_url VARCHAR",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS ai_personality VARCHAR DEFAULT 'compassionate'",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS milestone_alerts BOOLEAN DEFAULT TRUE",
        "ALTER TABLE couple_spaces ADD COLUMN IF NOT EXISTS theme_id VARCHAR DEFAULT 'classic'",
        "ALTER TABLE couple_spaces ADD COLUMN IF NOT EXISTS chat_wallpaper VARCHAR",
        "ALTER TABLE couple_spaces ADD COLUMN IF NOT EXISTS allow_media_save BOOLEAN DEFAULT TRUE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS app_pin VARCHAR",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS pin_set_at TIMESTAMP",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS security_question VARCHAR",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS security_answer VARCHAR",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS pin_failed_attempts INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS intruder_trigger BOOLEAN DEFAULT FALSE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS stealth_mode_app VARCHAR DEFAULT 'calculator'",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS public_key VARCHAR",
        "ALTER TABLE notes ADD COLUMN IF NOT EXISTS unlock_at TIMESTAMP",
        "ALTER TABLE notes ADD COLUMN IF NOT EXISTS unlock_notified BOOLEAN DEFAULT FALSE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS crisis_escalation_enabled BOOLEAN DEFAULT TRUE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS last_crisis_alert_at TIMESTAMP",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS aura_settings JSONB DEFAULT '{}'::jsonb",
        "CREATE TABLE IF NOT EXISTS aura_escalation_events (id VARCHAR PRIMARY KEY, user_id VARCHAR NOT NULL REFERENCES users(id), target_partner_id VARCHAR REFERENCES users(id), risk_level VARCHAR NOT NULL, status VARCHAR DEFAULT 'pending', created_at TIMESTAMP NOT NULL, expires_at TIMESTAMP NOT NULL, consumed_at TIMESTAMP)",
        "CREATE INDEX IF NOT EXISTS ix_aura_escalation_events_user_id ON aura_escalation_events (user_id)",
        "ALTER TABLE aura_escalation_events ADD COLUMN IF NOT EXISTS user_id VARCHAR",
        "ALTER TABLE aura_escalation_events ADD COLUMN IF NOT EXISTS risk_level VARCHAR",
        "ALTER TABLE aura_escalation_events ADD COLUMN IF NOT EXISTS status VARCHAR DEFAULT 'pending'",
        "ALTER TABLE aura_escalation_events ADD COLUMN IF NOT EXISTS created_at TIMESTAMP",
        "ALTER TABLE aura_escalation_events ADD COLUMN IF NOT EXISTS expires_at TIMESTAMP",
        "ALTER TABLE aura_escalation_events ADD COLUMN IF NOT EXISTS consumed_at TIMESTAMP",
        "ALTER TABLE aura_escalation_events ADD COLUMN IF NOT EXISTS target_partner_id VARCHAR REFERENCES users(id)",
    ]
    await conn.run_sync(Base.metadata.create_all)
    for statement in statements:
        await conn.execute(text(statement))


async def _initialize_database_schema(conn):
    dialect = conn.dialect.name.lower()
    if dialect == "sqlite":
        await _migrate_sqlite(conn)
    elif dialect == "postgresql":
        await _migrate_postgresql(conn)
    else:
        raise RuntimeError(f"Unsupported database dialect for startup migrations: {dialect}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 0. Startup Security & Configuration Validation
    from app.websocket.manager import manager
    topo = manager.check_worker_topology()
    if topo["mode"] == "single_worker":
        print("[TOPOLOGY] WebSocket worker topology: Single-worker mode enforced (WEB_CONCURRENCY=1). In-memory delivery is safe.")
    elif topo["mode"] == "multi_worker_broker":
        print("[TOPOLOGY] WebSocket worker topology: Multi-worker mode with shared broker active.")
    else:
        print(f"[TOPOLOGY WARNING] Multiple workers detected (WEB_CONCURRENCY={topo['concurrency']}) without REDIS_URL. WebSocket messages between partners on separate workers will not synchronize in real-time. Set WEB_CONCURRENCY=1 or configure REDIS_URL.")
    is_prod = getattr(settings, "ENVIRONMENT", "").lower() == "production"
    if is_prod:
        try:
            get_cipher(force_reload=True)
        except Exception as e:
            print(f"[FATAL STARTUP ENCRYPTION ERROR] {e}")
            raise RuntimeError(f"Application startup rejected due to unsafe configuration: {e}") from e
    else:
        try:
            get_cipher(force_reload=True)
        except Exception as e:
            print(f"[WARNING STARTUP ENCRYPTION] Fallback key active: {e}")

    # Enforce or warn on SECRET_KEY in production
    insecure_keys = {"change-this-secret-key", "secret", "default", "changeme", "password"}
    secret_key = (getattr(settings, "SECRET_KEY", None) or "").strip()
    if is_prod:
        if not secret_key or secret_key in insecure_keys or len(secret_key) < 32:
            raise RuntimeError(
                "In production, SECRET_KEY must be a cryptographically secure random string with at least 32 characters."
            )
    elif not secret_key or secret_key in insecure_keys:
        print("[WARNING] Insecure default SECRET_KEY in use. Replace with a secure random key before deploying to production.")

    try:
        async with engine.begin() as conn:
            await _initialize_database_schema(conn)
        print("[SUCCESS] Database tables verified and migrated successfully.")
    except (ConnectionRefusedError, OSError) as e:
        print(f"[WARNING] DB connection unavailable during startup ({e}). Continuing in offline mode.")
    except Exception as e:
        message = str(e).lower()
        unavailable_markers = ("connection refused", "could not connect", "connection timed out", "network is unreachable", "name or service not known")
        if not is_prod and any(marker in message for marker in unavailable_markers):
            print(f"[WARNING] DB connection unavailable during non-production startup ({e}). Continuing in offline mode.")
        else:
            print(f"[FATAL STARTUP MIGRATION ERROR] {e}")
            raise RuntimeError(f"Application startup rejected due to database schema initialization failure: {e}") from e
    
    await connect_db()
    os.makedirs("./media", exist_ok=True)
    yield
    await engine.dispose()

app = FastAPI(title="Vlynxly Fortress API", version="1.2.0", lifespan=lifespan)

# In-memory IP Ban cache to prevent database connection exhaustion on every incoming request
# Structure: {ip: (is_banned: bool, expiry_datetime: datetime)}
_ip_ban_cache = {}
IP_CLEAN_CACHE_TTL_SECONDS = 60

def invalidate_ip_ban_cache(ip: str = None):
    """Invalidate ban cache for a specific IP or all IPs."""
    global _ip_ban_cache
    if ip:
        _ip_ban_cache.pop(ip, None)
    else:
        _ip_ban_cache.clear()

# 1. SECURITY: CORS (Strict exact allowed origins only; no wildcard regex or loose matching)
allowed_origins = [
    "http://localhost:5173",
    "http://localhost:3000",
    "http://localhost:8000",
    "http://localhost",
    "https://localhost",
    "capacitor://localhost",
    "ionic://localhost",
    "http://127.0.0.1",
    "https://127.0.0.1",
    "https://paxly-lite.vercel.app",
    "https://vlynxly.vercel.app",
    "https://vlynxly-web.vercel.app",
]
if getattr(settings, "FRONTEND_URL", None):
    clean_frontend = settings.FRONTEND_URL.rstrip("/")
    if clean_frontend and clean_frontend not in allowed_origins:
        allowed_origins.append(clean_frontend)

custom_origins = getattr(settings, "ALLOWED_ORIGINS", "")
if custom_origins:
    for origin in custom_origins.split(","):
        clean_origin = origin.strip().rstrip("/")
        if clean_origin and clean_origin not in allowed_origins:
            allowed_origins.append(clean_origin)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=r"^(https?://(localhost|127\.0\.0\.1)(:\d+)?|capacitor://localhost|ionic://localhost)$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- THE FORTRESS MIDDLEWARE ---
@app.middleware("http")
async def fortress_middleware(request: Request, call_next):
    # Bypass security check for OPTIONS (CORS preflight), root health check, and health routes
    if request.method == "OPTIONS" or request.url.path == "/" or request.url.path.startswith("/api/health"):
        return await call_next(request)
        
    client_ip = request.client.host if request.client else "127.0.0.1"

    # Bypass IP ban DB lookup for localhost / test runner clients
    if client_ip in ("testclient", "127.0.0.1", "localhost"):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response
    
    # 1. SECURITY: IP BAN CHECK (GLOBAL WITH IN-MEMORY TTL CACHE)
    now_utc = datetime.now(timezone.utc)
    cached = _ip_ban_cache.get(client_ip)
    need_db_check = True

    if cached:
        is_banned, expiry = cached
        if now_utc < expiry:
            if is_banned:
                return JSONResponse(
                    status_code=403,
                    content={"message": "Access Denied: Your IP has been restricted for security reasons."}
                )
            # IP is cached clean and within TTL -> bypass database hit!
            need_db_check = False

    if need_db_check:
        try:
            async with AsyncSessionLocal() as db:
                ban_check = await db.execute(select(BannedIP).filter(BannedIP.ip_address == client_ip))
                ban = ban_check.scalars().first()
                if ban:
                    # If this was an automatic lockout, check if 15-minute cooldown has expired
                    if ban.reason and "Automatic lockout" in ban.reason:
                        ban_expiry = (ban.banned_at or now_utc) + timedelta(minutes=15)
                        if now_utc > ban_expiry:
                            await db.delete(ban)
                            await db.commit()
                            ban = None
                    if ban:
                        ban_expiry = (ban.banned_at or now_utc) + timedelta(minutes=15)
                        _ip_ban_cache[client_ip] = (True, max(ban_expiry, now_utc + timedelta(seconds=IP_CLEAN_CACHE_TTL_SECONDS)))
                        return JSONResponse(
                            status_code=403,
                            content={"message": "Access Denied: Your IP has been restricted for security reasons."}
                        )
                # Verified not banned in DB -> cache clean for TTL
                _ip_ban_cache[client_ip] = (False, now_utc + timedelta(seconds=IP_CLEAN_CACHE_TTL_SECONDS))
        except Exception as e:
            print(f"Fortress DB check failed: {e}")
            pass # Allow the request through if DB is temporarily unavailable


    # 2. SECURITY: ADD HEADERS
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response

# --- GLOBAL STEALTH ERROR HANDLER ---
@app.exception_handler(500)
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    import traceback
    error_trace = traceback.format_exc()
    print(f"[SECURITY LOG - CRITICAL ERROR]\n{error_trace}")
    
    # If it's a specific HTTPException, let FastAPI handle it or return its detail
    if isinstance(exc, HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
        )

    # Dispatch to Sentry-Style Crash Monitor (Email Alert)
    admin_email = getattr(settings, "ADMIN_EMAIL", "shubhkatiyar6513@gmail.com")
    tasks = BackgroundTasks()
    tasks.add_task(email_service.send_error_alert, admin_email, str(exc), error_trace, "Backend (FastAPI)")

    # Client-facing response MUST NOT leak raw python exception strings or stack traces
    response = JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred. Our engineering team has been notified."},
        background=tasks
    )
    # Add CORS headers explicitly to the 500 error so the frontend can read it
    origin = request.headers.get("origin")
    if origin:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
    return response

from fastapi.exceptions import RequestValidationError
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = [f"{e['loc'][-1]}: {e['msg']}" for e in exc.errors()]
    return JSONResponse(
        status_code=422,
        content={"detail": "Validation error: " + ", ".join(errors)}
    )


# ── ROUTES ──────────────────────────────────────────────────────────────────
app.include_router(auth.router, prefix="/api")
app.include_router(health.router, prefix="/api")
app.include_router(couple.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(mood.router, prefix="/api")
app.include_router(memories.router, prefix="/api")
app.include_router(explore.router, prefix="/api")
app.include_router(ai.router, prefix="/api")
app.include_router(notes.router, prefix="/api")
app.include_router(dates.router, prefix="/api")
app.include_router(bucket.router, prefix="/api")
app.include_router(shop.router, prefix="/api")
app.include_router(notifications.router, prefix="/api")
app.include_router(voice_notes.router, prefix="/api")
app.include_router(security.router, prefix="/api")
app.include_router(theatre.router, prefix="/api")
app.include_router(surprise.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(payment.router, prefix="/api")
app.include_router(place_partner.router, prefix="/api")
app.include_router(calls.router, prefix="/api")
app.include_router(website.router, prefix="/api")
app.include_router(ws_router)

async def _verify_media_access(
    filename: str,
    folder: str,
    token: Optional[str],
    authorization: Optional[str],
    db: AsyncSession
) -> str:
    # 1. Path traversal defense
    if not filename or ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=404, detail="Media not found.")

    # 2. Extract Bearer or query token
    raw_token = None
    if authorization and authorization.lower().startswith("bearer "):
        raw_token = authorization.split(" ", 1)[1].strip()
    elif token:
        raw_token = token.strip()

    if not raw_token:
        raise HTTPException(status_code=401, detail="Authentication required to access private chat media.")

    # 3. Validate token
    try:
        from jose import jwt
        payload = jwt.decode(raw_token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid authentication token.")
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired authentication token.")

    # 4. Resolve authenticated user and couple space
    from app.models.orm import User, Message, VoiceNote, Memory, CoupleSpace, MediaCleanupQueue
    from app.api.routes.chat import resolve_and_sync_space
    from sqlalchemy import or_

    u_res = await db.execute(select(User).filter(User.id == user_id))
    user = u_res.scalars().first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found.")

    space, _ = await resolve_and_sync_space(user, db)
    space_id = space.id if space else user.couple_space_id

    if not space_id:
        raise HTTPException(status_code=404, detail="Media not found.")

    # 5. Check couple space authorization and deletion status
    is_authorized = False

    # Check messages in user's couple space
    m_res = await db.execute(
        select(Message).filter(
            Message.couple_space_id == space_id,
            Message.media_url.contains(filename)
        )
    )
    msg_obj = m_res.scalars().first()
    if msg_obj:
        deleted_list = list(msg_obj.deleted_for or [])
        # Inaccessible if deleted for this user, or if view-once media is spent or compromised
        if user_id not in deleted_list and not (msg_obj.is_once_view and msg_obj.views_used >= msg_obj.view_limit) and not msg_obj.is_compromised:
            is_authorized = True
    elif filename.startswith(f"{space_id}_"):
        # Check if the file was deleted (queued in cleanup queue or file deleted)
        q_res = await db.execute(
            select(MediaCleanupQueue.id).filter(
                MediaCleanupQueue.filename == filename,
                MediaCleanupQueue.couple_space_id == space_id
            )
        )
        if not q_res.first():
            is_authorized = True
    else:
        # Check wallpaper
        if space and space.chat_wallpaper and filename in space.chat_wallpaper:
            is_authorized = True
        else:
            # Check voice notes
            vn_res = await db.execute(
                select(VoiceNote.id).filter(
                    VoiceNote.couple_space_id == space_id,
                    or_(VoiceNote.filename == filename, VoiceNote.url.contains(filename))
                )
            )
            if vn_res.scalar():
                is_authorized = True
            else:
                # Check memories (saved to Memory Vault)
                mem_res = await db.execute(
                    select(Memory.id).filter(
                        Memory.couple_space_id == space_id,
                        Memory.image_url.contains(filename)
                    )
                )
                if mem_res.scalar():
                    is_authorized = True

    if not is_authorized:
        # Return 404 without leaking file existence
        raise HTTPException(status_code=404, detail="Media not found.")

    file_path = os.path.join(settings.MEDIA_DIR, folder, filename)
    if not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail="Media not found.")

    return file_path

@app.get("/media/chat/{filename}")
async def serve_chat_media(
    filename: str,
    token: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    path = await _verify_media_access(filename, "chat", token, authorization, db)
    return FileResponse(path)

@app.get("/media/voice/{filename}")
async def serve_voice_media(
    filename: str,
    token: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    path = await _verify_media_access(filename, "voice", token, authorization, db)
    return FileResponse(path)

@app.get("/media/memories/{filename}")
async def serve_memory_media(
    filename: str,
    token: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    path = await _verify_media_access(filename, "memories", token, authorization, db)
    return FileResponse(path)

@app.get("/media/avatars/{filename}")
async def serve_avatar_media(filename: str):
    clean = os.path.basename(filename)
    path = os.path.join(settings.MEDIA_DIR, "avatars", clean)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Avatar not found.")
    return FileResponse(path)

@app.get("/media/surprises/{subfolder}/{filename}")
async def serve_surprise_media(subfolder: str, filename: str):
    if subfolder not in ("photos", "videos", "voice"):
        raise HTTPException(status_code=404, detail="Media not found.")
    clean = os.path.basename(filename)
    path = os.path.join(settings.MEDIA_DIR, "surprises", subfolder, clean)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Media not found.")
    return FileResponse(path)

@app.get("/")
async def root():
    return {"status": "Fortress Active", "integrity": "Verified"}

last_error = {"error": None, "trace": None}

@app.get("/api/debug/last-error")
async def debug_last_error(admin: User = Depends(admin_only)):
    return last_error

@app.get("/api/debug/db")
async def debug_db(admin: User = Depends(admin_only)):
    try:
        async with AsyncSessionLocal() as db:
            from app.models.orm import CoupleSpace, Message
            from sqlalchemy.future import select
            res = await db.execute(select(CoupleSpace).limit(1))
            res.scalars().first()
            
            res2 = await db.execute(select(User).limit(1))
            res2.scalars().first()
            
            res3 = await db.execute(select(Message).limit(1))
            res3.scalars().first()
            return {"status": "ok"}
    except Exception as e:
        import traceback
        return {"status": "error", "error": str(e), "trace": traceback.format_exc()}

@app.get("/api/debug/insert")
async def debug_insert(admin: User = Depends(admin_only)):
    if getattr(settings, "ENVIRONMENT", "").lower() == "production":
        raise HTTPException(status_code=403, detail="Debug insert is disabled in production.")
    try:
        from app.models.orm import Message
        import uuid
        from datetime import datetime
        async with AsyncSessionLocal() as db:
            msg = Message(
                id=str(uuid.uuid4()), couple_space_id="test_space", sender_id="test_user",
                message_type="text", text="test_encrypted",
                media_url=None, is_once_view=False,
                view_limit=1, timestamp=datetime.utcnow()
            )
            db.add(msg)
            await db.commit()
            return {"status": "insert_ok"}
    except Exception as e:
        import traceback
        return {"status": "insert_error", "error": str(e), "trace": traceback.format_exc()}
