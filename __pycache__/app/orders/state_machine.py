from fastapi import HTTPException

ALLOWED_TRANSITIONS = {
    "PLACED": {"ACCEPTED", "CANCELLED"},
    "ACCEPTED": {"READY", "CANCELLED"},
    "READY": {"PICKED_UP"},
    "PICKED_UP": {"DELIVERED"},
    "DELIVERED": set(),
    "CANCELLED": set(),
}

def validate_transition(current: str, target: str, paid: bool) -> None:
    if target not in ALLOWED_TRANSITIONS.get(current, set()):
        raise HTTPException(
            status_code=409,
            detail={"code": "INVALID_TRANSITION", "message": f"{current} -> {target} not allowed"},
        )
    if current == "PLACED" and target == "ACCEPTED" and not paid:
        raise HTTPException(
            status_code=409,
            detail={"code": "PAYMENT_REQUIRED", "message": "Order must be paid before accepting"},
        )