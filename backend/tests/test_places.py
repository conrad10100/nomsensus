import json

import httpx
import pytest

from app.places.models import CUISINES, CityLocation, PointLocation, Restaurant, SearchFilters
from app.places.providers import GooglePlacesProvider
from app.places.service import bayesian_score, cache_key, pick_top


def r(id: str, cuisine: str, rating: float, count: int) -> Restaurant:
    return Restaurant(id=id, name=id, cuisine=cuisine, rating=rating, rating_count=count)


def test_few_perfect_reviews_lose_to_many_good_reviews():
    assert bayesian_score(4.6, 3000, 4.2, 200) > bayesian_score(5.0, 4, 4.2, 200)


def test_pick_top_interleaves_cuisines_and_dedupes():
    chinese = [r("a", "chinese", 4.9, 5000), r("b", "chinese", 4.8, 5000), r("shared", "chinese", 4.7, 5000)]
    thai = [r("shared", "thai", 4.7, 5000), r("t", "thai", 3.0, 50)]
    picked = pick_top([chinese, thai], 3, 4.2, 200)
    ids = [p.id for p in picked]
    assert len(ids) == len(set(ids)) == 3
    # Thai gets a slot even though both Chinese places outscore it.
    assert {"a", "shared"} <= set(ids)
    assert picked == sorted(picked, key=lambda p: p.score, reverse=True)


def test_cache_key_normalizes_city_and_rounds_points():
    a = SearchFilters(cuisines=["thai", "chinese"], location=CityLocation(city="  New   York "))
    b = SearchFilters(cuisines=["chinese", "thai"], location=CityLocation(city="new york"))
    assert cache_key(a) == cache_key(b)
    p1 = SearchFilters(cuisines=["thai"], location=PointLocation(lat=43.6532, lng=-79.3832))
    p2 = SearchFilters(cuisines=["thai"], location=PointLocation(lat=43.6511, lng=-79.3801))
    assert cache_key(p1) == cache_key(p2)


def test_filters_reject_unknown_and_too_many_cuisines():
    with pytest.raises(ValueError):
        SearchFilters(cuisines=["martian"], location=CityLocation(city="Toronto"))
    with pytest.raises(ValueError):
        SearchFilters(cuisines=["thai", "chinese", "indian", "korean"], location=CityLocation(city="Toronto"))


GOOGLE_PLACES = {
    "places": [
        {"id": "p1", "displayName": {"text": "Cheap Eats"}, "rating": 4.5, "userRatingCount": 100,
         "priceLevel": "PRICE_LEVEL_INEXPENSIVE", "businessStatus": "OPERATIONAL"},
        {"id": "p2", "displayName": {"text": "Fancy"}, "rating": 4.8, "userRatingCount": 900,
         "priceLevel": "PRICE_LEVEL_VERY_EXPENSIVE"},
        {"id": "p3", "displayName": {"text": "Closed"}, "rating": 4.9, "userRatingCount": 900,
         "priceLevel": "PRICE_LEVEL_INEXPENSIVE", "businessStatus": "CLOSED_PERMANENTLY"},
        {"id": "p4", "displayName": {"text": "No rating"}, "priceLevel": "PRICE_LEVEL_INEXPENSIVE"},
    ]
}


def _mock_google(requests: list[httpx.Request]) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=GOOGLE_PLACES)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_google_city_uses_text_search_with_price_filter():
    requests: list[httpx.Request] = []
    provider = GooglePlacesProvider("key", _mock_google(requests), 3000)
    results = await provider.search(CUISINES["chinese"], CityLocation(city="Toronto"), [1])

    body = json.loads(requests[0].content)
    assert requests[0].url.path.endswith("places:searchText")
    assert requests[0].headers["X-Goog-Api-Key"] == "key"
    assert body["textQuery"] == "Chinese restaurants in Toronto"
    assert body["priceLevels"] == ["PRICE_LEVEL_INEXPENSIVE"]
    # Closed, unrated, and out-of-budget places are dropped.
    assert [x.id for x in results] == ["p1"]


async def test_google_point_uses_nearby_search():
    requests: list[httpx.Request] = []
    provider = GooglePlacesProvider("key", _mock_google(requests), 2500)
    results = await provider.search(CUISINES["thai"], PointLocation(lat=43.65, lng=-79.38), [])

    body = json.loads(requests[0].content)
    assert requests[0].url.path.endswith("places:searchNearby")
    assert body["includedTypes"] == ["thai_restaurant"]
    assert body["locationRestriction"]["circle"]["radius"] == 2500.0
    assert {x.id for x in results} == {"p1", "p2"}
