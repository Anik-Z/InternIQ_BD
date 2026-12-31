import os, hmac, hashlib, base64, json, time
from fastapi import HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from .database import get_db
from .models import User

APP_ENV = os.getenv("APP_ENV", "development").lower()
# Development-only fallback; production startup rejects this value and short secrets.
DEV_JWT_SECRET = "local-development-secret-change-me"  # nosec B105
_raw_secret = os.getenv("JWT_SECRET", DEV_JWT_SECRET)
if APP_ENV in {"production", "prod"} and (len(_raw_secret) < 48 or _raw_secret == DEV_JWT_SECRET):
    raise RuntimeError("Production requires a unique JWT_SECRET of at least 48 characters")
SECRET = _raw_secret.encode()
TOKEN_MINUTES = max(5, min(int(os.getenv("ACCESS_TOKEN_MINUTES", "60")), 1440))
bearer = HTTPBearer(auto_error=False)

def hash_password(password: str) -> str:
    if len(password) < 8 or len(password) > 128:
        raise ValueError("Password must contain 8 to 128 characters")
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 210000)
    return base64.b64encode(salt + digest).decode()

def verify_password(password: str, stored: str) -> bool:
    try:
        raw = base64.b64decode(stored.encode(), validate=True)
        if len(raw) != 48: return False
        salt, digest = raw[:16], raw[16:]
        return hmac.compare_digest(digest, hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 210000))
    except Exception:
        return False

def create_token(user_id: str) -> str:
    header = base64.urlsafe_b64encode(json.dumps({"alg":"HS256","typ":"JWT"}, separators=(",", ":")).encode()).decode().rstrip("=")
    payload = base64.urlsafe_b64encode(json.dumps({"sub":user_id,"iat":int(time.time()),"exp":int(time.time())+TOKEN_MINUTES*60}, separators=(",", ":")).encode()).decode().rstrip("=")
    body = f"{header}.{payload}"
    signature = base64.urlsafe_b64encode(hmac.new(SECRET, body.encode(), hashlib.sha256).digest()).decode().rstrip("=")
    return f"{body}.{signature}"

def decode_token(token: str) -> str:
    try:
        if len(token) > 4096: raise ValueError()
        header, payload, signature = token.split(".")
        decoded_header = json.loads(base64.urlsafe_b64decode(header + "=" * (-len(header) % 4)))
        if decoded_header != {"alg":"HS256", "typ":"JWT"}: raise ValueError()
        body = f"{header}.{payload}"
        expected = base64.urlsafe_b64encode(hmac.new(SECRET, body.encode(), hashlib.sha256).digest()).decode().rstrip("=")
        if not hmac.compare_digest(signature, expected): raise ValueError()
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        now = int(time.time())
        if not isinstance(data.get("sub"), str) or not data["sub"]: raise ValueError()
        if not isinstance(data.get("exp"), int) or data["exp"] <= now: raise ValueError()
        if not isinstance(data.get("iat"), int) or data["iat"] > now + 60: raise ValueError()
        return data["sub"]
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired access token")

def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if not credentials: raise HTTPException(status_code=401, detail="Authentication required")
    user = db.get(User, decode_token(credentials.credentials))
    if not user or not user.is_active: raise HTTPException(status_code=401, detail="Account unavailable")
    if os.getenv("REQUIRE_EMAIL_VERIFY", "false").lower() == "true" and not user.is_verified:
        raise HTTPException(status_code=403, detail="Email address not verified. Verify your email to continue.")
    return user

def admin_user(user: User = Depends(current_user)) -> User:
    if user.role not in ("admin", "superadmin"): raise HTTPException(status_code=403, detail="Administrator access required")
    return user
