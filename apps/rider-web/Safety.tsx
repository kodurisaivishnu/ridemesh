import { useEffect, useState } from "react";
import { LiveMap, type Road } from "./LiveMap";

type Point = { lat: number; lon: number };
type Shared = {
  driver: Point | null;
  timestamp: number | null;
  pickup: Point;
  destination: Point;
  status: string;
  road: Road;
};

export function Safety({
  id,
  api,
}: {
  id: string;
  api: (path: string, body: object) => Promise<{ token: string } | null>;
}) {
  const [link, setLink] = useState("");
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState(false);
  async function update(action: string) {
    setPending(true);
    setMessage("");
    try {
      const data = await api("/trips/" + id + "/" + action, {});
      setLink(data ? window.location.origin + "/#follow=" + data.token : "");
      setMessage(
        data
          ? "New link ready. Any previous link has stopped working."
          : "Sharing stopped.",
      );
    } catch {
      setMessage("Could not confirm sharing status. Try again.");
    } finally {
      setPending(false);
    }
  }
  return (
    <div className="safety">
      <h3>Trip safety</h3>
      <a href="tel:112">Open dialer · 112 (India)</a>
      <p>
        Use only for real emergencies. RideMesh does not contact responders.
      </p>
      <details>
        <summary>Share this trip</summary>
        <p>
          Anyone with this link can view both stops and the driver’s location
          for up to 30 minutes. Local links work on this computer only.
        </p>
        <button
          disabled={pending}
          className="link"
          onClick={() => void update("share")}
        >
          Create private link
        </button>
        {link && (
          <>
            <input
              aria-label="Trip link"
              value={link}
              readOnly
              onFocus={(e) => e.target.select()}
            />
            <button
              className="link"
              onClick={() =>
                navigator.clipboard
                  .writeText(link)
                  .then(() => setMessage("Copied."))
                  .catch(() =>
                    setMessage("Select the link and copy it manually."),
                  )
              }
            >
              Copy link
            </button>
          </>
        )}
        <button
          disabled={pending}
          className="link cancel"
          onClick={() => void update("revoke")}
        >
          Stop sharing
        </button>
        <p role="status">{message}</p>
      </details>
    </div>
  );
}

export function Follow({ places }: { places: Record<string, Point> }) {
  const [trip, setTrip] = useState<Shared | null>(null);
  const [status, setStatus] = useState("Opening shared trip…");
  useEffect(() => {
    let stopped = false,
      timer = 0;
    async function tick() {
      try {
        const result = await fetch("/trips/shared", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ token: location.hash.slice(8) }),
          signal: AbortSignal.timeout(8000),
        });
        if (stopped) return;
        if (result.status === 404) {
          setTrip(null);
          setStatus("Sharing ended or the link expired.");
          return;
        }
        if (!result.ok) throw Error();
        const next = await result.json();
        if (!stopped) setTrip(next);
      } catch {
        if (!stopped) {
          setTrip(null);
          setStatus("Location unavailable. Retrying…");
        }
      }
      if (!stopped) timer = window.setTimeout(tick, 4000);
    }
    void tick();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, []);
  return (
    <article className="follow">
      <small>RideMesh · Shared trip</small>
      {trip ? (
        <>
          <h2>{trip.status.replaceAll("_", " ")}</h2>
          <LiveMap
            pickup={trip.pickup}
            destination={trip.destination}
            driver={trip.driver ?? undefined}
            road={trip.road}
            places={places}
          />
          <p>
            {trip.timestamp
              ? "Last driver update · " +
                new Date(trip.timestamp).toLocaleTimeString()
              : "Waiting for driver position"}
          </p>
        </>
      ) : (
        <p role="status">{status}</p>
      )}
      <a href="/">Back to RideMesh</a>
    </article>
  );
}
