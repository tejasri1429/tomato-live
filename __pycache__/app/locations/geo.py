import time
import redis.asyncio as redis

RIDERS_GEO_KEY = "riders:geo"
RIDER_SEEN_HASH = "riders:last_seen"
RIDER_STATUS_HASH = "riders:status"


async def record_rider_ping(
    r: redis.Redis,
    rider_id: str,
    lat: float,
    lon: float,
    now_ts: int | None = None,
) -> None:
    ts = int(time.time()) if now_ts is None else now_ts
    async with r.pipeline(transaction=True) as pipe:
        pipe.geoadd(RIDERS_GEO_KEY, (lon, lat, rider_id))
        pipe.hset(RIDER_SEEN_HASH, rider_id, str(ts))
        pipe.hset(RIDER_STATUS_HASH, rider_id, "ONLINE")
        await pipe.execute()


async def sweep_offline_riders(
    r: redis.Redis,
    offline_after_sec: int = 60,
    now_ts: int | None = None,
) -> list[str]:
    ts = int(time.time()) if now_ts is None else now_ts
    seen_map = await r.hgetall(RIDER_SEEN_HASH)
    marked_offline: list[str] = []

    for rider_id, last_seen_raw in seen_map.items():
        last_seen = int(last_seen_raw)
        if ts - last_seen > offline_after_sec:
            status = await r.hget(RIDER_STATUS_HASH, rider_id)
            if status != "OFFLINE":
                await r.hset(RIDER_STATUS_HASH, rider_id, "OFFLINE")
                marked_offline.append(rider_id)

    return marked_offline


async def find_nearby_riders(
    r: redis.Redis,
    lat: float,
    lon: float,
    radius_km: float = 5.0,
    limit: int = 10,
) -> list[tuple[str, float]]:
    results = await r.geosearch(
        RIDERS_GEO_KEY,
        longitude=lon,
        latitude=lat,
        radius=radius_km,
        unit="km",
        sort="ASC",
        count=limit,
        withdist=True,
    )
    online_riders: list[tuple[str, float]] = []
    for rider_id, dist_km in results:
        status = await r.hget(RIDER_STATUS_HASH, rider_id)
        if status == "ONLINE":
            online_riders.append((rider_id, float(dist_km)))
    return online_riders