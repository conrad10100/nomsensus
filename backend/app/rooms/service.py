import json
import secrets
import time

from pydantic import TypeAdapter
from redis.asyncio import Redis

from app.config import Settings
from app.places.models import Restaurant, SearchFilters
from app.places.service import PlacesService
from app.rooms.models import (
    CreateRoomResponse,
    JoinRoomResponse,
    Participant,
    RoomState,
)
from app.voting.scoring import tally

# No 0/O, 1/I/L so codes are easy to read aloud.
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 6
MIN_RESTAURANTS = 3

_restaurant_list = TypeAdapter(list[Restaurant])


class RoomError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _meta(code: str) -> str:
    return f"room:{code}"


def _participants(code: str) -> str:
    return f"room:{code}:participants"


def _tokens(code: str) -> str:
    return f"room:{code}:tokens"


def _ballots(code: str) -> str:
    return f"room:{code}:ballots"


def events_channel(code: str) -> str:
    return f"room:{code}:events"


# Each mutation is a Lua script so the checks (room open, room not full,
# everyone voted) and the write happen atomically across app instances.

_CREATE = """
if redis.call('EXISTS', KEYS[1]) == 1 then return 0 end
redis.call('HSET', KEYS[1], unpack(ARGV, 2))
redis.call('EXPIRE', KEYS[1], ARGV[1])
return 1
"""

_JOIN = """
local status = redis.call('HGET', KEYS[1], 'status')
if not status then return 'not_found' end
if status ~= 'voting' then return 'closed' end
if redis.call('HLEN', KEYS[2]) >= tonumber(ARGV[4]) then return 'full' end
redis.call('HSET', KEYS[2], ARGV[1], ARGV[2])
redis.call('HSET', KEYS[3], ARGV[3], ARGV[1])
local ttl = redis.call('PTTL', KEYS[1])
redis.call('PEXPIRE', KEYS[2], ttl)
redis.call('PEXPIRE', KEYS[3], ttl)
return 'ok'
"""

_SUBMIT = """
local status = redis.call('HGET', KEYS[1], 'status')
if not status then return 'not_found' end
if status ~= 'voting' then return 'closed' end
local pid = redis.call('HGET', KEYS[3], ARGV[1])
if not pid then return 'bad_token' end
redis.call('HSET', KEYS[4], pid, ARGV[2])
redis.call('PEXPIRE', KEYS[4], redis.call('PTTL', KEYS[1]))
local votes = redis.call('HLEN', KEYS[4])
if votes >= tonumber(ARGV[3]) and votes >= redis.call('HLEN', KEYS[2]) then
  redis.call('HSET', KEYS[1], 'status', 'closed')
end
return 'ok'
"""

_CLOSE = """
local meta = redis.call('HMGET', KEYS[1], 'status', 'host_token')
if not meta[1] then return 'not_found' end
if meta[2] ~= ARGV[1] then return 'forbidden' end
if meta[1] ~= 'voting' then return 'closed' end
if redis.call('HLEN', KEYS[2]) < tonumber(ARGV[2]) then return 'not_enough_votes' end
redis.call('HSET', KEYS[1], 'status', 'closed')
return 'ok'
"""


class RoomService:
    def __init__(self, redis: Redis, places: PlacesService, settings: Settings):
        self._redis = redis
        self._places = places
        self._settings = settings
        self._create = redis.register_script(_CREATE)
        self._join = redis.register_script(_JOIN)
        self._submit = redis.register_script(_SUBMIT)
        self._close = redis.register_script(_CLOSE)

    async def create_room(self, host_name: str, filters: SearchFilters) -> CreateRoomResponse:
        restaurants = await self._places.top_restaurants(filters)
        if len(restaurants) < MIN_RESTAURANTS:
            raise RoomError("no_restaurants")

        host_token = secrets.token_urlsafe(16)
        fields = [
            "status", "voting",
            "filters", filters.model_dump_json(),
            "restaurants", _restaurant_list.dump_json(restaurants).decode(),
            "host_token", host_token,
        ]
        for _ in range(5):
            code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
            if await self._create(keys=[_meta(code)], args=[self._settings.room_ttl_seconds, *fields]):
                break
        else:
            raise RuntimeError("could not allocate a room code")

        joined = await self.join(code, host_name)
        return CreateRoomResponse(**joined.model_dump(), host_token=host_token)

    async def join(self, code: str, name: str) -> JoinRoomResponse:
        pid = secrets.token_hex(4)
        token = secrets.token_urlsafe(16)
        record = json.dumps({"name": name, "joined_at": time.time()})
        outcome = await self._join(
            keys=[_meta(code), _participants(code), _tokens(code)],
            args=[pid, record, token, self._settings.max_room_size],
        )
        self._check(outcome)
        state = await self._publish(code)
        return JoinRoomResponse(participant_id=pid, token=token, room=state)

    async def submit_ballot(self, code: str, token: str, picks: list[str]) -> RoomState:
        state = await self.get_state(code)
        valid_ids = {r.id for r in state.restaurants}
        if not set(picks) <= valid_ids:
            raise RoomError("invalid_ballot")
        outcome = await self._submit(
            keys=[_meta(code), _participants(code), _tokens(code), _ballots(code)],
            args=[token, json.dumps(picks), self._settings.min_votes],
        )
        self._check(outcome)
        return await self._publish(code)

    async def close(self, code: str, host_token: str) -> RoomState:
        self._check(
            await self._close(keys=[_meta(code), _ballots(code)], args=[host_token, self._settings.min_votes])
        )
        return await self._publish(code)

    async def get_state(self, code: str) -> RoomState:
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.hmget(_meta(code), "status", "filters", "restaurants")
            pipe.hgetall(_participants(code))
            pipe.hgetall(_ballots(code))
            (status, filters, restaurants_json), participants, ballots = await pipe.execute()
        if status is None:
            raise RoomError("not_found")

        restaurants = _restaurant_list.validate_json(restaurants_json)
        people = sorted(
            ((pid, json.loads(raw)) for pid, raw in participants.items()),
            key=lambda p: p[1]["joined_at"],
        )
        results = None
        if status == "closed":
            results = tally([json.loads(b) for b in ballots.values()], restaurants)

        return RoomState(
            code=code,
            status=status,
            min_votes=self._settings.min_votes,
            filters=SearchFilters.model_validate_json(filters),
            restaurants=restaurants,
            participants=[
                Participant(id=pid, name=info["name"], has_voted=pid in ballots) for pid, info in people
            ],
            results=results,
        )

    async def _publish(self, code: str) -> RoomState:
        state = await self.get_state(code)
        await self._redis.publish(events_channel(code), state.model_dump_json())
        return state

    @staticmethod
    def _check(outcome: str) -> None:
        if outcome != "ok":
            raise RoomError(outcome)
