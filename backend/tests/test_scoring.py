from app.places.models import Restaurant
from app.voting.scoring import tally


def restaurants(*ids: str) -> list[Restaurant]:
    return [Restaurant(id=i, name=i, cuisine="x", rating=4.0, rating_count=10, score=4.0) for i in ids]


def test_positional_points_top_three():
    rs = restaurants("a", "b", "c", "d")
    results = tally([["a", "b", "c"], ["b", "a"], ["b", "d"]], rs)
    assert [(x.restaurant.id, x.points) for x in results] == [("b", 14), ("a", 9), ("d", 4)]


def test_tie_breaks_on_first_place_votes_then_score():
    rs = restaurants("a", "b", "x", "y", "z", "w")
    rs[2].score = 4.5
    # a, b and x all get 5 points. a and x each have a first-place vote; b has none.
    # x beats a on rating score.
    results = tally([["a", "b"], ["x", "y", "z", "w", "b"]], rs)
    assert [(x.restaurant.id, x.points) for x in results] == [("x", 5), ("a", 5), ("b", 5)]


def test_unvoted_restaurants_are_not_results():
    assert [x.restaurant.id for x in tally([["a"]], restaurants("a", "b", "c"))] == ["a"]
