import { useEffect, useState, type FormEvent } from "react";
import { api, ApiError, type CuisineList, type Location } from "./api";
import { saveIdentity } from "./identity";

type Geo =
  | { state: "idle" }
  | { state: "locating" }
  | { state: "ready"; lat: number; lng: number }
  | { state: "error"; message: string };

export function Home({ navigate }: { navigate: (to: string) => void }) {
  return (
    <>
      <section className="hero">
        <h1>Where should we eat?</h1>
        <p>Start a room, share the link, everyone picks their top 5. Done in two minutes.</p>
      </section>
      <CreateRoom navigate={navigate} />
      <JoinByCode navigate={navigate} />
    </>
  );
}

function CreateRoom({ navigate }: { navigate: (to: string) => void }) {
  const [options, setOptions] = useState<CuisineList | null>(null);
  const [name, setName] = useState("");
  const [cuisines, setCuisines] = useState<string[]>([]);
  const [prices, setPrices] = useState<number[]>([]);
  const [mode, setMode] = useState<"city" | "near">("city");
  const [city, setCity] = useState("");
  const [geo, setGeo] = useState<Geo>({ state: "idle" });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.cuisines().then(setOptions, () => setError("Couldn't reach the server."));
  }, []);

  const max = options?.max_selected ?? 3;

  const toggleCuisine = (key: string) =>
    setCuisines((cur) =>
      cur.includes(key) ? cur.filter((c) => c !== key) : cur.length < max ? [...cur, key] : cur,
    );

  const togglePrice = (p: number) =>
    setPrices((cur) => (cur.includes(p) ? cur.filter((x) => x !== p) : [...cur, p]));

  const useNearMe = () => {
    setMode("near");
    if (geo.state === "ready" || geo.state === "locating") return;
    if (!navigator.geolocation) {
      setGeo({ state: "error", message: "Your browser can't share location. Type a city instead." });
      return;
    }
    setGeo({ state: "locating" });
    navigator.geolocation.getCurrentPosition(
      (pos) => setGeo({ state: "ready", lat: pos.coords.latitude, lng: pos.coords.longitude }),
      () => setGeo({ state: "error", message: "Location permission was denied. Type a city instead." }),
      { timeout: 10000, maximumAge: 5 * 60 * 1000 },
    );
  };

  let location: Location | null = null;
  if (mode === "city" && city.trim()) location = { kind: "city", city: city.trim() };
  if (mode === "near" && geo.state === "ready") location = { kind: "point", lat: geo.lat, lng: geo.lng };

  const canSubmit = name.trim() && cuisines.length > 0 && location && !submitting;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!canSubmit || !location) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await api.createRoom(name.trim(), { cuisines, price_levels: prices, location });
      saveIdentity(res.room.code, {
        participant_id: res.participant_id,
        token: res.token,
        host_token: res.host_token,
      });
      navigate(`/r/${res.room.code}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't create the room. Try again.");
      setSubmitting(false);
    }
  };

  return (
    <form className="card" onSubmit={submit}>
      <h2>Start a room</h2>

      <label className="field">
        <span>Your name</span>
        <input value={name} onChange={(e) => setName(e.target.value)} maxLength={30} placeholder="Alex" />
      </label>

      <fieldset className="field">
        <legend>
          Cuisines <span className="hint">pick up to {max}</span>
        </legend>
        <div className="chips">
          {options?.cuisines.map((c) => {
            const on = cuisines.includes(c.key);
            return (
              <button
                type="button"
                key={c.key}
                className={`chip ${on ? "on" : ""}`}
                aria-pressed={on}
                disabled={!on && cuisines.length >= max}
                onClick={() => toggleCuisine(c.key)}
              >
                {c.label}
              </button>
            );
          }) ?? <span className="hint">Loading…</span>}
        </div>
      </fieldset>

      <fieldset className="field">
        <legend>Where</legend>
        <div className="segmented">
          <button type="button" className={mode === "city" ? "on" : ""} onClick={() => setMode("city")}>
            City
          </button>
          <button type="button" className={mode === "near" ? "on" : ""} onClick={useNearMe}>
            📍 Near me
          </button>
        </div>
        {mode === "city" ? (
          <input
            value={city}
            onChange={(e) => setCity(e.target.value)}
            maxLength={100}
            placeholder="Toronto"
            aria-label="City"
          />
        ) : (
          <p className={`geo ${geo.state === "error" ? "error" : ""}`}>
            {geo.state === "locating" && "Finding you…"}
            {geo.state === "ready" && "✓ Using your location (within ~3 km)"}
            {geo.state === "error" && geo.message}
          </p>
        )}
      </fieldset>

      <fieldset className="field">
        <legend>
          Price <span className="hint">leave blank for any</span>
        </legend>
        <div className="chips">
          {[1, 2, 3, 4].map((p) => (
            <button
              type="button"
              key={p}
              className={`chip ${prices.includes(p) ? "on" : ""}`}
              aria-pressed={prices.includes(p)}
              onClick={() => togglePrice(p)}
            >
              {"$".repeat(p)}
            </button>
          ))}
        </div>
      </fieldset>

      {error && <p className="error">{error}</p>}
      <button className="primary" disabled={!canSubmit}>
        {submitting ? "Finding restaurants…" : "Create room"}
      </button>
    </form>
  );
}

function JoinByCode({ navigate }: { navigate: (to: string) => void }) {
  const [code, setCode] = useState("");
  const clean = code.replace(/[^a-z0-9]/gi, "").toUpperCase();
  return (
    <form
      className="card join-code"
      onSubmit={(e) => {
        e.preventDefault();
        if (clean.length === 6) navigate(`/r/${clean}`);
      }}
    >
      <h2>Have a code?</h2>
      <div className="row">
        <input
          value={code}
          onChange={(e) => setCode(e.target.value)}
          placeholder="ABC123"
          maxLength={8}
          aria-label="Room code"
          className="code-input"
          autoCapitalize="characters"
        />
        <button className="secondary" disabled={clean.length !== 6}>
          Join
        </button>
      </div>
    </form>
  );
}
