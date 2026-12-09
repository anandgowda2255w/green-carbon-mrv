import { useEffect, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import type { Geometry } from "geojson";
import "maplibre-gl/dist/maplibre-gl.css";
import { colors, fmt, statuses, type Plot } from "./api";
import { useLang } from "./i18n";
import { Button, Empty, Status } from "./ui";
export default function MapPage({
  fields,
  detail,
}: {
  fields: Plot[];
  detail: (s: string) => void;
}) {
  const { L, t } = useLang(),
    div = useRef<HTMLDivElement>(null),
    [filter, setFilter] = useState("all"),
    [selected, select] = useState(""),
    [failed, fail] = useState(false);
  const shown = fields.filter((f) => filter === "all" || f.status === filter),
    current = shown.find((f) => f.sid === selected);
  useEffect(() => {
    if (!div.current || !fields.length) return;
    const subset = fields.filter(
      (f) => filter === "all" || f.status === filter,
    );
    let map: maplibregl.Map;
    try {
      map = new maplibregl.Map({
        container: div.current,
        center: [fields[0].lon, fields[0].lat],
        zoom: 12,
        style: {
          version: 8,
          sources: {
            gsi: {
              type: "raster",
              tiles: [
                "https://cyberjapandata.gsi.go.jp/xyz/pale/{z}/{x}/{y}.png",
              ],
              tileSize: 256,
              attribution:
                '<a href="https://maps.gsi.go.jp/development/ichiran.html">地理院タイル</a>',
            },
          },
          layers: [{ id: "gsi", type: "raster", source: "gsi" }],
        },
      });
    } catch {
      fail(true);
      return;
    }
    map.on("load", () => {
      map.addSource("plots", {
        type: "geojson",
        data: {
          type: "FeatureCollection",
          features: subset.map((f) => ({
            type: "Feature",
            geometry: f.geometry as unknown as Geometry,
            properties: { sid: f.sid, color: colors[f.status] },
          })),
        },
      });
      map.addLayer({
        id: "paddies",
        source: "plots",
        type: "fill",
        paint: {
          "fill-color": ["get", "color"],
          "fill-opacity": 0.8,
          "fill-outline-color": "#153c30",
        },
      });
      map.on("click", "paddies", (e) =>
        select(String(e.features?.[0].properties.sid)),
      );
      if (subset.length) {
        const b = new maplibregl.LngLatBounds();
        subset.forEach((f) => b.extend([f.lon, f.lat]));
        map.fitBounds(b, { padding: 55, maxZoom: 15, duration: 0 });
      }
    });
    return () => map.remove();
  }, [fields, filter]);
  return (
    <div className="card">
      <select
        aria-label={t("all")}
        value={filter}
        onChange={(e) => setFilter(e.target.value)}
      >
        <option value="all">{t("all")}</option>
        {statuses.map((s) => (
          <option key={s} value={s}>
            {t(s)}
          </option>
        ))}
      </select>
      <div className="map-grid">
        <div ref={div} className="map" />
        <aside>
          <ul className="legend" aria-label={t("legend")}>
            {statuses.map((s) => (
              <li key={s}>
                <i style={{ background: colors[s] }} />
                {t(s)}
              </li>
            ))}
          </ul>
          {failed && (
            <p>
              {L(
                "地図を表示できません。下の圃場を選択してください。",
                "Map unavailable. Select a field below.",
              )}
            </p>
          )}
          <select
            aria-label={L("圃場", "Field")}
            value={current?.sid || ""}
            onChange={(e) => select(e.target.value)}
          >
            <option value="">{L("圃場を選択", "Select field")}</option>
            {shown.map((f) => (
              <option key={f.sid} value={f.sid}>
                {f.id}
              </option>
            ))}
          </select>
          {current && (
            <>
              <h2>{current.id}</h2>
              <Status value={current.status} />
              <p>{current.area} ha</p>
              <p>{fmt(current.estimate?.reduction_tco2e || 0)} t CO₂e</p>
              {current.approximate && (
                <small>{L("概略境界", "Approximate boundary")}</small>
              )}
              <Button onClick={() => detail(current.sid)}>{t("detail")}</Button>
            </>
          )}
          {!shown.length && <Empty />}
        </aside>
      </div>
    </div>
  );
}
