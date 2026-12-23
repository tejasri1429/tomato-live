import hashlib
import hmac
import json
import time
from fastapi import APIRouter, Header, HTTPException, Request

router = APIRouter()
SEEN_EVENTS: set[str] = set()

def verify_signature(raw_body: bytes, sig_header: str, secret: str, max_age_sec: int = 300) -> None:
    parts = dict(item.split("=", 1) for item in sig_header.split(",") if "=" in item)
    ts = parts.get("t")
    v1 = parts.get("v1")
    if not ts or not v1:
        raise HTTPException(status_code=401, detail={"code": "BAD_SIGNATURE", "message": "Missing t or v1"})

    if abs(int(time.time()) - int(ts)) > max_age_sec:
        raise HTTPException(status_code=401, detail={"code": "STALE_SIGNATURE", "message": "Timestamp expired"})

    signed_payload = f"{ts}.".encode("utf-8") + raw_body
    expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, v1):
        raise HTTPException(status_code=401, detail={"code": "INVALID_SIGNATURE", "message": "HMAC mismatch"})

@router.post("/api/payments/webhook")
async def payment_webhook(request: Request, x_signature: str = Header(default="")):
    raw_body = await request.body()
    secret = "whsec_aiopen_r2_test"
    verify_signature(raw_body, x_signature, secret)

    payload = json.loads(raw_body.decode("utf-8"))
    event_id = payload.get("id")
    if event_id in SEEN_EVENTS:
        return {"status": "duplicate_ignored", "event_id": event_id}

    SEEN_EVENTS.add(event_id)
    return {"status": "verified", "event_id": event_id}