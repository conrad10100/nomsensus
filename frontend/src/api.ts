export type Restaurant = {
  id: string;
  name: string;
  cuisine: string;
  rating: number;
  rating_count: number;
  price_level: number | null;
  address: string | null;
  maps_url: string | null;
  score: number;
};

export type Location =
  | { kind: "city"; city: string }
  | { kind: "point"; lat: number; lng: number };

export type Filters = {
  cuisines: string[];
  price_levels: number[];
  location: Location;
};

export type Participant = { id: string; name: string; has_voted: boolean };

export type Result = { restaurant: Restaurant; points: number; first_place_votes: number };

export type RoomState = {
  code: string;
  status: "voting" | "closed";
  min_votes: number;
  filters: Filters;
  restaurants: Restaurant[];
  participants: Participant[];
  results: Result[] | null;
};

export type JoinResponse = { participant_id: string; token: string; room: RoomState };
export type CreateResponse = JoinResponse & { host_token: string };
export type CuisineList = { max_selected: number; cuisines: { key: string; label: string }[] };

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const resp = await fetch(`/api${path}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await resp.json().catch(() => null);
  if (!resp.ok) {
    const detail = data?.detail;
    if (detail && typeof detail === "object" && "message" in detail) {
      throw new ApiError(resp.status, detail.code, detail.message);
    }
    throw new ApiError(resp.status, "error", "Something went wrong. Please try again.");
  }
  return data as T;
}

export const api = {
  cuisines: () => request<CuisineList>("GET", "/cuisines"),
  createRoom: (host_name: string, filters: Filters) =>
    request<CreateResponse>("POST", "/rooms", { host_name, filters }),
  join: (code: string, name: string) => request<JoinResponse>("POST", `/rooms/${code}/join`, { name }),
  ballot: (code: string, token: string, picks: string[]) =>
    request<RoomState>("POST", `/rooms/${code}/ballot`, { token, picks }),
  close: (code: string, host_token: string) =>
    request<RoomState>("POST", `/rooms/${code}/close`, { host_token }),
};

export function roomSocketUrl(code: string): string {
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  return `${proto}://${window.location.host}/api/rooms/${code}/ws`;
}
