from pydantic import BaseModel

from app.places.models import Restaurant

MAX_PICKS = 5


class Result(BaseModel):
    restaurant: Restaurant
    points: int
    first_place_votes: int


def tally(ballots: list[list[str]], restaurants: list[Restaurant], top: int = 3) -> list[Result]:
    """Positional scoring: 1st pick = 5 points, 2nd = 4, ... 5th = 1.
    Ties break on first-place votes, then on the restaurant's rating score."""
    by_id = {r.id: r for r in restaurants}
    points = dict.fromkeys(by_id, 0)
    firsts = dict.fromkeys(by_id, 0)

    for ballot in ballots:
        for rank, rid in enumerate(ballot):
            if rid in points:
                points[rid] += MAX_PICKS - rank
        if ballot and ballot[0] in firsts:
            firsts[ballot[0]] += 1

    order = sorted(by_id, key=lambda rid: (points[rid], firsts[rid], by_id[rid].score), reverse=True)
    return [
        Result(restaurant=by_id[rid], points=points[rid], first_place_votes=firsts[rid])
        for rid in order[:top]
        if points[rid] > 0
    ]
