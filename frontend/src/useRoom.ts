import { useEffect, useState } from "react";
import { roomSocketUrl, type RoomState } from "./api";

/** Live room state over a WebSocket, reconnecting with backoff (phones drop
 * sockets when backgrounded). */
export function useRoom(code: string) {
  const [room, setRoom] = useState<RoomState | null>(null);
  const [notFound, setNotFound] = useState(false);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let stopped = false;
    let attempts = 0;

    const connect = () => {
      ws = new WebSocket(roomSocketUrl(code));
      ws.onmessage = (e) => {
        attempts = 0;
        const state: RoomState = JSON.parse(e.data);
        setRoom(state);
        if (state.status === "closed") {
          // Results are final; nothing more will change.
          stopped = true;
          ws?.close();
        }
      };
      ws.onclose = (e) => {
        if (e.code === 4404) {
          setNotFound(true);
          return;
        }
        if (!stopped) retry = setTimeout(connect, Math.min(1000 * 2 ** attempts++, 10000));
      };
    };

    connect();
    return () => {
      stopped = true;
      clearTimeout(retry);
      ws?.close();
    };
  }, [code]);

  return { room, setRoom, notFound };
}
