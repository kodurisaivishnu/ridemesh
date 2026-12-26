import { useEffect, useState } from "react";

// The socket only signals changes. Fetch the latest authorized state on every reconnect.
export function useLive(access: string) {
  const [connected, setConnected] = useState(false);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    setConnected(false);
    if (!access) return;
    let stopped = false;
    let socket: WebSocket;
    let retry = 0;
    let delay = 1000;
    function connect() {
      const scheme = location.protocol === "https:" ? "wss" : "ws";
      socket = new WebSocket(scheme + "://" + location.host + "/live");
      socket.onopen = () => {
        if (!stopped) socket.send(access);
      };
      socket.onmessage = (event) => {
        if (stopped) return;
        if (event.data === "ready") {
          setConnected(true);
          delay = 1000;
        }
        setRevision((v) => v + 1);
      };
      socket.onclose = () => {
        if (stopped) return;
        setConnected(false);
        retry = window.setTimeout(connect, delay);
        delay = Math.min(delay * 2, 15000);
      };
    }
    connect();
    return () => {
      stopped = true;
      clearTimeout(retry);
      socket.close();
    };
  }, [access]);
  return { connected, revision };
}
