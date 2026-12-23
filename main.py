import asyncio
import os
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

from app.dispatch.worker import DispatchWorker
from app.payments.webhook import router as webhook_router
from app.realtime.sse import order_event_stream
from app.support.ask import build_support_router

worker = DispatchWorker(offer_timeout_sec=30.0, poll_interval_sec=1.0)


async def _background_dispatch_loop() -> None:
    while True:
        async def get_candidates(order_id: str) -> list[str]:
            return ["r_1", "rider_2", "rider_3"]

        await worker.rotate_expired_offers(get_candidates)
        await asyncio.sleep(worker.poll_interval_sec)


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(_background_dispatch_loop())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="Tomato Live", lifespan=lifespan)
app.include_router(webhook_router)

IDEMPOTENCY_ORDERS: dict[str, dict] = {}
ORDERS: dict[str, dict] = {}

app.include_router(build_support_router(ORDERS, worker))


class CreateOrderReq(BaseModel):
    restaurant_id: str
    total: float


@app.exception_handler(HTTPException)
async def http_err_handler(_: Request, exc: HTTPException):
    detail = (
        exc.detail
        if isinstance(exc.detail, dict)
        else {"code": "HTTP_ERROR", "message": str(exc.detail)}
    )
    return JSONResponse(status_code=exc.status_code, content={"error": detail})


@app.exception_handler(RequestValidationError)
async def val_err_handler(_: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"error": {"code": "VALIDATION_ERROR", "message": str(exc.errors())}},
    )


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/orders", status_code=201)
def create_order(body: CreateOrderReq, idempotency_key: str | None = Header(default=None)):
    if idempotency_key and idempotency_key in IDEMPOTENCY_ORDERS:
        return IDEMPOTENCY_ORDERS[idempotency_key]

    order_id = f"ord_{uuid.uuid4().hex[:10]}"
    order = {"id": order_id, "status": "PLACED", "total": body.total, "paid": False}
    ORDERS[order_id] = order
    if idempotency_key:
        IDEMPOTENCY_ORDERS[idempotency_key] = order
    return order


@app.post("/api/eval/actors")
def eval_actors():
    if os.getenv("ENABLE_EVAL_HOOKS", "false").lower() != "true":
        raise HTTPException(
            status_code=404,
            detail={"code": "NOT_FOUND", "message": "Eval hooks disabled"},
        )
    return {
        "riders": [{"id": "r_1", "token": "tok_r1", "capacity": 2}],
        "restaurants": [{"id": "rest_1", "token": "tok_rest1"}],
        "customers": [{"id": "c_1", "token": "tok_c1"}],
    }


@app.get("/api/orders/{order_id}/stream")
async def stream_order(order_id: str):
    return StreamingResponse(
        order_event_stream(order_id),
        media_type="text/event-stream",
    ) /