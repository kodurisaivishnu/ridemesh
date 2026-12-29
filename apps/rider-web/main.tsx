import { Demand } from "./Demand";
import { TripChat } from "./TripChat";
import { Safety, Follow } from "./Safety";
import type { Road } from "./LiveMap";
import { Care, type Feedback } from "./Care";
import { Wallet, Earnings, PaymentCard, type Summary } from "./Payments";
import { useLive } from "./useLive";
import { LiveMap } from "./LiveMap";
import { useState, useRef, useEffect } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

type Point = { lat: number; lon: number };
type Performance = {
  completed: number;
  gross_minor: number;
  average_minor: number | null;
  refunded: number;
  scheduled: number;
};
type Quote = Road & {
  discount_minor: number;
  quote: string;
  fare_minor: number;
  meters: number;
  multiplier: number;
  route: string;
};
function rupees(paise: number) {
  return "₹" + (paise / 100).toFixed(2);
}
function OfferTimer({ until }: { until: string }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(timer);
  }, []);
  const left = Math.max(0, Math.ceil((Date.parse(until) - now) / 1000));
  return (
    <strong className="countdown">
      {left ? left + "s to respond" : "Offer expired"}
    </strong>
  );
}
type Trip = Feedback & {
  pool: boolean;
  paired: boolean;
  chat_match: string | null;
  stops: Point[];
  reached: number;
  category: string;
  road: Road | null;
  series_id: string | null;
  series_index: number;
  repeat_count: number;
  scheduled_at: string | null;
  promo: string;
  offer_until: string | null;
  search_until: string | null;
  trip_id: string;
  pickup: Point;
  destination: Point;
  created_at: string;
  fare_minor: number;
  status: string;
  currency: string;
  tracking: { position: Point; timestamp: number } | null;
};
const places: Record<string, Point> = {
  Charminar: { lat: 17.3616, lon: 78.4747 },
  "Hussain Sagar": { lat: 17.4239, lon: 78.4738 },
  "HITEC City": { lat: 17.4435, lon: 78.3772 },
  Gachibowli: { lat: 17.4401, lon: 78.3489 },
  "Secunderabad Station": { lat: 17.4345, lon: 78.5011 },
};
function place(p: Point) {
  return (
    Object.keys(places).find(
      (k) => places[k].lat === p.lat && places[k].lon === p.lon,
    ) ?? [p.lat, p.lon].join(", ")
  );
}
const titles: Record<string, string> = {
  SCHEDULED: "Ride scheduled",
  REQUESTED: "Ride requested",
  OFFERED: "Waiting for driver",
  MATCHED: "Driver matched",
  DRIVER_ARRIVING: "Driver on the way",
  IN_PROGRESS: "Ride in progress",
  COMPLETED: "Ride completed",
  CANCELLED: "Ride cancelled",
};
function App() {
  const [register, setRegister] = useState(true);
  const [token, session] = useState("");
  const refresh = useRef("");
  const [driver, setDriver] = useState("NOT_APPLIED");
  const [busy, wait] = useState(false);
  const [error, warn] = useState("");
  const [trips, history] = useState<Trip[]>([]);
  const [from, start] = useState("Charminar"),
    [to, end] = useState("HITEC City");
  const [sent, confirm] = useState(false);
  const [online, goOnline] = useState(false);
  const [source, setSource] = useState("Charminar");
  const [assignment, assign] = useState<Trip | null>(null);
  const [near, setNear] = useState<number | null>(null);
  const [location, setLocation] = useState<Point>();
  const [syncError, syncWarn] = useState("");
  const renewing = useRef<Promise<string> | null>(null);
  const generation = useRef(0);
  const { connected, revision } = useLive(token);
  const [payments, setPayments] = useState<Summary | null>(null);
  const [paymentError, setPaymentError] = useState(false);
  const [estimate, setEstimate] = useState<Quote | null>(null);
  const [quoteError, setQuoteError] = useState(false);
  const [quoteVersion, requote] = useState(0);
  const [repeat, setRepeat] = useState(1);
  const [picking, pick] = useState("");
  const [reservations, setReservations] = useState<Trip[] | null>(null);
  const [when, schedule] = useState("");
  const [promo, setPromo] = useState("");
  const [shortcuts, setShortcuts] = useState<Record<string, string>>({});
  const [stats, setStats] = useState<Performance | null>(null);
  const [category, chooseCategory] = useState("STANDARD");
  const [stops, setStops] = useState<string[]>([]);
  const topUpKey = useRef("");
  const invalidRoute = new Set([from, ...stops, to]).size !== stops.length + 2;
  const [pool, setPool] = useState(false);
  const canPool = category === "STANDARD" && !stops.length && !when && !promo;
  const pooled = pool && canPool;
  const route = {
    ...(pooled ? { pool: true } : {}),
    ...(stops.length ? { stops: stops.map((name) => places[name]) } : {}),
    category,
    pickup: places[from],
    destination: places[to],
    ...(when
      ? { repeat_count: repeat, scheduled_at: new Date(when).toISOString() }
      : {}),
    ...(promo ? { promo } : {}),
  };
  useEffect(() => {
    if (!canPool) setPool(false);
  }, [canPool]);
  const routeKey = JSON.stringify(route);
  const price = estimate?.route === routeKey ? estimate : null;
  useEffect(() => {
    setEstimate(null);
    setQuoteError(false);
    if (!token || invalidRoute || (promo && promo !== "RIDE20")) return;
    let stop = false,
      timer = 0;
    async function fetchQuote() {
      try {
        const data = await api("/trips/quote", route);
        if (!stop) {
          setEstimate({ ...data, route: routeKey });
          setQuoteError(false);
        }
      } catch {
        if (!stop) {
          setEstimate(null);
          setQuoteError(true);
        }
      }
      if (!stop) timer = window.setTimeout(fetchQuote, 45000);
    }
    void fetchQuote();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [routeKey, token, quoteVersion]);
  const pending = useRef(new Map<string, string>());
  async function api(
    path: string,
    body?: object,
    access = token,
    key?: string,
    retry = true,
    match?: string,
  ): Promise<any> {
    const response = await fetch(path, {
      method: body ? "POST" : "GET",
      headers: {
        "Content-Type": "application/json",
        ...(access ? { Authorization: "Bearer " + access } : {}),
        ...(match ? { "Trip-Match": match } : {}),
        ...(key ? { "Idempotency-Key": key } : {}),
      },
      body: JSON.stringify(body),
    });
    if (response.status === 401 && access) {
      if (retry && refresh.current) {
        const version = generation.current;
        renewing.current ??= api(
          "/identity/refresh",
          { refresh: refresh.current },
          "",
        )
          .then((next) => {
            if (version !== generation.current) throw Error("Session ended");
            refresh.current = next.refresh;
            session(next.access);
            return next.access as string;
          })
          .catch((e) => {
            if (version === generation.current) logout();
            throw e;
          })
          .finally(() => {
            renewing.current = null;
          });
        return api(path, body, await renewing.current, key, false, match);
      }
      logout();
    }
    if (response.ok && path === "/trips/export") return response.blob();
    if (response.status === 204) return null;
    const data = await response.json().catch(() => {
      throw Error("Service unavailable. Please retry.");
    });
    if (!response.ok)
      throw Error(data.detail ?? Object.values(data).flat().join(" "));
    return data;
  }
  function logout() {
    generation.current++;
    setPool(false);
    setStops([]);
    topUpKey.current = "";
    chooseCategory("STANDARD");
    setStats(null);
    setShortcuts({});
    schedule("");
    setPromo("");
    start("Charminar");
    end("HITEC City");
    setPayments(null);
    setPaymentError(false);
    goOnline(false);
    assign(null);
    setLocation(undefined);
    lastFix.current = 0;
    setSource("Charminar");
    setNear(null);
    syncWarn("");
    refresh.current = "";
    setDriver("NOT_APPLIED");
    session("");
    history([]);
    setRepeat(1);
    pick("");
    setReservations(null);
    confirm(false);
    warn("");
    pending.current.clear();
  }
  async function run(action: () => Promise<void>) {
    if (busy) return;
    wait(true);
    warn("");
    try {
      await action();
    } catch (e) {
      warn(e instanceof Error ? e.message : "Please retry.");
    } finally {
      wait(false);
    }
  }
  async function signIn(form: HTMLFormElement) {
    const body = Object.fromEntries(new FormData(form));
    if (register) {
      await api("/identity/register", body);
      setRegister(false);
    }
    const auth = await api("/identity/login", body);
    const access = auth.access;
    refresh.current = auth.refresh;
    setDriver((await api("/identity/driver", undefined, access)).status);
    history(await api("/trips", undefined, access));
    setShortcuts(await api("/trips/places", undefined, access));
    session(access);
  }
  async function book() {
    const body = route;
    const key = pending.current.get(routeKey) ?? crypto.randomUUID();
    pending.current.set(routeKey, key);
    if (!price) throw Error("Review the current fare first.");
    const trip: Trip = await api(
      "/trips",
      { ...body, quote: price.quote },
      token,
      key,
    ).catch((e) => {
      requote((v) => v + 1);
      throw e;
    });
    pending.current.delete(routeKey);
    setRepeat(1);
    pick("");
    setPool(false);
    setStops([]);
    schedule("");
    setPromo("");
    history(
      [trip, ...trips.filter((t) => t.trip_id !== trip.trip_id)].slice(0, 50),
    );
    confirm(true);
    if (trip.series_id) setReservations(await api("/trips/reservations"));
  }
  async function offline() {
    goOnline(false);
    setLocation(undefined);
    await api("/trips/availability", { online: false, timestamp: Date.now() });
  }
  useEffect(() => {
    if (!token || busy) return;
    let stop = false,
      timer = 0;
    async function loadPayments() {
      try {
        const data = await api("/payments");
        if (!stop) {
          setPayments(data);
          setPaymentError(false);
        }
      } catch {
        if (!stop) setPaymentError(true);
      } finally {
        if (!stop) timer = window.setTimeout(loadPayments, 8000);
      }
    }
    void loadPayments();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [token, revision, busy]);
  const lastFix = useRef(0);
  const approved = driver === "APPROVED";
  useEffect(() => {
    if (!approved || !token) return;
    let stop = false;
    const fetchStats = () =>
      api("/trips/performance")
        .then((data) => {
          if (!stop) setStats(data);
        })
        .catch(() => {
          if (!stop) setStats(null);
        });
    void fetchStats();
    const timer = window.setInterval(fetchStats, 20000);
    return () => {
      stop = true;
      clearInterval(timer);
    };
  }, [approved, token, revision]);
  const watched = trips.length > 0;
  const showReservations = reservations !== null;
  const previous = useRef<Trip[]>([]);
  const [notice, setNotice] = useState("");
  useEffect(() => {
    const before = previous.current;
    previous.current = trips;
    if (!trips.length) {
      setNotice("");
      return;
    }
    const updates: string[] = [];
    for (const trip of trips) {
      const old = before.find((row) => row.trip_id === trip.trip_id);
      if (!old) continue;
      const route = place(trip.pickup) + " → " + place(trip.destination);
      if (old.status !== trip.status)
        updates.push(route + " · " + (titles[trip.status] ?? trip.status));
      if (!old.support?.resolved_at && trip.support?.resolved_at)
        updates.push(route + " · Support replied. See Recent rides.");
    }
    if (updates.length) setNotice(updates.join(" • "));
  }, [trips]);
  const riderTrip =
    trips.find((t) =>
      ["OFFERED", "MATCHED", "DRIVER_ARRIVING", "IN_PROGRESS"].includes(
        t.status,
      ),
    ) ??
    trips.find(
      (t) =>
        t.status === "REQUESTED" &&
        Date.now() <
          (t.search_until
            ? Date.parse(t.search_until)
            : Date.parse(t.created_at) + 300000),
    );
  const shown = assignment ?? riderTrip;
  function chat(trip: Trip, peer: "driver" | "rider") {
    const match = trip.chat_match;
    if (!match) return null;
    const url = "/trips/" + trip.trip_id + "/messages";
    return (
      <TripChat
        key={trip.trip_id + match}
        peer={peer}
        revision={revision}
        load={() => api(url, undefined, token, undefined, true, match)}
        send={(text, key) => api(url, { text }, token, key, true, match)}
      />
    );
  }
  const nextStop =
    assignment?.status === "IN_PROGRESS"
      ? assignment.stops[assignment.reached]
      : null;
  const next: Record<string, [string, string]> = {
    MATCHED: ["arrive", "Head to pickup"],
    DRIVER_ARRIVING: ["start", "Start trip"],
    IN_PROGRESS: ["complete", "Complete trip"],
  };
  useEffect(() => {
    if (!token || busy) return;
    let stop = false,
      timer = 0;
    async function tick() {
      try {
        if (watched) {
          const result = await api("/trips");
          if (stop) return;
          history(result);
          if (showReservations) {
            const upcoming = await api("/trips/reservations");
            if (stop) return;
            setReservations(upcoming);
          }
        }
        if (approved) {
          let body;
          if (online) {
            let position = places[source];
            let timestamp = Date.now();
            if (source === "GPS") {
              const sample = await new Promise<GeolocationPosition>(
                (resolve, reject) =>
                  navigator.geolocation.getCurrentPosition(resolve, reject, {
                    enableHighAccuracy: true,
                    timeout: 6000,
                    maximumAge: 0,
                  }),
              );
              if (stop) return;
              position = {
                lat: sample.coords.latitude,
                lon: sample.coords.longitude,
              };
              timestamp = Math.round(sample.timestamp);
            }
            if (source !== "GPS" || timestamp > lastFix.current) {
              body = { online: true, position, timestamp };
            }
          }
          const info = await api("/trips/availability", body);
          if (stop) return;
          if (body && source === "GPS") lastFix.current = body.timestamp;
          if (online && !info.location)
            throw Error(
              "GPS signal expired. Go online again when a new position is available.",
            );
          assign(info.assignment);
          setLocation(info.location?.position);
        }
        if (!stop) {
          const result = await api("/trips/nearby", {
            ...places[from],
            category,
          });
          if (!stop) {
            setNear(result.count);
            syncWarn("");
          }
        }
      } catch (e) {
        if (stop) return;
        setNear(null);
        syncWarn(
          e instanceof Error
            ? e.message
            : "Position unavailable. Check location permission.",
        );
        if (online) {
          warn(
            "Sharing stopped. Check location permission and go online again.",
          );
          goOnline(false);
          setLocation(undefined);
          void offline().catch(() => {});
        }
      } finally {
        if (!stop)
          timer = window.setTimeout(tick, online || !connected ? 2500 : 7000);
      }
    }
    void tick();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [
    token,
    busy,
    approved,
    online,
    source,
    from,
    category,
    watched,
    showReservations,
    revision,
    connected,
  ]);
  const options = Object.keys(places).map((k) => <option key={k}>{k}</option>);
  return (
    <>
      <header>
        <strong>
          <i>↗</i> RideMesh
        </strong>
        {token && (
          <span className={connected ? "live" : "reconnecting"}>
            {connected ? "● Live" : "Polling"}
          </span>
        )}
        {token ? (
          <button
            className="link"
            disabled={busy}
            onClick={() =>
              void run(async () => {
                try {
                  if (online) await offline().catch(() => {});
                  await api(
                    "/identity/logout",
                    { refresh: refresh.current },
                    "",
                  );
                } finally {
                  logout();
                }
              })
            }
          >
            Sign out
          </button>
        ) : (
          <span>Rider demo · Hyderabad</span>
        )}
      </header>
      {token && notice && (
        <div className="notice" role="status">
          {notice}
          <button className="link" onClick={() => setNotice("")}>
            Dismiss
          </button>
        </div>
      )}
      <main>
        <section>
          {approved && token && (
            <div className="shift">
              <small>
                Driver ·{" "}
                {online && location
                  ? "Online"
                  : online
                    ? "Connecting"
                    : "Offline"}
              </small>
              <label>
                Share position
                <select
                  value={source}
                  disabled={busy || (online && source === "GPS")}
                  onChange={(e) => setSource(e.target.value)}
                >
                  {options}
                  <option value="GPS" disabled={online}>
                    Use device GPS
                  </option>
                </select>
              </label>
              <p>
                {source === "GPS"
                  ? "The rider can share your live position with anyone holding a trip link."
                  : "Simulated position. Change landmarks to move the driver."}{" "}
                You have 15 seconds to accept each ride offer.
              </p>
              <button
                className="primary"
                disabled={busy}
                onClick={() => (online ? void run(offline) : goOnline(true))}
              >
                {online ? "Go offline" : "Go online"}
              </button>
              {assignment && (
                <div>
                  <b>
                    {[
                      assignment.pickup,
                      ...assignment.stops,
                      assignment.destination,
                    ]
                      .map(place)
                      .join(" → ")}
                  </b>
                  <p>
                    {assignment.pool ? "Pool · 2 riders" : assignment.category}{" "}
                    ·{" "}
                    {rupees(assignment.fare_minor * (assignment.pool ? 2 : 1))}{" "}
                    ·{" "}
                    {assignment.status === "OFFERED"
                      ? "New ride offer"
                      : titles[assignment.status]}
                  </p>
                  {assignment.status !== "OFFERED" && (
                    <p>
                      <a href="tel:112">Open dialer · 112 (India)</a> ·
                      Emergencies only
                    </p>
                  )}
                  {assignment.status === "OFFERED" ? (
                    <>
                      <OfferTimer until={assignment.offer_until!} />
                      <div className="decisions">
                        <button
                          className="primary"
                          disabled={busy}
                          onClick={() =>
                            void run(async () =>
                              assign(
                                await api(
                                  "/trips/" + assignment.trip_id + "/accept",
                                  {},
                                ),
                              ),
                            )
                          }
                        >
                          Accept ride
                        </button>
                        <button
                          className="link"
                          disabled={busy}
                          onClick={() =>
                            void run(async () => {
                              await api(
                                "/trips/" + assignment.trip_id + "/decline",
                                {},
                              );
                              assign(null);
                            })
                          }
                        >
                          Decline
                        </button>
                      </div>
                    </>
                  ) : (
                    <button
                      className="primary"
                      disabled={busy}
                      onClick={() =>
                        void run(async () => {
                          const updated = await api(
                            "/trips/" +
                              assignment.trip_id +
                              "/" +
                              (nextStop ? "stop" : next[assignment.status][0]),
                            nextStop ? { index: assignment.reached + 1 } : {},
                          );
                          assign(
                            updated.status === "COMPLETED" ? null : updated,
                          );
                        })
                      }
                    >
                      {nextStop
                        ? "Confirm stop " +
                          (assignment.reached + 1) +
                          " · " +
                          place(nextStop)
                        : next[assignment.status][1]}
                    </button>
                  )}
                </div>
              )}
            </div>
          )}
          {!token ? (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const form = e.currentTarget;
                void run(() => signIn(form));
              }}
            >
              <small>Rider account</small>
              <h1>{register ? "Create an account" : "Welcome back"}</h1>
              <p>
                {register
                  ? "Choose a username and password to request your first demo ride."
                  : "Sign in to request a ride and see your trips."}
              </p>
              <label>
                Username
                <input
                  name="username"
                  required
                  maxLength={150}
                  autoComplete="username"
                />
              </label>
              <label>
                Password
                <input
                  name="password"
                  type="password"
                  required
                  minLength={8}
                  maxLength={256}
                  placeholder="At least 8 characters"
                  autoComplete={register ? "new-password" : "current-password"}
                />
              </label>
              <button className="primary" disabled={busy}>
                {busy
                  ? "Please wait…"
                  : register
                    ? "Create account →"
                    : "Sign in →"}
              </button>
              <button
                className="link"
                type="button"
                disabled={busy}
                onClick={() => {
                  setRegister(!register);
                  warn("");
                }}
              >
                {register
                  ? "Already registered? Sign in"
                  : "Create a new account"}
              </button>
            </form>
          ) : sent ? (
            <div role="status">
              <small>Hyderabad · Demo ride</small>
              <h1>{titles[trips[0]?.status] ?? "Ride requested"}</h1>
              <h3>
                {[from, ...(trips[0]?.stops ?? []).map(place), to].join(" → ")}
              </h3>
              <p>
                {trips[0]?.status === "SCHEDULED" && trips[0].scheduled_at
                  ? "Driver search starts " +
                    new Date(trips[0].scheduled_at).toLocaleString() +
                    "."
                  : trips[0]?.status === "REQUESTED"
                    ? Date.now() <
                      (trips[0].search_until
                        ? Date.parse(trips[0].search_until)
                        : Date.parse(trips[0].created_at) + 300000)
                      ? trips[0].pool && !trips[0].paired
                        ? "Waiting up to five minutes for a second rider on this route."
                        : "Searching for an available driver for up to five minutes."
                      : "Search ended. Cancel and request again."
                    : trips[0]?.status === "COMPLETED"
                      ? "Your ride is saved in Recent rides."
                      : "Follow your trip on the map."}{" "}
                Payments are simulated.
              </p>
              <button className="primary" onClick={() => confirm(false)}>
                Plan another ride
              </button>
            </div>
          ) : (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void run(book);
              }}
            >
              <small>Hyderabad · Demo</small>
              <h1>Where to?</h1>
              {Object.entries(shortcuts).map(([slot, name]) => (
                <div key={slot} className="shortcut">
                  <b>
                    {slot} · {name}
                  </b>
                  <button
                    type="button"
                    className="link"
                    disabled={busy}
                    onClick={() => start(name)}
                  >
                    From here
                  </button>
                  <button
                    type="button"
                    className="link"
                    disabled={busy}
                    onClick={() => end(name)}
                  >
                    To here
                  </button>
                </div>
              ))}
              <label>
                Pickup
                <select
                  disabled={busy}
                  value={from}
                  onChange={(e) => start(e.target.value)}
                >
                  {options}
                </select>
              </label>
              {stops.map((name, i) => (
                <div className="stop-row" key={i}>
                  <label>
                    Stop {i + 1}
                    <select
                      disabled={busy}
                      value={name}
                      onChange={(e) =>
                        setStops(
                          stops.map((old, j) =>
                            j === i ? e.target.value : old,
                          ),
                        )
                      }
                    >
                      {options}
                    </select>
                  </label>
                  <button
                    type="button"
                    className="link"
                    disabled={busy}
                    onClick={() => setStops(stops.filter((_, j) => j !== i))}
                  >
                    Remove
                  </button>
                </div>
              ))}
              {stops.length < 2 && (
                <button
                  className="link add-stop"
                  type="button"
                  disabled={busy}
                  onClick={() =>
                    setStops([
                      ...stops,
                      Object.keys(places).find(
                        (k) => ![from, to, ...stops].includes(k),
                      )!,
                    ])
                  }
                >
                  + Add stop
                </button>
              )}
              <label>
                Destination
                <select
                  disabled={busy}
                  value={to}
                  onChange={(e) => end(e.target.value)}
                >
                  {options}
                </select>
              </label>
              <label>
                Ride category
                <select
                  value={category}
                  disabled={busy}
                  onChange={(e) => chooseCategory(e.target.value)}
                >
                  <option value="STANDARD">Standard · 1×</option>
                  <option value="XL">XL · 1.4×</option>
                </select>
              </label>
              {canPool && (
                <div className="pool-choice">
                  <label>
                    <input
                      type="checkbox"
                      disabled={busy}
                      checked={pooled}
                      onChange={(e) => setPool(e.target.checked)}
                    />
                    Pool with one rider
                  </label>
                  <p>
                    Half the base fare per seat. Both riders must choose the
                    same route. Cancelling before the trip starts cancels both
                    seats.
                  </p>
                </div>
              )}
              <details className="plan">
                <summary>Schedule, promo & saved places</summary>
                <label>
                  Start driver search (local time)
                  <input
                    type="datetime-local"
                    disabled={busy}
                    value={when}
                    onChange={(e) => schedule(e.target.value)}
                  />
                </label>
                {when && (
                  <label>
                    Weekly rides
                    <select
                      value={repeat}
                      disabled={busy}
                      onChange={(e) => setRepeat(Number(e.target.value))}
                    >
                      {[1, 2, 3, 4].map((n) => (
                        <option value={n} key={n}>
                          {n === 1 ? "Just once" : n + " rides, one per week"}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                {when && (
                  <button
                    type="button"
                    className="link"
                    disabled={busy}
                    onClick={() => {
                      schedule("");
                      setRepeat(1);
                    }}
                  >
                    Ride now
                  </button>
                )}
                <label>
                  Promo code
                  <input
                    disabled={busy}
                    value={promo}
                    maxLength={10}
                    placeholder="RIDE20"
                    onChange={(e) =>
                      setPromo(e.target.value.toUpperCase().trim())
                    }
                  />
                </label>
                <p>RIDE20 saves 20% up to ₹50. Schedule up to 30 days ahead.</p>
                {["Home", "Work"].map((slot) => (
                  <label key={slot}>
                    Saved {slot}
                    <select
                      disabled={busy}
                      value={shortcuts[slot] ?? ""}
                      onChange={(e) => {
                        const landmark = e.target.value || null;
                        void run(async () => {
                          const version = generation.current;
                          const data = await api("/trips/places", {
                            slot,
                            landmark,
                          });
                          if (version === generation.current)
                            setShortcuts(data);
                        });
                      }}
                    >
                      <option value="">No saved place</option>
                      {options}
                    </select>
                  </label>
                ))}
              </details>
              <p>
                {when
                  ? "Search starts " + new Date(when).toLocaleString()
                  : near === null
                    ? "Checking nearby drivers…"
                    : near + " available within 1.5 km of pickup"}
              </p>
              <p>
                {invalidRoute ? (
                  "Choose different locations for all stops."
                ) : promo && promo !== "RIDE20" ? (
                  "Unknown promo. Try RIDE20 or clear the code."
                ) : when &&
                  (Date.parse(when) <= Date.now() ||
                    Date.parse(when) + (repeat - 1) * 7 * 86400000 >
                      Date.now() + 30 * 86400000) ? (
                  "All rides must start within the next 30 days."
                ) : price ? (
                  <>
                    <b>{rupees(price.fare_minor)}</b> ·{" "}
                    {(price.meters / 1000).toFixed(1)} km ·{" "}
                    {pooled
                      ? "per seat"
                      : price.multiplier.toFixed(1) + "× demand"}
                    <br />
                    {price.discount_minor > 0 && (
                      <strong>Saved {rupees(price.discount_minor)} · </strong>
                    )}
                    {when && repeat > 1 && (
                      <strong>
                        {repeat} weekly rides ·{" "}
                        {rupees(price.fare_minor * repeat)} total ·{" "}
                      </strong>
                    )}{" "}
                    Demo quote · No real charge
                  </>
                ) : quoteError ? (
                  <button
                    className="link"
                    type="button"
                    onClick={() => requote((v) => v + 1)}
                  >
                    Retry quote
                  </button>
                ) : (
                  "Calculating fare…"
                )}
              </p>
              <button
                className="primary"
                disabled={busy || invalidRoute || !price}
              >
                {busy
                  ? "Saving…"
                  : when
                    ? repeat > 1
                      ? "Schedule " + repeat + " rides →"
                      : "Schedule ride →"
                    : "Request ride →"}
              </button>
            </form>
          )}
          {token && (
            <details>
              <summary>Drive with RideMesh</summary>
              {driver === "NOT_APPLIED" ? (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    const body = Object.fromEntries(
                      new FormData(e.currentTarget),
                    );
                    void run(async () =>
                      setDriver((await api("/identity/driver", body)).status),
                    );
                  }}
                >
                  <p>
                    Use synthetic demo references only. Do not enter real
                    documents.
                  </p>
                  <label>
                    Vehicle class
                    <select name="category">
                      <option value="STANDARD">Standard</option>
                      <option value="XL">XL</option>
                    </select>
                  </label>
                  <label>
                    Demo licence reference
                    <input
                      name="licence_ref"
                      required
                      pattern="DEMO-DL-[A-Z0-9]{4,12}"
                      placeholder="DEMO-DL-1234"
                    />
                  </label>
                  <label>
                    Demo registration reference
                    <input
                      name="registration_ref"
                      required
                      pattern="DEMO-RC-[A-Z0-9]{4,12}"
                      placeholder="DEMO-RC-1234"
                    />
                  </label>
                  <label>
                    Vehicle model
                    <input
                      required
                      name="vehicle"
                      maxLength={80}
                      placeholder="Example sedan"
                    />
                  </label>
                  <label>
                    Registration plate
                    <input
                      required
                      name="plate"
                      minLength={3}
                      maxLength={16}
                      placeholder="DEMO 123"
                    />
                  </label>
                  <button className="primary" disabled={busy}>
                    Submit application
                  </button>
                </form>
              ) : (
                <>
                  <p>Application status · {driver}</p>
                  <button
                    className="link"
                    disabled={busy}
                    onClick={() =>
                      void run(async () =>
                        setDriver((await api("/identity/driver")).status),
                      )
                    }
                  >
                    Check status
                  </button>
                </>
              )}
            </details>
          )}
          {syncError && <p role="alert">{syncError}</p>}
          {error && <p role="alert">{error}</p>}
        </section>
        {token ? (
          <article>
            <small>
              {shown ? shown.status.replaceAll("_", " ") : "Pickup preview"}
            </small>
            {!shown && (
              <div>
                {["pickup", "destination"].map((field) => (
                  <button
                    type="button"
                    className="link"
                    key={field}
                    disabled={busy}
                    aria-pressed={picking === field}
                    onClick={() => pick(picking === field ? "" : field)}
                  >
                    Set {field} on map
                  </button>
                ))}
                {picking && (
                  <p role="status">Select a landmark dot for your {picking}.</p>
                )}
              </div>
            )}
            <LiveMap
              choose={
                !shown && picking && !busy
                  ? (name) => {
                      if (picking === "pickup") start(name);
                      else end(name);
                      pick("");
                    }
                  : undefined
              }
              road={shown ? shown.road : price}
              pickup={shown?.pickup ?? places[from]}
              destination={shown?.destination ?? places[to]}
              places={places}
              driver={
                assignment || online ? location : shown?.tracking?.position
              }
            />
            {shown && (
              <p>
                {shown.category} ·{" "}
                {shown.road
                  ? (shown.road.meters / 1000).toFixed(1) + " km"
                  : ""}
              </p>
            )}
            {shown && chat(shown, assignment ? "rider" : "driver")}
            {payments && (
              <Wallet
                wallet={payments.wallet}
                busy={busy}
                add={() =>
                  void run(async () => {
                    const version = generation.current;
                    topUpKey.current ||= crypto.randomUUID();
                    const wallet = await api(
                      "/payments/wallet/top-up",
                      {},
                      token,
                      topUpKey.current,
                    );
                    if (version === generation.current) {
                      topUpKey.current = "";
                      setPayments({ ...payments, wallet });
                    }
                  })
                }
              />
            )}
            {paymentError && (
              <p role="alert">Receipts temporarily unavailable. Retrying…</p>
            )}
            {payments && (approved || payments.earnings.length > 0) && (
              <Earnings summary={payments} />
            )}
            {approved && (
              <Demand places={places} load={() => api("/trips/demand")} />
            )}
            {approved && stats && (
              <div className="performance">
                <small>Driver performance · All time</small>
                <h3>
                  {stats.completed} completed bookings · {stats.scheduled}{" "}
                  scheduled
                </h3>
                <p>
                  Gross fares {rupees(stats.gross_minor)} · Average{" "}
                  {stats.average_minor === null
                    ? "—"
                    : rupees(Math.round(stats.average_minor))}
                </p>
                <p>
                  {stats.refunded} refunded · Gross fares include refunds and
                  fees.
                </p>
              </div>
            )}
            <small>Trip history</small>
            <h2>Recent rides</h2>
            {trips.length > 0 && (
              <button
                className="link export"
                disabled={busy}
                onClick={() =>
                  void run(async () => {
                    const file = await api("/trips/export");
                    const url = URL.createObjectURL(file);
                    const a = document.createElement("a");
                    a.href = url;
                    a.download = "ridemesh-rides.csv";
                    a.click();
                    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
                  })
                }
              >
                Download all rides (CSV)
              </button>
            )}
            <button
              className="link"
              disabled={busy}
              onClick={() =>
                void run(async () =>
                  setReservations(
                    reservations ? null : await api("/trips/reservations"),
                  ),
                )
              }
            >
              {reservations ? "Hide reservations" : "Upcoming reservations"}
            </button>
            {reservations?.length === 0 && <p>No scheduled rides.</p>}
            {reservations?.map((t) => (
              <section key={t.trip_id} className="trip">
                <b>{new Date(t.scheduled_at!).toLocaleString()}</b>
                <p>
                  {place(t.pickup)} → {place(t.destination)} ·{" "}
                  {rupees(t.fare_minor)}{" "}
                  {t.series_id &&
                    " · Week " + t.series_index + " of " + t.repeat_count}
                </p>
                {["cancel", ...(t.series_id ? ["cancel-series"] : [])].map(
                  (action) => (
                    <button
                      key={action}
                      className="link cancel"
                      disabled={busy}
                      onClick={() =>
                        void run(async () => {
                          if (
                            action === "cancel-series" &&
                            !window.confirm(
                              "Cancel every still-scheduled ride in this series?",
                            )
                          )
                            return;
                          await api(
                            "/trips/" +
                              (action === "cancel" ? t.trip_id : t.series_id) +
                              "/" +
                              action,
                            {},
                          );
                          setReservations(await api("/trips/reservations"));
                          history(await api("/trips"));
                          confirm(false);
                        })
                      }
                    >
                      {action === "cancel"
                        ? "Cancel this ride"
                        : "Cancel remaining series"}
                    </button>
                  ),
                )}
              </section>
            ))}
            {!trips.length && <p>Your requests will appear here.</p>}
            {trips.map((t) => (
              <div className="trip" key={t.trip_id}>
                <b>
                  {[t.pickup, ...t.stops, t.destination].map(place).join(" → ")}
                </b>
                <p>
                  {new Date(t.created_at).toLocaleString()} · {t.currency}{" "}
                  {t.fare_minor / 100}
                </p>
                <small>
                  {t.status}
                  {t.pool ? (t.paired ? " · Pool · 2 seats" : " · Pool") : ""}
                  {t.promo ? " · " + t.promo : ""}
                </small>
                {shown?.trip_id !== t.trip_id && chat(t, "driver")}
                {t.stops.length > 0 && (
                  <p>
                    {t.reached} of {t.stops.length} stops reached
                  </p>
                )}
                {t.scheduled_at && (
                  <p>
                    Scheduled for {new Date(t.scheduled_at).toLocaleString()}
                  </p>
                )}
                {["MATCHED", "DRIVER_ARRIVING", "IN_PROGRESS"].includes(
                  t.status,
                ) && <Safety id={t.trip_id} api={api} />}
                {t.status === "COMPLETED" &&
                  payments &&
                  (payments.rides.some((item) => item.trip_id === t.trip_id) ? (
                    <PaymentCard
                      item={payments.rides.find(
                        (item) => item.trip_id === t.trip_id,
                      )!}
                      busy={busy}
                      change={(operation) =>
                        void run(async () => {
                          const result = await api(
                            "/payments/" + t.trip_id + "/" + operation,
                            {},
                          );
                          setPayments({
                            ...payments,
                            rides: payments.rides.map((item) =>
                              item.trip_id === t.trip_id ? result : item,
                            ),
                          });
                        })
                      }
                    />
                  ) : (
                    <p>Preparing receipt…</p>
                  ))}
                {t.status === "COMPLETED" && (
                  <Care
                    trip={t}
                    busy={busy}
                    submit={(action, data) =>
                      void run(async () => {
                        const version = generation.current;
                        const updated = await api(
                          "/trips/" + t.trip_id + "/" + action,
                          data,
                        );
                        if (version === generation.current)
                          history((rows) =>
                            rows.map((row) =>
                              row.trip_id === t.trip_id
                                ? { ...row, ...updated }
                                : row,
                            ),
                          );
                      })
                    }
                  />
                )}
                {t.status === "REQUESTED" &&
                  Date.now() >=
                    (t.search_until
                      ? Date.parse(t.search_until)
                      : Date.parse(t.created_at) + 300000) && (
                    <p>Search ended. Cancel and request again.</p>
                  )}
                {[
                  "SCHEDULED",
                  "REQUESTED",
                  "OFFERED",
                  "MATCHED",
                  "DRIVER_ARRIVING",
                ].includes(t.status) && (
                  <button
                    className="link cancel"
                    disabled={busy}
                    onClick={() =>
                      void run(async () => {
                        const changed = await api(
                          "/trips/" + t.trip_id + "/cancel",
                          {},
                        );
                        history(
                          trips.map((row) =>
                            row.trip_id === t.trip_id ? changed : row,
                          ),
                        );
                        if (t.trip_id === trips[0].trip_id) confirm(false);
                      })
                    }
                  >
                    {t.paired ? "Cancel both seats" : "Cancel ride"}
                  </button>
                )}
              </div>
            ))}
          </article>
        ) : (
          <aside>
            <svg viewBox="0 0 500 500" aria-hidden="true">
              <defs>
                <pattern
                  id="grid"
                  width="84"
                  height="62"
                  patternUnits="userSpaceOnUse"
                  patternTransform="rotate(-22)"
                >
                  <path
                    d="M0 62V0H84M34 0V62"
                    fill="none"
                    stroke="#344c50"
                    strokeWidth="4"
                  />
                </pattern>
              </defs>
              <rect width="500" height="500" fill="url(#grid)" />
              <path
                d="M-12 126Q80 100 170 245T520 340"
                stroke="#355e69"
                strokeWidth="28"
                fill="none"
              />
              <path
                d="M85 324L165 292L138 225L290 163L266 104L389 54"
                stroke="#9ffac1"
                strokeWidth="8"
                strokeLinejoin="round"
                fill="none"
              />
              {[
                [85, 324],
                [389, 54],
              ].map(([x, y]) => (
                <circle
                  key={x}
                  cx={x}
                  cy={y}
                  r="13"
                  fill="#102a2e"
                  stroke="#9ffac1"
                  strokeWidth="8"
                />
              ))}
            </svg>
            <div>
              <small>Hyderabad</small>
              <h2>Charminar → HITEC City</h2>Sample route · Dynamic fares
            </div>
          </aside>
        )}
      </main>
    </>
  );
}
const root = createRoot(document.getElementById("root")!);
function render() {
  root.render(
    location.hash.startsWith("#follow=") ? (
      <Follow key={location.hash} places={places} />
    ) : (
      <App />
    ),
  );
}
window.addEventListener("hashchange", render);
render();
