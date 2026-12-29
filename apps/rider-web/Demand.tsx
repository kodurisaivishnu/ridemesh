import { useEffect, useRef, useState } from "react";
import L from "leaflet";

type Point = { lat: number; lon: number };
type Report = {
  as_of: string;
  history_days: number;
  zones: { name: string; recent: number; forecast: number }[];
};

function Heatmap({
  report,
  places,
}: {
  report: Report;
  places: Record<string, Point>;
}) {
  const host = useRef<HTMLDivElement>(null);
  const [future, setFuture] = useState(false);
  useEffect(() => {
    const map = L.map(host.current!, {
      scrollWheelZoom: false,
      attributionControl: false,
    });
    const bounds = L.latLngBounds([]);
    for (const zone of report.zones) {
      const point = places[zone.name];
      if (!point) continue;
      const xy = L.latLng(point.lat, point.lon);
      bounds.extend(xy);
      const count = future ? zone.forecast : zone.recent;
      const color = count >= 5 ? "#c54f28" : count > 0 ? "#b78a16" : "#607e71";
      for (const scale of [1, 0.67, 0.34]) {
        L.circleMarker(xy, {
          radius: (10 + Math.min(34, 10 * Math.sqrt(count))) * scale,
          fillColor: color,
          stroke: false,
          fillOpacity: 0.3,
        }).addTo(map);
      }
      L.circleMarker(xy, { radius: 4, color, fillOpacity: 1 })
        .bindTooltip(
          (zone.name === "Secunderabad Station" ? "Station" : zone.name) +
            " · " +
            count,
          {
            permanent: host.current!.clientWidth >= 340,
            direction: ["HITEC City", "Secunderabad Station"].includes(
              zone.name,
            )
              ? "top"
              : "bottom",
          },
        )
        .addTo(map);
    }
    function fit() {
      map.invalidateSize();
      map.fitBounds(bounds, { padding: [70, 48], animate: false });
    }
    fit();
    const observer = new ResizeObserver(fit);
    observer.observe(host.current!);
    return () => {
      observer.disconnect();
      map.remove();
    };
  }, [report, future, places]);
  return (
    <>
      <label>
        Demand window
        <select
          value={future ? "next" : "last"}
          onChange={(e) => setFuture(e.target.value === "next")}
        >
          <option value="last">Requests · Last 30 min</option>
          <option value="next">Forecast · Next 30 min</option>
        </select>
      </label>
      <div
        ref={host}
        className="demand-map"
        aria-label="Requests by pickup landmark"
      />
      <table>
        <thead>
          <tr>
            <th>Pickup</th>
            <th>Recent</th>
            <th>Forecast</th>
          </tr>
        </thead>
        <tbody>
          {report.zones.map((z) => (
            <tr key={z.name}>
              <td>{z.name}</td>
              <td>{z.recent}</td>
              <td>{z.forecast.toFixed(1)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p>
        Updated {new Date(report.as_of).toLocaleTimeString()} ·{" "}
        {report.history_days} days of history. Larger circles mean more
        requests. Estimates include cancelled bookings.
      </p>
    </>
  );
}

export function Demand({
  load,
  places,
}: {
  load: () => Promise<Report>;
  places: Record<string, Point>;
}) {
  const [open, setOpen] = useState(false);
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState(false);
  const current = useRef(load);
  useEffect(() => {
    current.current = load;
  }, [load]);
  useEffect(() => {
    if (!open) return;
    let stop = false,
      timer = 0;
    async function update() {
      try {
        const row = await current.current();
        if (!stop) {
          setReport(row);
          setError(false);
        }
      } catch {
        if (!stop) {
          setError(true);
          setReport(null);
        }
      }
      if (!stop) timer = window.setTimeout(update, 60000);
    }
    void update();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [open]);
  return (
    <details className="demand" onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>Pickup demand & forecast</summary>
      {open &&
        (report ? (
          <Heatmap report={report} places={places} />
        ) : (
          <p>
            {error ? "Demand unavailable. Retrying…" : "Loading pickup demand…"}
          </p>
        ))}
    </details>
  );
}
