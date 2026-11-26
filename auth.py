"""Accounts: scrypt password hashes and random bearer tokens (only their SHA-256 is stored)."""
import base64, hashlib, hmac, secrets, time, uuid, datetime as dt
from fastapi import Header, HTTPException
import db

CONSENT_VERSION = "2026-11"
SESSION_DAYS = 90
_N, _R, _P = 2**14, 8, 1

def _now(): return dt.datetime.now(dt.timezone.utc)

def hash_password(pw: str) -> str:
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=_N, r=_R, p=_P)
    return base64.b64encode(salt).decode() + "$" + base64.b64encode(h).decode()

def verify_password(pw: str, stored: str) -> bool:
    salt, h = (base64.b64decode(x) for x in stored.split("$"))
    return hmac.compare_digest(h, hashlib.scrypt(pw.encode(), salt=salt, n=_N, r=_R, p=_P))

_DUMMY = hash_password("not-a-real-password")
_hits: dict = {}

def throttle(key: str, limit: int, window: int = 900):
    """Simple in-memory rate limit (per server process)."""
    now = time.time()
    if len(_hits) > 10000: _hits.clear()
    recent = [t for t in _hits.get(key, []) if now - t < window]
    if len(recent) >= limit: raise HTTPException(429, "Too many attempts. Try again in a few minutes.")
    _hits[key] = recent + [now]

def _digest(token: str) -> str: return hashlib.sha256(token.encode()).hexdigest()

def new_session(c, user_id: str) -> str:
    token = secrets.token_urlsafe(32)
    c.run("DELETE FROM sessions WHERE expires_at < ?", (_now().isoformat(),))
    c.run("INSERT INTO sessions VALUES (?,?,?)",
          (_digest(token), user_id, (_now() + dt.timedelta(days=SESSION_DAYS)).isoformat()))
    return token

def create_user(username: str, password: str, train_consent: bool) -> str:
    uid, now = uuid.uuid4().hex, _now().isoformat()
    with db.connect() as c:
        cur = c.run("INSERT INTO users VALUES (?,?,?,?,?,?,?) ON CONFLICT (username) DO NOTHING",
                    (uid, username, hash_password(password), now, CONSENT_VERSION, now, int(train_consent)))
        if cur.rowcount != 1: raise HTTPException(409, "That username is taken")
        return new_session(c, uid)

def check_login(username: str, password: str):
    with db.connect() as c: u = c.one("SELECT * FROM users WHERE username = ?", (username,))
    ok = verify_password(password, u["pw_hash"] if u else _DUMMY)
    if not (u and ok): raise HTTPException(401, "Wrong username or password")
    return u

def bearer(authorization: str) -> str:
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token: raise HTTPException(401, "Please log in")
    return token

def current_user(authorization: str = Header(default="")):
    """FastAPI dependency: the logged-in user's row."""
    token = bearer(authorization)
    with db.connect() as c:
        u = c.one("SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id "
                  "WHERE s.token_hash = ? AND s.expires_at > ?", (_digest(token), _now().isoformat()))
    if not u: raise HTTPException(401, "Session expired. Please log in again")
    return u

def logout(authorization: str):
    with db.connect() as c: c.run("DELETE FROM sessions WHERE token_hash = ?", (_digest(bearer(authorization)),))
