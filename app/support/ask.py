from fastapi import APIRouter, HTTPException
from app.dispatch.worker import DispatchWorker

router = APIRouter()


def build_support_router(orders_store: dict, worker: DispatchWorker) -> APIRouter:
    @router.get("/api/support/orders/{order_id}")
    async def ask_order_status(order_id: str) -> dict:
        order = orders_store.get(order_id)
        if not order:
            raise HTTPException(status_code=404, detail={"code": "ORDER_NOT_FOUND"})

        offer = worker.active_offers.get(order_id)
        assigned = worker.assigned_rider.get(order_id)

        return {
            "order_id": order_id,
            "state": order.get("state"),
            "payment_status": order.get("payment_status"),
            "assigned_rider_id": assigned,
            "active_offer": (
                {"rider_id": offer.rider_id, "status": offer.status}
                if offer
                else None
            ),
        }

    return router
