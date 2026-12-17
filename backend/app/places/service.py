import asyncio
from collections import deque

from pydantic import TypeAdapter
from redis.asyncio import Redis

from app.config import Settings
from app.places.models import CUISINES, CityLocation, Restaurant, SearchFilters
from app.places.providers import PlacesProvider

_restaurant_list = TypeAdapter(list[Restaurant])


def bayesian_score(rating: float, count: int, prior_mean: float, prior_weight: int) -> float:
    return (count * rating + prior_weight * prior_mean) / (count + prior_weight)


def pick_top(
    per_cuisine: list[list[Restaurant]], n: int, prior_mean: float, prior_weight: int
) -> list[Restaurant]:
    """Score each cuisine's candidates, then take the best from each in turn so
    every selected cuisine is represented. Returns best-first."""
    queues = []
    for candidates in per_cuisine:
        scored = [
            r.model_copy(
                update={"score": round(bayesian_score(r.rating, r.rating_count, prior_mean, prior_weight), 4)}
            )
            for r in candidates
        ]
        scored.sort(key=lambda r: r.score, reverse=True)
        queues.append(deque(scored))

    picked: list[Restaurant] = []
    seen: set[str] = set()
    while len(picked) < n and any(queues):
        for q in queues:
            while q and q[0].id in seen:
                q.popleft()
            if q and len(picked) < n:
                r = q.popleft()
                seen.add(r.id)
                picked.append(r)

    picked.sort(key=lambda r: r.score, reverse=True)
    return picked


def cache_key(filters: SearchFilters) -> str:
    loc = filters.location
    if isinstance(loc, CityLocation):
        where = "city:" + " ".join(loc.city.lower().split())
    else:
        # ~1 km grid so nearby rooms share cache entries.
        where = f"pt:{loc.lat:.2f},{loc.lng:.2f}"
    cuisines = ",".join(filters.cuisines)
    prices = ",".join(map(str, filters.price_levels)) or "any"
    return f"places:v1:{where}|{cuisines}|{prices}"


class PlacesService:
    def __init__(self, provider: PlacesProvider, redis: Redis, settings: Settings):
        self._provider = provider
        self._redis = redis
        self._settings = settings

    async def top_restaurants(self, filters: SearchFilters) -> list[Restaurant]:
        key = cache_key(filters)
        if cached := await self._redis.get(key):
            return _restaurant_list.validate_json(cached)

        per_cuisine = await asyncio.gather(
            *(
                self._provider.search(CUISINES[c], filters.location, filters.price_levels)
                for c in filters.cuisines
            )
        )
        s = self._settings
        top = pick_top(list(per_cuisine), s.restaurants_per_room, s.rating_prior_mean, s.rating_prior_weight)
        # Short TTL: Google's terms restrict long-term storage of Places content.
        await self._redis.set(key, _restaurant_list.dump_json(top), ex=s.places_cache_ttl_seconds)
        return top
