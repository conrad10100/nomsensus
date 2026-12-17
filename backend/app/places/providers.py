import hashlib
import random
from typing import Protocol

import httpx

from app.places.models import CityLocation, Cuisine, Location, Restaurant


class PlacesProvider(Protocol):
    async def search(
        self, cuisine: Cuisine, location: Location, price_levels: list[int]
    ) -> list[Restaurant]:
        """Return unscored candidate restaurants for one cuisine."""
        ...


TEXT_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
NEARBY_SEARCH_URL = "https://places.googleapis.com/v1/places:searchNearby"

PRICE_TO_GOOGLE = {
    1: "PRICE_LEVEL_INEXPENSIVE",
    2: "PRICE_LEVEL_MODERATE",
    3: "PRICE_LEVEL_EXPENSIVE",
    4: "PRICE_LEVEL_VERY_EXPENSIVE",
}
GOOGLE_TO_PRICE = {v: k for k, v in PRICE_TO_GOOGLE.items()}

# Only request the fields we use: the field mask decides which billing SKU applies.
FIELD_MASK = ",".join(
    f"places.{f}"
    for f in [
        "id",
        "displayName",
        "rating",
        "userRatingCount",
        "priceLevel",
        "formattedAddress",
        "googleMapsUri",
        "businessStatus",
    ]
)


class GooglePlacesProvider:
    def __init__(self, api_key: str, http: httpx.AsyncClient, radius_m: int):
        self._api_key = api_key
        self._http = http
        self._radius_m = radius_m

    async def search(
        self, cuisine: Cuisine, location: Location, price_levels: list[int]
    ) -> list[Restaurant]:
        if isinstance(location, CityLocation):
            url = TEXT_SEARCH_URL
            body: dict = {
                "textQuery": f"{cuisine.label} restaurants in {location.city}",
                "includedType": cuisine.place_type,
                "strictTypeFiltering": True,
                "pageSize": 20,
            }
            if price_levels:
                body["priceLevels"] = [PRICE_TO_GOOGLE[p] for p in price_levels]
        else:
            url = NEARBY_SEARCH_URL
            body = {
                "includedTypes": [cuisine.place_type],
                "maxResultCount": 20,
                "rankPreference": "POPULARITY",
                "locationRestriction": {
                    "circle": {
                        "center": {"latitude": location.lat, "longitude": location.lng},
                        "radius": float(self._radius_m),
                    }
                },
            }

        resp = await self._http.post(
            url,
            json=body,
            headers={"X-Goog-Api-Key": self._api_key, "X-Goog-FieldMask": FIELD_MASK},
        )
        resp.raise_for_status()

        results = []
        for p in resp.json().get("places", []):
            if p.get("businessStatus", "OPERATIONAL") != "OPERATIONAL" or "rating" not in p:
                continue
            price = GOOGLE_TO_PRICE.get(p.get("priceLevel"))
            # Nearby search can't filter by price server-side, so filter here for both.
            if price_levels and price not in price_levels:
                continue
            results.append(
                Restaurant(
                    id=p["id"],
                    name=p.get("displayName", {}).get("text", "Unknown"),
                    cuisine=cuisine.key,
                    rating=p["rating"],
                    rating_count=p.get("userRatingCount", 0),
                    price_level=price,
                    address=p.get("formattedAddress"),
                    maps_url=p.get("googleMapsUri"),
                )
            )
        return results


class FakePlacesProvider:
    """Deterministic made-up restaurants for local development and tests."""

    async def search(
        self, cuisine: Cuisine, location: Location, price_levels: list[int]
    ) -> list[Restaurant]:
        loc = location.city if isinstance(location, CityLocation) else f"{location.lat:.2f},{location.lng:.2f}"
        seed = hashlib.sha256(f"{cuisine.key}|{loc.lower()}".encode()).hexdigest()
        rng = random.Random(seed)
        results = []
        for i in range(15):
            price = rng.randint(1, 4)
            if price_levels and price not in price_levels:
                continue
            results.append(
                Restaurant(
                    id=f"fake-{seed[:8]}-{i}",
                    name=f"{cuisine.label} Spot #{i + 1}",
                    cuisine=cuisine.key,
                    rating=round(rng.uniform(3.5, 5.0), 1),
                    rating_count=rng.randint(3, 3000),
                    price_level=price,
                    address=f"{100 + i} Main St, {loc}",
                )
            )
        return results
