import { useState, type FormEvent } from "react";
import { api, ApiError, type Restaurant, type RoomState } from "./api";
import { cuisineLabel, count, price } from "./format";
import { loadIdentity, saveIdentity, type Identity } from "./identity";
import { useRoom } from "./useRoom";

const MAX_PICKS = 5;

export function RoomPage({ code, navigate }: { code: string; navigate: (to: string) => void }) {
  const [identity, setIdentity] = useState<Identity | null>(() => loadIdentity(code));
  const { room, setRoom, notFound } = useRoom(code);

  const updateIdentity = (next: Identity) => {
    saveIdentity(code, next);
    setIdentity(next);
  };

  if (notFound) {
    return (
      <div className="card center">
        <h2>Room not found</h2>
        <p className="muted">Room {code} doesn't exist or has expired (rooms last 24 hours).</p>
        <button className="primary" onClick={() => navigate("/")}>
          Start a new room
        </button>
      </div>
    );
  }
  if (!room) return <p className="muted center">Loading room…</p>;
  if (room.status === "closed") return <Results room={room} navigate={navigate} />;

  const me = identity && room.participants.find((p) => p.id === identity.participant_id);
  if (!identity || !me) {
    return (
      <JoinRoom
        room={room}
        onJoined={(id, state) => {
          updateIdentity(id);
          setRoom(state);
        }}
      />
    );
  }

  return (
    <Voting
      room={room}
      identity={identity}
      hasVoted={me.has_voted}
      onRoom={setRoom}
      onIdentity={updateIdentity}
    />
  );
}

function JoinRoom({ room, onJoined }: { room: RoomState; onJoined: (id: Identity, state: RoomState) => void }) {
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const host = room.participants[0]?.name;
  const full = room.participants.length >= 10;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.join(room.code, name.trim());
      onJoined({ participant_id: res.participant_id, token: res.token }, res.room);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't join. Try again.");
      setBusy(false);
    }
  };

  return (
    <form className="card" onSubmit={submit}>
      <h2>{host ? `Join ${host}'s room` : "Join room"}</h2>
      <p className="muted">
        {room.filters.cuisines.map(cuisineLabel).join(", ")} · {room.participants.length} joined
      </p>
      <label className="field">
        <span>Your name</span>
        <input value={name} onChange={(e) => setName(e.target.value)} maxLength={30} autoFocus />
      </label>
      {error && <p className="error">{error}</p>}
      <button className="primary" disabled={!name.trim() || busy || full}>
        {full ? "Room is full" : busy ? "Joining…" : "Join"}
      </button>
    </form>
  );
}

