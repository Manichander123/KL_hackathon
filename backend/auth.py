"""
JWT authentication logic backed by MongoDB.
- Password hashing with bcrypt (via passlib)
- JWT creation / verification with python-jose
- Session persistence in MongoDB sessions collection
"""
import os
from datetime import datetime, timedelta
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
import bcrypt
import database as db_module

# ── Configuration ──────────────────────────────────────────────────────────────
SECRET_KEY = os.environ.get("JWT_SECRET_KEY", os.environ.get("JWT_SECRET", "cyberguard_secret_key_2024"))
ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = int(os.environ.get("JWT_EXPIRE_HOURS", "24"))

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)


# ── Helpers ────────────────────────────────────────────────────────────────────

def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))
    except Exception:
        return False


def get_password_hash(password: str) -> str:
    # Ensure password is under 72 bytes for bcrypt natively
    return bcrypt.hashpw(password[:71].encode('utf-8'), bcrypt.gensalt()).decode('utf-8')


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(hours=JWT_EXPIRE_HOURS))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


# ── MongoDB-backed user operations ────────────────────────────────────────────

async def create_user_in_db(name: str, email: str, password: str) -> dict:
    """Register a new user. Raises ValueError if email taken."""
    if db_module.users_collection is None:
        raise RuntimeError("MongoDB not connected")
    existing = await db_module.users_collection.find_one({"email": email})
    if existing:
        raise ValueError("Email already registered")
    doc = {
        "name": name,
        "email": email,
        "hashed_password": get_password_hash(password),
        "role": "analyst",
        "created_at": datetime.utcnow(),
    }
    result = await db_module.users_collection.insert_one(doc)
    doc["_id"] = result.inserted_id
    return doc


async def authenticate_user_in_db(email: str, password: str):
    """Return user dict if credentials valid, else None."""
    if db_module.users_collection is None:
        return None
    user = await db_module.users_collection.find_one({"email": email})
    if not user:
        return None
    if not verify_password(password, user["hashed_password"]):
        return None
    return user


async def save_session(user_id: str, token: str) -> dict:
    """Persist JWT session to MongoDB."""
    if db_module.sessions_collection is None:
        return {}
    doc = {
        "user_id": user_id,
        "token": token,
        "created_at": datetime.utcnow(),
        "expires_at": datetime.utcnow() + timedelta(hours=JWT_EXPIRE_HOURS),
    }
    await db_module.sessions_collection.insert_one(doc)
    return doc


async def delete_session(token: str):
    """Remove session on logout."""
    if db_module.sessions_collection is None:
        return
    await db_module.sessions_collection.delete_one({"token": token})


# ── Dependency: get_current_user ───────────────────────────────────────────────

async def get_current_user(token: str = Depends(oauth2_scheme)):
    """FastAPI dependency — validates JWT + session, returns user dict."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if token is None:
        raise credentials_exception

    # Decode JWT
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        user_id: str = payload.get("user_id")
        if email is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    # Verify session still exists and is not expired
    if db_module.sessions_collection is not None:
        session = await db_module.sessions_collection.find_one({"token": token})
        if session is None:
            raise credentials_exception
        if session.get("expires_at") and session["expires_at"] < datetime.utcnow():
            await db_module.sessions_collection.delete_one({"token": token})
            raise credentials_exception

    # Fetch user from DB
    if db_module.users_collection is None:
        raise credentials_exception
    user = await db_module.users_collection.find_one({"email": email})
    if user is None:
        raise credentials_exception

    return {
        "id": str(user["_id"]),
        "name": user["name"],
        "email": user["email"],
        "role": user.get("role", "analyst"),
    }
