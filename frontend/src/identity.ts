// Who "you" are in each room, kept in localStorage so a refresh doesn't make
// you a new participant. Falls back to memory if storage is unavailable.

export type Identity = {
  participant_id: string;
  token: string;
  host_token?: string;
  picks?: string[];
};

const memory = new Map<string, Identity>();
const key = (code: string) => `nomsensus:${code}`;

export function loadIdentity(code: string): Identity | null {
  try {
    const raw = localStorage.getItem(key(code));
    if (raw) return JSON.parse(raw);
  } catch {
    // ignore
  }
  return memory.get(code) ?? null;
}

export function saveIdentity(code: string, identity: Identity): void {
  memory.set(code, identity);
  try {
    localStorage.setItem(key(code), JSON.stringify(identity));
  } catch {
    // ignore
  }
}
