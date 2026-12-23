import asyncio
import time
from dataclasses import dataclass
from typing import Callable, Awaitable


@dataclass
class DispatchOffer:
    order_id: str
    rider_id: str
    expires_at: float
    status: str = "PENDING"  # PENDING | ACCEPTED | EXPIRED


class DispatchWorker:
    def __init__(
        self,
        offer_timeout_sec: float = 30.0,
        poll_interval_sec: float = 1.0,
    ) -> None:
        self.offer_timeout_sec = offer_timeout_sec
        self.poll_interval_sec = poll_interval_sec
        self.active_offers: dict[str, DispatchOffer] = {}
        self.assigned_rider: dict[str, str] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    def _get_lock(self, order_id: str) -> asyncio.Lock:
        if order_id not in self._locks:
            self._locks[order_id] = asyncio.Lock()
        return self._locks[order_id]

    def send_offer(self, order_id: str, rider_id: str, now: float | None = None) -> DispatchOffer:
        ts = time.monotonic() if now is None else now
        offer = DispatchOffer(
            order_id=order_id,
            rider_id=rider_id,
            expires_at=ts + self.offer_timeout_sec,
            status="PENDING",
        )
        self.active_offers[order_id] = offer
        return offer

    async def accept_offer(self, order_id: str, rider_id: str) -> dict:
        async with self._get_lock(order_id):
            if order_id in self.assigned_rider:
                return {
                    "accepted": False,
                    "reason": "ALREADY_ASSIGNED",
                    "rider_id": self.assigned_rider[order_id],
                }

            offer = self.active_offers.get(order_id)
            if not offer or offer.status != "PENDING" or offer.rider_id != rider_id:
                return {"accepted": False, "reason": "INVALID_OR_EXPIRED_OFFER"}

            if time.monotonic() > offer.expires_at:
                offer.status = "EXPIRED"
                return {"accepted": False, "reason": "OFFER_EXPIRED"}

            offer.status = "ACCEPTED"
            self.assigned_rider[order_id] = rider_id
            return {"accepted": True, "order_id": order_id, "rider_id": rider_id}

    async def rotate_expired_offers(
        self,
        get_candidates: Callable[[str], Awaitable[list[str]]],
        now: float | None = None,
    ) -> list[DispatchOffer]:
        ts = time.monotonic() if now is None else now
        rotated: list[DispatchOffer] = []

        for order_id, offer in list(self.active_offers.items()):
            if order_id in self.assigned_rider:
                continue
            if offer.status == "PENDING" and ts >= offer.expires_at:
                offer.status = "EXPIRED"
                candidates = await get_candidates(order_id)
                next_rider = next((r for r in candidates if r != offer.rider_id), None)
                if next_rider:
                    rotated.append(self.send_offer(order_id, next_rider, now=ts))

        return rotated