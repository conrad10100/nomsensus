from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator


@dataclass(frozen=True)
class Cuisine:
    key: str
    label: str
    place_type: str  # Google Places "Table A" type


CUISINES: dict[str, Cuisine] = {
    c.key: c
    for c in [
        Cuisine("american", "American", "american_restaurant"),
        Cuisine("chinese", "Chinese", "chinese_restaurant"),
        Cuisine("french", "French", "french_restaurant"),
        Cuisine("greek", "Greek", "greek_restaurant"),
        Cuisine("indian", "Indian", "indian_restaurant"),
        Cuisine("italian", "Italian", "italian_restaurant"),
        Cuisine("japanese", "Japanese", "japanese_restaurant"),
        Cuisine("korean", "Korean", "korean_restaurant"),
        Cuisine("mediterranean", "Mediterranean", "mediterranean_restaurant"),
        Cuisine("mexican", "Mexican", "mexican_restaurant"),
        Cuisine("middle_eastern", "Middle Eastern", "middle_eastern_restaurant"),
        Cuisine("pizza", "Pizza", "pizza_restaurant"),
        Cuisine("ramen", "Ramen", "ramen_restaurant"),
        Cuisine("seafood", "Seafood", "seafood_restaurant"),
        Cuisine("sushi", "Sushi", "sushi_restaurant"),
        Cuisine("thai", "Thai", "thai_restaurant"),
        Cuisine("vegetarian", "Vegetarian", "vegetarian_restaurant"),
        Cuisine("vietnamese", "Vietnamese", "vietnamese_restaurant"),
    ]
}

MAX_CUISINES = 3


class CityLocation(BaseModel):
    kind: Literal["city"] = "city"
    city: str = Field(min_length=1, max_length=100)


class PointLocation(BaseModel):
    kind: Literal["point"] = "point"
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


Location = Annotated[CityLocation | PointLocation, Field(discriminator="kind")]


class SearchFilters(BaseModel):
    cuisines: list[str] = Field(min_length=1, max_length=MAX_CUISINES)
    # 1 = $ ... 4 = $$$$. Empty means any price.
    price_levels: list[Annotated[int, Field(ge=1, le=4)]] = []
    location: Location

    @field_validator("cuisines")
    @classmethod
    def known_cuisines(cls, v: list[str]) -> list[str]:
        unknown = [c for c in v if c not in CUISINES]
        if unknown:
            raise ValueError(f"unknown cuisines: {', '.join(unknown)}")
        return sorted(set(v))

    @field_validator("price_levels")
    @classmethod
    def dedupe_prices(cls, v: list[int]) -> list[int]:
        return sorted(set(v))


class Restaurant(BaseModel):
    id: str
    name: str
    cuisine: str
    rating: float
    rating_count: int
    price_level: int | None = None
    address: str | None = None
    maps_url: str | None = None
    score: float = 0.0