function Voting({
  room,
  identity,
  hasVoted,
  onRoom,
  onIdentity,
}: {
  room: RoomState;
  identity: Identity;
  hasVoted: boolean;
  onRoom: (r: RoomState) => void;
  onIdentity: (i: Identity) => void;
}) {
  const [picks, setPicks] = useState<string[]>(identity.picks ?? []);
  const [editing, setEditing] = useState(!hasVoted);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const votes = room.participants.filter((p) => p.has_voted).length;
  const isHost = Boolean(identity.host_token);

  const toggle = (id: string) =>
    setPicks((cur) =>
      cur.includes(id) ? cur.filter((x) => x !== id) : cur.length < MAX_PICKS ? [...cur, id] : cur,
    );

  const run = async (action: () => Promise<RoomState>, after?: () => void) => {
    setBusy(true);
    setError(null);
    try {
      onRoom(await action());
      after?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  };

  const submit = () =>
    run(
      () => api.ballot(room.code, identity.token, picks),
      () => {
        onIdentity({ ...identity, picks });
        setEditing(false);
      },
    );

  return (
    <>
      <ShareBar code={room.code} />

      <section className="card">
        <div className="status-line">
          <strong>
            {votes} of {room.participants.length} voted
          </strong>
          {votes < room.min_votes && <span className="muted"> · need at least {room.min_votes}</span>}
        </div>
        <ul className="people">
          {room.participants.map((p) => (
            <li key={p.id} className={p.has_voted ? "voted" : ""}>
              {p.has_voted ? "✓ " : ""}
              {p.name}
              {p.id === identity.participant_id && " (you)"}
            </li>
          ))}
        </ul>
        {isHost && (
          <button
            className="secondary full"
            disabled={busy || votes < room.min_votes}
            onClick={() => run(() => api.close(room.code, identity.host_token!))}
          >
            End voting &amp; show results
          </button>
        )}
      </section>

      {editing ? (
        <section>
          <h2 className="section-title">
            Tap your top {MAX_PICKS}, favourite first <span className="hint">{picks.length}/{MAX_PICKS}</span>
          </h2>
          <ol className="restaurants">
            {room.restaurants.map((r) => {
              const rank = picks.indexOf(r.id);
              return (
                <li key={r.id}>
                  <button
                    type="button"
                    className={`restaurant ${rank >= 0 ? "picked" : ""}`}
                    aria-pressed={rank >= 0}
                    disabled={rank < 0 && picks.length >= MAX_PICKS}
                    onClick={() => toggle(r.id)}
                  >
                    <span className="rank">{rank >= 0 ? rank + 1 : ""}</span>
                    <RestaurantInfo r={r} />
                  </button>
                </li>
              );
            })}
          </ol>
          <div className="sticky-actions">
            {error && <p className="error">{error}</p>}
            <button className="primary full" disabled={busy || picks.length === 0} onClick={submit}>
              {busy ? "Submitting…" : hasVoted ? "Update my vote" : "Submit my vote"}
            </button>
          </div>
        </section>
      ) : (
        <section className="card">
          <h2>Your picks</h2>
          <ol className="my-picks">
            {picks.map((id) => {
              const r = room.restaurants.find((x) => x.id === id);
              return r ? <li key={id}>{r.name}</li> : null;
            })}
          </ol>
          <p className="muted">
            {votes >= room.participants.length && votes < room.min_votes
              ? "Waiting for someone else to join and vote. Share the link!"
              : "Waiting for everyone else. Results appear here automatically."}
          </p>
          {error && <p className="error">{error}</p>}
          <button className="secondary" onClick={() => setEditing(true)}>
            Change my vote
          </button>
        </section>
      )}
    </>
  );
}

function ShareBar({ code }: { code: string }) {
  const [copied, setCopied] = useState(false);
  const url = `${window.location.origin}/r/${code}`;

  const share = async () => {
    if (navigator.share) {
      try {
        await navigator.share({ title: "Nomsensus", text: "Help pick where we eat:", url });
        return;
      } catch {
        // cancelled or unsupported; fall through to copy
      }
    }
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      window.prompt("Copy this link:", url);
    }
  };

  return (
    <section className="card share">
      <div>
        <span className="muted">Room code</span>
        <div className="code">{code}</div>
      </div>
      <button className="primary" onClick={share}>
        {copied ? "Link copied!" : "Share link"}
      </button>
    </section>
  );
}

function RestaurantInfo({ r }: { r: Restaurant }) {
  return (
    <span className="info">
      <span className="name">{r.name}</span>
      <span className="meta">
        ★ {r.rating.toFixed(1)} <span className="muted">({count(r.rating_count)})</span>
        {r.price_level ? ` · ${price(r.price_level)}` : ""} · {cuisineLabel(r.cuisine)}
      </span>
      {r.address && <span className="address">{r.address}</span>}
    </span>
  );
}

function Results({ room, navigate }: { room: RoomState; navigate: (to: string) => void }) {
  const medals = ["🥇", "🥈", "🥉"];
  const results = room.results ?? [];
  return (
    <>
      <section className="hero">
        <h1>{results[0] ? `You're going to ${results[0].restaurant.name}` : "Voting ended"}</h1>
        <p>{room.participants.filter((p) => p.has_voted).length} people voted.</p>
      </section>
      <ol className="results">
        {results.map((res, i) => (
          <li key={res.restaurant.id} className={`card result ${i === 0 ? "winner" : ""}`}>
            <span className="medal">{medals[i]}</span>
            <RestaurantInfo r={res.restaurant} />
            <span className="points">
              {res.points} pts
              {res.first_place_votes > 0 && (
                <span className="muted">
                  {res.first_place_votes} first-place vote{res.first_place_votes === 1 ? "" : "s"}
                </span>
              )}
            </span>
            {res.restaurant.maps_url && (
              <a className="maps" href={res.restaurant.maps_url} target="_blank" rel="noreferrer">
                Open in Maps →
              </a>
            )}
          </li>
        ))}
      </ol>
      <button className="secondary full" onClick={() => navigate("/")}>
        Start another room
      </button>
    </>
  );
}
