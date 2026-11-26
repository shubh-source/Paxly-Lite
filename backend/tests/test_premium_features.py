import pytest
import pytest_asyncio
import tempfile
import os
import io
from datetime import datetime, timedelta
from contextlib import asynccontextmanager
import httpx
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.future import select
from unittest.mock import patch

from app.core.database import Base, get_db
import app.main as main_module
import app.websocket.handler as ws_handler
from app.models.orm import User, CoupleSpace, Message, Mood, AICounselingSession
from app.core.security import create_access_token
from app.core.config import settings


@pytest_asyncio.fixture
async def premium_env():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    TestSession = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    main_module.AsyncSessionLocal = TestSession
    ws_handler.AsyncSessionLocal = TestSession

    async def override_get_db():
        async with TestSession() as session:
            yield session

    main_module.app.dependency_overrides[get_db] = override_get_db

    @asynccontextmanager
    async def mock_lifespan(app):
        yield

    main_module.app.router.lifespan_context = mock_lifespan

    # Seed users: Alice (free) and Bob (free), linked in space_ab
    async with TestSession() as session:
        u_alice = User(id="u_alice", name="Alice", email="alice@test.com", password="hash", partner_id="u_bob", couple_space_id="space_ab", is_premium=False)
        u_bob = User(id="u_bob", name="Bob", email="bob@test.com", password="hash", partner_id="u_alice", couple_space_id="space_ab", is_premium=False)
        space = CoupleSpace(id="space_ab", user1_id="u_alice", user2_id="u_bob", allow_media_save=True)
        session.add_all([u_alice, u_bob, space])
        await session.commit()

    token_alice = create_access_token({"sub": "u_alice"})
    token_bob = create_access_token({"sub": "u_bob"})

    transport = httpx.ASGITransport(app=main_module.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield {
            "session_factory": TestSession,
            "client": client,
            "engine": engine,
            "db_path": db_path,
            "token_alice": token_alice,
            "token_bob": token_bob,
        }

    main_module.app.dependency_overrides.clear()
    await engine.dispose()
    if os.path.exists(db_path):
        try:
            os.remove(db_path)
        except OSError:
            pass


@pytest.mark.asyncio
async def test_premium_order_creation_dev_and_prod(premium_env):
    """Verifies that create-order returns mock in non-prod and fails safely in prod."""
    client = premium_env["client"]
    token_alice = premium_env["token_alice"]
    headers = {"Authorization": f"Bearer {token_alice}"}

    # 1. Non-production: mock order returned
    with patch.object(settings, "ENVIRONMENT", "development"):
        resp = await client.post("/api/payments/create-order", json={"amount": 149}, headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"].startswith("order_mock_")
        assert data["amount"] == 14900
        assert data["currency"] == "INR"

    # 2. Production: without real keys, raises 500
    with patch.object(settings, "ENVIRONMENT", "production"), patch("app.api.routes.payment.get_razorpay_client", return_value=None):
        resp_prod = await client.post("/api/payments/create-order", json={"amount": 149}, headers=headers)
        assert resp_prod.status_code == 500
        assert "Payment gateway is not configured" in resp_prod.json()["detail"]


@pytest.mark.asyncio
async def test_premium_verification_upgrades_both_partners(premium_env):
    """Verifies that verifying payment unlocks premium for both user AND their partner."""
    client = premium_env["client"]
    token_alice = premium_env["token_alice"]
    session_factory = premium_env["session_factory"]
    headers = {"Authorization": f"Bearer {token_alice}"}

    # 1. In production, mock verification must be rejected
    with patch.object(settings, "ENVIRONMENT", "production"):
        bad_resp = await client.post(
            "/api/payments/verify",
            json={
                "razorpay_order_id": "order_mock_12345678",
                "razorpay_payment_id": "pay_mock_123",
                "razorpay_signature": "sig_mock"
            },
            headers=headers
        )
        assert bad_resp.status_code == 400
        assert "forbidden in production" in bad_resp.json()["detail"].lower()

    # 2. In development, mock verification succeeds
    with patch.object(settings, "ENVIRONMENT", "development"):
        ok_resp = await client.post(
            "/api/payments/verify",
            json={
                "razorpay_order_id": "order_mock_12345678",
                "razorpay_payment_id": "pay_mock_123",
                "razorpay_signature": "sig_mock"
            },
            headers=headers
        )
        assert ok_resp.status_code == 200
        assert ok_resp.json()["status"] == "success"

    # 3. Verify in DB: BOTH Alice and Bob now have is_premium = True
    async with session_factory() as session:
        res = await session.execute(select(User).filter(User.id.in_(["u_alice", "u_bob"])))
        users = {u.id: u.is_premium for u in res.scalars().all()}
        assert users["u_alice"] is True
        assert users["u_bob"] is True


@pytest.mark.asyncio
async def test_space_endpoint_returns_partner_is_premium(premium_env):
    """Verifies that GET /api/chat/space accurately includes partner.is_premium."""
    client = premium_env["client"]
    token_alice = premium_env["token_alice"]
    session_factory = premium_env["session_factory"]
    headers = {"Authorization": f"Bearer {token_alice}"}

    # Before upgrade: partner is not premium
    r1 = await client.get("/api/chat/space", headers=headers)
    assert r1.status_code == 200
    assert r1.json()["partner"]["is_premium"] is False

    # Mark Bob as premium
    async with session_factory() as session:
        res = await session.execute(select(User).filter(User.id == "u_bob"))
        bob = res.scalars().first()
        bob.is_premium = True
        await session.commit()

    # Alice queries /space: Bob's is_premium is True
    r2 = await client.get("/api/chat/space", headers=headers)
    assert r2.status_code == 200
    assert r2.json()["partner"]["is_premium"] is True


@pytest.mark.asyncio
async def test_custom_wallpaper_premium_gating(premium_env):
    """Verifies that custom wallpaper upload requires either user or partner to be premium."""
    client = premium_env["client"]
    token_alice = premium_env["token_alice"]
    token_bob = premium_env["token_bob"]
    session_factory = premium_env["session_factory"]
    headers_alice = {"Authorization": f"Bearer {token_alice}"}
    headers_bob = {"Authorization": f"Bearer {token_bob}"}

    fake_image = io.BytesIO(b"\xFF\xD8\xFF\xE0\x00\x10JFIF" + b"\x00" * 100)
    files = {"file": ("wallpaper.jpg", fake_image, "image/jpeg")}

    # 1. Alice (not premium, Bob not premium) -> 402
    r_fail = await client.post("/api/chat/space/wallpaper", files=files, headers=headers_alice)
    assert r_fail.status_code == 402
    assert "premium" in r_fail.json()["detail"].lower()

    # 2. Upgrade Bob to Premium
    async with session_factory() as session:
        res = await session.execute(select(User).filter(User.id == "u_bob"))
        bob = res.scalars().first()
        bob.is_premium = True
        await session.commit()

    # 3. Alice (not premium, but partner Bob IS premium) -> succeeds!
    fake_image.seek(0)
    r_alice_ok = await client.post("/api/chat/space/wallpaper", files=files, headers=headers_alice)
    assert r_alice_ok.status_code == 200
    assert "chat_wallpaper" in r_alice_ok.json()

    # 4. Bob (who is premium) -> also succeeds!
    fake_image.seek(0)
    r_bob_ok = await client.post("/api/chat/space/wallpaper", files=files, headers=headers_bob)
    assert r_bob_ok.status_code == 200
    assert "chat_wallpaper" in r_bob_ok.json()


@pytest.mark.asyncio
async def test_ai_avatar_stylist_premium_gating(premium_env):
    """Verifies that AI avatar stylist is strictly gated by premium."""
    client = premium_env["client"]
    token_alice = premium_env["token_alice"]
    session_factory = premium_env["session_factory"]
    headers = {"Authorization": f"Bearer {token_alice}"}

    # 1. Free user -> 402
    r_fail = await client.post("/api/auth/avatar/generate", headers=headers)
    assert r_fail.status_code == 402
    assert "premium" in r_fail.json()["detail"].lower()

    # 2. Upgrade Alice to premium and set base avatar
    async with session_factory() as session:
        res = await session.execute(select(User).filter(User.id == "u_alice"))
        alice = res.scalars().first()
        alice.is_premium = True
        alice.avatar_url = "http://test/media/avatars/alice.jpg"
        await session.commit()

    # 3. Premium user with avatar -> 200 stylized
    r_ok = await client.post("/api/auth/avatar/generate", headers=headers)
    assert r_ok.status_code == 200
    assert "ai_stylized" in r_ok.json()["avatar_url"]


@pytest.mark.asyncio
async def test_media_upload_size_limit_free_vs_premium(premium_env):
    """Verifies that free users are restricted to 5MB while premium users can upload up to 50MB."""
    client = premium_env["client"]
    token_alice = premium_env["token_alice"]
    session_factory = premium_env["session_factory"]
    headers = {"Authorization": f"Bearer {token_alice}"}

    # Create 6MB payload (exceeds free 5MB limit, within premium 50MB limit)
    six_mb_content = b"\xFF\xD8\xFF\xE0\x00\x10JFIF" + (b"A" * (6 * 1024 * 1024))
    files = {"file": ("large_photo.jpg", io.BytesIO(six_mb_content), "image/jpeg")}

    # 1. Alice is free -> 413 File Too Large
    r_free = await client.post("/api/chat/upload-media", files=files, headers=headers)
    assert r_free.status_code == 413
    assert "maximum allowed size is 5mb" in r_free.json()["detail"].lower()

    # 2. Upgrade Alice to Premium
    async with session_factory() as session:
        res = await session.execute(select(User).filter(User.id == "u_alice"))
        alice = res.scalars().first()
        alice.is_premium = True
        await session.commit()

    # 3. Alice is now premium -> 6MB upload succeeds!
    files_prem = {"file": ("large_photo.jpg", io.BytesIO(six_mb_content), "image/jpeg")}
    r_prem = await client.post("/api/chat/upload-media", files=files_prem, headers=headers)
    assert r_prem.status_code == 200
    assert "media_url" in r_prem.json()


@pytest.mark.asyncio
async def test_mood_history_relational_timeline(premium_env):
    """Verifies that mood history is gated for free users and accessible for premium."""
    client = premium_env["client"]
    token_alice = premium_env["token_alice"]
    session_factory = premium_env["session_factory"]
    headers = {"Authorization": f"Bearer {token_alice}"}

    # Seed moods for Alice and Bob
    async with session_factory() as session:
        m1 = Mood(id="mood_1", user_id="u_alice", mood_type="happy", note="Great date!", timestamp=datetime.utcnow() - timedelta(days=1))
        m2 = Mood(id="mood_2", user_id="u_bob", mood_type="calm", note="Relaxing evening", timestamp=datetime.utcnow())
        session.add_all([m1, m2])
        await session.commit()

    # 1. Alice is free -> 402
    r_free = await client.get("/api/mood/history?limit=10", headers=headers)
    assert r_free.status_code == 402
    assert "premium" in r_free.json()["detail"].lower()

    # 2. Upgrade Bob to Premium (shared couple space)
    async with session_factory() as session:
        res = await session.execute(select(User).filter(User.id == "u_bob"))
        bob = res.scalars().first()
        bob.is_premium = True
        await session.commit()

    # 3. Now succeeds
    r = await client.get("/api/mood/history?limit=10", headers=headers)
    assert r.status_code == 200
    moods = r.json()
    assert len(moods) == 2
    user_ids = {m["user_id"] for m in moods}
    assert "u_alice" in user_ids
    assert "u_bob" in user_ids


@pytest.mark.asyncio
async def test_vip_chat_themes_gating(premium_env):
    """Verifies that VIP chat themes require premium, while standard themes are free."""
    client = premium_env["client"]
    token_alice = premium_env["token_alice"]
    session_factory = premium_env["session_factory"]
    headers = {"Authorization": f"Bearer {token_alice}"}

    # 1. Standard theme succeeds for free user
    r_classic = await client.patch("/api/chat/space/theme", json={"theme_id": "classic"}, headers=headers)
    assert r_classic.status_code == 200
    assert r_classic.json()["theme_id"] == "classic"

    # 2. VIP theme returns 402 for free user
    r_vip = await client.patch("/api/chat/space/theme", json={"theme_id": "midnight"}, headers=headers)
    assert r_vip.status_code == 402
    assert "premium" in r_vip.json()["detail"].lower()

    # 3. Upgrade user to Premium -> VIP theme succeeds
    async with session_factory() as session:
        res = await session.execute(select(User).filter(User.id == "u_alice"))
        alice = res.scalars().first()
        alice.is_premium = True
        await session.commit()

    r_vip_ok = await client.patch("/api/chat/space/theme", json={"theme_id": "midnight"}, headers=headers)
    assert r_vip_ok.status_code == 200
    assert r_vip_ok.json()["theme_id"] == "midnight"


@pytest.mark.asyncio
async def test_stealth_mode_premium_gating(premium_env):
    """Verifies that stealth disguise mode requires premium."""
    client = premium_env["client"]
    token_alice = premium_env["token_alice"]
    session_factory = premium_env["session_factory"]
    headers = {"Authorization": f"Bearer {token_alice}"}

    # 1. Free user enabling stealth_mode -> 402
    r_stealth = await client.patch("/api/security/preferences", json={"stealth_mode": True}, headers=headers)
    assert r_stealth.status_code == 402
    assert "premium" in r_stealth.json()["detail"].lower()

    # 2. Upgrade to Premium -> succeeds
    async with session_factory() as session:
        res = await session.execute(select(User).filter(User.id == "u_alice"))
        alice = res.scalars().first()
        alice.is_premium = True
        await session.commit()

    r_ok = await client.patch("/api/security/preferences", json={"stealth_mode": True}, headers=headers)
    assert r_ok.status_code == 200
    assert r_ok.json()["preferences"]["stealth_mode"] is True


@pytest.mark.asyncio
async def test_deep_lab_session_start_gating(premium_env, monkeypatch):
    """Verifies that Deep Lab session initiation is gated behind premium."""
    client = premium_env["client"]
    token_alice = premium_env["token_alice"]
    session_factory = premium_env["session_factory"]
    headers = {"Authorization": f"Bearer {token_alice}"}

    import app.api.routes.ai as ai_mod
    async def mock_summarize(history: str, *args, **kwargs):
        return f"Summary: {history[:20]}"
    monkeypatch.setattr(ai_mod, "summarize_history", mock_summarize)

    # 1. Free user -> 402
    r_free = await client.post("/api/ai/session/start", json={"days": 7, "chat_history": "Hello test"}, headers=headers)
    assert r_free.status_code == 402
    assert "premium" in r_free.json()["detail"].lower()

    # 2. Upgrade Alice to Premium -> succeeds
    async with session_factory() as session:
        res = await session.execute(select(User).filter(User.id == "u_alice"))
        alice = res.scalars().first()
        alice.is_premium = True
        await session.commit()

    r_ok = await client.post("/api/ai/session/start", json={"days": 7, "chat_history": "Hello test"}, headers=headers)
    assert r_ok.status_code == 200
    assert "session_id" in r_ok.json()



@pytest.mark.asyncio
async def test_deep_lab_session_lifecycle(premium_env):
    """Verifies that Deep Lab counseling session can be inspected and retrieved."""
    client = premium_env["client"]
    token_alice = premium_env["token_alice"]
    session_factory = premium_env["session_factory"]
    headers = {"Authorization": f"Bearer {token_alice}"}

    # 1. No active session initially
    r_empty = await client.get("/api/ai/session/active", headers=headers)
    assert r_empty.status_code == 200
    assert r_empty.json() is None

    # 2. Seed active counseling session
    async with session_factory() as session:
        c_sess = AICounselingSession(
            id="sess_123",
            couple_space_id="space_ab",
            partner_a_id="u_alice",
            partner_b_id="u_bob",
            history_synopsis="Couples communication analysis",
            status="interviewing"
        )
        session.add(c_sess)
        await session.commit()

    # 3. Active session is returned
    r_act = await client.get("/api/ai/session/active", headers=headers)
    assert r_act.status_code == 200
    act_data = r_act.json()
    assert act_data["session_id"] == "sess_123"
    assert act_data["status"] == "interviewing"
    assert act_data["my_pov_done"] is False


@pytest.mark.asyncio
async def test_time_capsule_notes_gating(premium_env):
    """Verifies that future locked time-capsule love notes require premium."""
    from datetime import datetime, timedelta
    client = premium_env["client"]
    token_alice = premium_env["token_alice"]
    session_factory = premium_env["session_factory"]
    headers = {"Authorization": f"Bearer {token_alice}"}

    future_unlock = (datetime.utcnow() + timedelta(days=2)).isoformat() + "Z"

    # 1. Normal note without future unlock succeeds for free user
    r_normal = await client.post("/api/notes/", json={"title": "Love", "content": "Just a note"}, headers=headers)
    assert r_normal.status_code == 200

    # 2. Time-capsule note with future unlock fails with 402 for free user
    r_locked_fail = await client.post("/api/notes/", json={"title": "Capsule", "content": "Wait for it", "unlock_at": future_unlock}, headers=headers)
    assert r_locked_fail.status_code == 402
    assert "premium" in r_locked_fail.json()["detail"].lower()

    # 3. Upgrade Alice to premium
    async with session_factory() as session:
        res = await session.execute(select(User).filter(User.id == "u_alice"))
        alice = res.scalars().first()
        alice.is_premium = True
        await session.commit()

    # 4. Now time-capsule succeeds
    r_locked_ok = await client.post("/api/notes/", json={"title": "Capsule", "content": "Secret surprise", "unlock_at": future_unlock}, headers=headers)
    assert r_locked_ok.status_code == 200
    assert r_locked_ok.json()["unlock_at"] is not None


