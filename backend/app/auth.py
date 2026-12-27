import base64
import hashlib
import hmac
import re
import secrets
import time
import uuid
from datetime import datetime, timezone

import jwt
from fastapi import HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from . import db, config

token_scheme = HTTPBearer(auto_error=False)
SECRET = ""

def now():
    return datetime.now(timezone.utc).isoformat()

def hash_password(password):
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=64)
    return base64.b64encode(salt + key).decode()

def verify(password, stored):
    try:
        raw = base64.b64decode(stored)
        key = hashlib.scrypt(password.encode(), salt=raw[:16], n=2**14, r=8, p=1, dklen=64)
        return hmac.compare_digest(key, raw[16:])
    except (ValueError, TypeError):
        return False

def public(row):
    return {k: row[k] for k in ("id", "email", "name", "role")}

def issue(row):
    t = int(time.time())
    return {"token": jwt.encode({"sub":row["id"], "iat":t, "exp":t+86400}, SECRET, algorithm="HS256"), "user":public(row)}

def seed_admin():
    if not (config.ADMIN_EMAIL and config.ADMIN_PASSWORD):
        return
    if len(config.ADMIN_PASSWORD) < 12:
        raise RuntimeError("ADMIN_PASSWORD must contain at least 12 characters")
    with db.connect() as c:
        existing = c.execute("SELECT id, role, password_hash FROM users WHERE email=?", (config.ADMIN_EMAIL.lower(),)).fetchone()
        if existing:
            if existing["role"] != "admin":
                raise RuntimeError("Configured admin email already belongs to a fan")
            if not verify(config.ADMIN_PASSWORD, existing["password_hash"]):
                c.execute("UPDATE users SET password_hash=? WHERE id=?", (hash_password(config.ADMIN_PASSWORD), existing["id"]))
            return
        c.execute("INSERT INTO users VALUES (?,?,?,?,?,?)", (str(uuid.uuid4()),config.ADMIN_EMAIL.lower(),"Match Admin",hash_password(config.ADMIN_PASSWORD),"admin",now()))

def signup(email,password,name):
    email = email.strip().lower()
    name = name.strip()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or not name:
        raise HTTPException(422,"Valid email and name required")
    password_hash=hash_password(password)
    with db.connect() as c:
        try:
            user_id=str(uuid.uuid4())
            c.execute("INSERT INTO users VALUES (?,?,?,?,?,?)",(user_id,email,name,password_hash,"fan",now()))
        except __import__("sqlite3").IntegrityError:
            raise HTTPException(409,"Email already registered")
        return issue(c.execute("SELECT * FROM users WHERE id=?",(user_id,)).fetchone())

def login(email,password):
    with db.connect() as c:
        row=c.execute("SELECT * FROM users WHERE email=?",(email.strip().lower(),)).fetchone()
    if not row:
        hash_password(password) # comparable work even for an unknown account
        raise HTTPException(401,"Invalid email or password")
    if not verify(password,row["password_hash"]):
        raise HTTPException(401,"Invalid email or password")
    return issue(row)

async def current_user(request: Request):
    cred=await token_scheme(request)
    if not isinstance(cred,HTTPAuthorizationCredentials):
        raise HTTPException(401,"Bearer token required")
    try:
        payload=jwt.decode(cred.credentials, SECRET, algorithms=["HS256"], options={"require":["exp","sub"]})
        with db.connect() as c:
            row=c.execute("SELECT * FROM users WHERE id=?",(payload["sub"],)).fetchone()
        if row is None:
            raise ValueError()
        return public(row)
    except (jwt.PyJWTError,ValueError,KeyError):
        raise HTTPException(401,"Invalid or expired token")

async def admin_user(request: Request):
    user=await current_user(request)
    if user["role"]!="admin":
        raise HTTPException(403,"Admin access required")
    return user
