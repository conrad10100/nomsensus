from datetime import datetime, timezone

from redis.asyncio import Redis


async def allow_room_creation(redis: Redis, limit_per_day: int) -> bool:
    """Global cap across all users, reset each UTC day, to bound Places API spend."""
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    key = f"ratelimit:create-room:{day}"
    async with redis.pipeline(transaction=True) as pipe:
        pipe.incr(key)
        pipe.expire(key, 24 * 60 * 60, nx=True)
        count, _ = await pipe.execute()
    return count <= limit_per_day
