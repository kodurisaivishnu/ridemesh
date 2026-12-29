import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

export type Road = {
  arrival_at?: string;
  stops?: Point[];
  line: [number, number][];
  seconds: number | null;
  meters: number;
};
type Point = { lat: number; lon: number };
const xy = (p: Point): L.LatLngTuple => [p.lat, p.lon];

export function LiveMap({
  pickup,
  destination,
  driver,
  places,
  road,
  choose,
}: {
  choose?: (name: string) => void;
  pickup: Point;
  destination: Point;
  driver?: Point;
  road?: Road | null;
  places: Record<string, Point>;
}) {
  const host = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const [streets, showStreets] = useState(false);
  useEffect(() => {
    const m = L.map(host.current!, { scrollWheelZoom: false });
    map.current = m;
    L.control.scale({ imperial: false }).addTo(m);
    const observer = new ResizeObserver(() => m.invalidateSize());
    observer.observe(host.current!);
    return () => {
      observer.disconnect();
      m.remove();
      map.current = null;
    };
  }, []);
  useEffect(() => {
    if (!streets) return;
    const tiles = L.tileLayer(
      "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
      {
        maxZoom: 19,
        attribution:
          '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      },
    ).addTo(map.current!);
    return () => {
      tiles.remove();
    };
  }, [streets]);
  useEffect(() => {
    const m = map.current!;
    const layer = L.layerGroup().addTo(m);
    const bounds = L.latLngBounds([xy(pickup), xy(destination)]);
    const path =
      road?.line.map(([lon, lat]): L.LatLngTuple => [lat, lon]) ?? [];
    for (const point of path) bounds.extend(point);
    L.polyline(path.length ? path : [xy(pickup), xy(destination)], {
      color: "#146955",
      weight: 3,
      dashArray: path.length ? undefined : "6 6",
    }).addTo(layer);
    for (const [name, p] of Object.entries(places)) {
      if (choose) bounds.extend(xy(p));
      const origin = p.lat === pickup.lat && p.lon === pickup.lon;
      const end = p.lat === destination.lat && p.lon === destination.lon;
      const mark = L.circleMarker(xy(p), {
        radius: choose ? 10 : origin || end ? 7 : 3,
        fillOpacity: 1,
        weight: 2,
        color: "white",
        fillColor: end ? "#b83f26" : "#08624d",
      }).addTo(layer);
      if (choose) mark.on("click", () => choose(name));
      mark.bindTooltip(name, {
        permanent: !!choose || origin || end,
        direction: origin ? "bottom" : "top",
        offset: [0, origin ? 7 : -7],
      });
    }
    road?.stops?.forEach((point, index) => {
      bounds.extend(xy(point));
      L.circleMarker(xy(point), {
        radius: 7,
        color: "white",
        weight: 2,
        fillColor: "#825109",
        fillOpacity: 1,
      })
        .bindTooltip("Stop " + (index + 1), {
          permanent: true,
          direction: "top",
        })
        .addTo(layer);
    });
    if (driver) {
      bounds.extend(xy(driver));
      L.circleMarker(xy(driver), {
        radius: 10,
        color: "white",
        weight: 3,
        fillColor: "#2050da",
        fillOpacity: 1,
      })
        .bindTooltip("Driver", {
          permanent: true,
          direction: "right",
          offset: [10, 0],
        })
        .addTo(layer);
    }
    if (!m.getZoom() || !m.getBounds().contains(bounds))
      m.fitBounds(bounds, { padding: [50, 48], maxZoom: 15, animate: false });
    return () => {
      layer.remove();
    };
  }, [
    road,
    choose,
    pickup.lat,
    pickup.lon,
    destination.lat,
    destination.lon,
    driver?.lat,
    driver?.lon,
    places,
  ]);
  return (
    <div className="map-wrap">
      <div
        ref={host}
        className="map"
        aria-label="Live pickup, destination and driver map"
      />
      <p>
        {driver
          ? "Blue dot · driver position"
          : "Green · pickup   /   Red · destination"}{" "}
        ·{" "}
        {road?.seconds ? (
          <>
            {road.arrival_at && (
              <>
                Estimated arrival{" "}
                {new Date(road.arrival_at).toLocaleTimeString([], {
                  hour: "2-digit",
                  minute: "2-digit",
                })}{" "}
                ·{" "}
              </>
            )}
            {Math.ceil(road.seconds / 60)} min estimated drive ·{" "}
            <a
              href="https://www.openstreetmap.org/copyright"
              target="_blank"
              rel="noreferrer"
            >
              © OpenStreetMap contributors
            </a>{" "}
            · OSRM
          </>
        ) : (
          "Straight line"
        )}
      </p>
      <label>
        <input
          type="checkbox"
          checked={streets}
          onChange={(e) => showStreets(e.target.checked)}
        />{" "}
        Street tiles from OpenStreetMap (shares map area)
      </label>
    </div>
  );
}
