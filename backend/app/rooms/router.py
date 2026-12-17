import httpx
from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect

from app.places.models import CUISINES, MAX_CUISINES
from app.ratelimit import allow_room_creation
from app.rooms.models import (
    BallotRequest,
    CloseRoomRequest,
    CreateRoomRequest,
    CreateRoomResponse,
    JoinRoomRequest,
    JoinRoomResponse,
    RoomState,
)
from app.rooms.service import RoomError, RoomService

router = APIRouter(prefix="/api")

_ERRORS = {
    "not_found": (404, "Room not found or expired."),
    "closed": (409, "Voting in this room has ended."),
    "full": (409, "This room is full."),
    "bad_token": (403, "You are not a participant in this room."),
    "forbidden": (403, "Only the host can do that."),
    "not_enough_votes": (409, "At least 2 people need to vote before results can be shown."),
    "invalid_ballot": (422, "Ballot contains restaurants that aren't in this room."),
    "no_restaurants": (422, "Not enough restaurants match those filters. Try widening them."),
}


def _rooms(request: Request) -> RoomService:
    return request.app.state.rooms


def _http_error(err: RoomError) -> HTTPException:
    status, detail = _ERRORS.get(err.code, (400, err.code))
    return HTTPException(status_code=status, detail={"code": err.code, "message": detail})


@router.get("/cuisines")
async def list_cuisines() -> dict:
    return {
        "max_selected": MAX_CUISINES,
        "cuisines": [{"key": c.key, "label": c.label} for c in CUISINES.values()],
    }


@router.post("/rooms", status_code=201)
async def create_room(body: CreateRoomRequest, request: Request) -> CreateRoomResponse:
    settings = request.app.state.settings
    if not await allow_room_creation(request.app.state.redis, settings.room_create_limit_per_day):
        raise HTTPException(
            status_code=429,
            detail={"code": "rate_limited", "message": "We've hit today's room limit. Try again tomorrow."},
        )
    try:
        return await _rooms(request).create_room(body.host_name, body.filters)
    except RoomError as err:
        raise _http_error(err)
    except httpx.HTTPError:
        raise HTTPException(
            status_code=502,
            detail={"code": "places_unavailable", "message": "Couldn't load restaurants. Try again."},
        )


@router.get("/rooms/{code}")
async def get_room(code: str, request: Request) -> RoomState:
    try:
        return await _rooms(request).get_state(code.upper())
    except RoomError as err:
        raise _http_error(err)


@router.post("/rooms/{code}/join")
async def join_room(code: str, body: JoinRoomRequest, request: Request) -> JoinRoomResponse:
    try:
        return await _rooms(request).join(code.upper(), body.name)
    except RoomError as err:
        raise _http_error(err)


@router.post("/rooms/{code}/ballot")
async def submit_ballot(code: str, body: BallotRequest, request: Request) -> RoomState:
    try:
        return await _rooms(request).submit_ballot(code.upper(), body.token, body.picks)
    except RoomError as err:
        raise _http_error(err)


@router.post("/rooms/{code}/close")
async def close_room(code: str, body: CloseRoomRequest, request: Request) -> RoomState:
    try:
        return await _rooms(request).close(code.upper(), body.host_token)
    except RoomError as err:
        raise _http_error(err)


@router.websocket("/rooms/{code}/ws")
async def room_updates(ws: WebSocket, code: str):
    """Sends the full room state on connect and after every change."""
    code = code.upper()
    hub = ws.app.state.hub
    await ws.accept()
    # Register before reading state so no update slips between the two.
    hub.add(code, ws)
    try:
        try:
            state = await ws.app.state.rooms.get_state(code)
        except RoomError:
            await ws.close(code=4404, reason="room not found")
            return
        await ws.send_text(state.model_dump_json())
        while True:
            await ws.receive_text()  # clients don't send anything; this detects disconnects
    except WebSocketDisconnect:
        pass
    finally:
        hub.remove(code, ws)
