import hashlib, hmac, secrets
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException, Request
from .db import connect, now

def hash_password(password):
    salt=secrets.token_hex(16)
    digest=hashlib.pbkdf2_hmac("sha256",password.encode(),bytes.fromhex(salt),600000).hex()
    return f"{salt}:{digest}"

def verify_password(password, stored):
    try:
        salt,digest=stored.split(":")
        result=hashlib.pbkdf2_hmac("sha256",password.encode(),bytes.fromhex(salt),600000).hex()
        return hmac.compare_digest(result,digest)
    except (ValueError,AttributeError): return False

def token_hash(token): return hashlib.sha256(token.encode()).hexdigest()
def create_session(db,email):
    token=secrets.token_urlsafe(32)
    db.execute("DELETE FROM sessions WHERE expires_at <= ?",(now(),))
    db.execute("INSERT INTO sessions VALUES (?,?,?)",(token_hash(token),email,(datetime.now(timezone.utc)+timedelta(hours=12)).isoformat(timespec="microseconds")))
    return token

def current_user(request:Request):
    token=request.cookies.get("medishift_session")
    if not token: raise HTTPException(401,"Sign in required.")
    with connect() as db:
        user=db.one("""SELECT u.email,u.name,u.role,u.staff_id,p.role AS staff_role FROM sessions s
                        JOIN user_accounts u ON u.email=s.email
                        LEFT JOIN staff_profiles p ON p.id=u.staff_id
                        WHERE s.token_hash=? AND s.expires_at>? AND u.active=1
                        AND (u.role!='Staff' OR (p.id IS NOT NULL AND p.active=1))""",(token_hash(token),now()))
    if not user: raise HTTPException(401,"Session expired. Sign in again.")
    return profile_view(user)

def profile_view(user):
    role=user["role"]
    staff_role=user.get("staff_role") if role=="Staff" else None
    portal={"Admin":"admin","Operations Manager":"operations","HR":"hr","Finance":"finance","Reception":"reception"}.get(role)
    if role=="Staff":
        portal={"Doctor":"doctor","Nurse":"nurse","Pharmacist":"pharmacist","Lab Tech":"lab"}.get(staff_role,"staff")
    return {**user, "staff_role":staff_role, "portal":portal}

def permit(user,*roles):
    if user["role"] not in ("Admin",*roles):
        raise HTTPException(403,"Your role cannot perform this action.")
