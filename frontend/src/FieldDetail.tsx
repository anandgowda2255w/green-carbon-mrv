import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ResponsiveContainer,
  ComposedChart,
  Line,
  Bar,
  ReferenceArea,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ReferenceDot,
} from "recharts";
import { request, type Detail, type Identity, type Plot, fmt } from "./api";
import { Empty, Status } from "./ui";
import { useLang } from "./i18n";
function Thumbnail({ id, actor }: { id: string; actor: string }) {
  const [url, set] = useState("");
  useEffect(() => {
    let active = true,
      objectURL = "";
    void fetch("/api/mrv/thumbnail/" + id, {
      headers: { "X-Demo-User": actor },
    })
      .then(async (r) => {
        if (r.ok && active) {
          const blob = await r.blob();
          if (active) {
            objectURL = URL.createObjectURL(blob);
            set(objectURL);
          }
        }
      })
      .catch(() => {});
    return () => {
      active = false;
      if (objectURL) URL.revokeObjectURL(objectURL);
    };
  }, [id, actor]);
  return url ? (
    <img width="140" src={url} alt="圃場写真 / Field photograph" />
  ) : null;
}
export default function FieldDetail({
  field,
  id,
}: {
  field: Plot;
  id: Identity;
}) {
  const { L, t } = useLang();
  const q = useQuery({
    queryKey: ["detail", id, field.sid],
    queryFn: () => request<Detail>("/mrv/season/" + field.sid, id.actor),
  });
  if (q.isPending) return <p>{t("loading")}</p>;
  if (q.isError) return <p role="alert">{t("error")}</p>;
  const d = q.data,
    byDate = new Map<
      string,
      { date: string; vv?: number; vh?: number; rain?: number }
    >();
  const add = (date: string) => {
    const row = byDate.get(date) || { date };
    byDate.set(date, row);
    return row;
  };
  for (const e of d.evidence) {
    if (!e.date) continue;
    const r = add(e.date);
    if (e.kind === "satellite" && !e.reason) {
      r.vv = e.vv;
      r.vh = e.vh;
    }
    if (e.kind === "weather") r.rain = e.rain_mm;
  }
  if (field.start) add(field.start);
  if (field.end) add(field.end);
  const series = [...byDate.values()].sort((a, b) =>
    a.date.localeCompare(b.date),
  );
  return (
    <>
      <section className="card">
        <div className="section-head">
          <h2>
            {field.id} · {L("観測タイムライン", "Observation timeline")}
          </h2>
          <Status value={field.status} />
        </div>
        <p>
          {L("申告期間", "Declared window")} {field.start || "—"} →{" "}
          {field.end || "—"}
        </p>
        {d.check.reason && <p className="quiet">{d.check.reason}</p>}
        <p>
          {t("orbit")}: {d.check.orbit || "—"}
        </p>
        {d.check.windows?.map((w) => (
          <p key={w.start}>
            {L("衛星観測の乾燥期間", "Satellite dry observations")} {w.start} →{" "}
            {w.end}
          </p>
        ))}
        <ResponsiveContainer width="100%" height={280}>
          <ComposedChart data={series}>
            <CartesianGrid strokeDasharray="3 4" />
            <XAxis dataKey="date" tickFormatter={(v) => String(v).slice(5)} />
            <YAxis yAxisId="radar" unit=" dB" width={62} />
            <YAxis yAxisId="rain" orientation="right" unit=" mm" />
            <Tooltip />
            <Legend />
            {field.start && field.end && (
              <ReferenceArea
                yAxisId="radar"
                x1={field.start}
                x2={field.end}
                fill="#d2b35b"
                fillOpacity={0.16}
              />
            )}
            {d.check.windows?.map((w) => (
              <ReferenceArea
                key={w.start}
                yAxisId="radar"
                x1={w.start}
                x2={w.end}
                fill="#4a9472"
                fillOpacity={0.18}
              />
            ))}
            <Bar
              yAxisId="rain"
              dataKey="rain"
              name={L("降水量", "Rain")}
              fill="#80a8c1"
            />
            <Line
              yAxisId="radar"
              dataKey="vv"
              name="VV"
              stroke="#286f50"
              connectNulls
            />
            <Line
              yAxisId="radar"
              dataKey="vh"
              name="VH"
              stroke="#9b661a"
              connectNulls
            />
            {d.evidence
              .filter((e) => e.kind === "photo" && e.date)
              .map((e) => (
                <ReferenceDot
                  key={e.id}
                  yAxisId="rain"
                  x={e.date}
                  y={0}
                  r={5}
                  fill="#84518b"
                  label="📷"
                />
              ))}
          </ComposedChart>
        </ResponsiveContainer>
        <p className="quiet">
          {L(
            "観測間隔は約6–12日。10 m画素は小さな圃場で不安定で、稲の生長も後方散乱を高めます。観測は判断材料です。",
            "Observations arrive about every 6–12 days. Small plots are noisy at 10 m and canopy growth raises backscatter. Interpret the series as supporting evidence.",
          )}
        </p>
      </section>
      <section className="card">
        <h2>{L("算定内訳", "Calculation breakdown")}</h2>
        <strong>
          {field.estimate
            ? fmt(field.estimate.reduction_tco2e, 3) + " t CO₂e"
            : "—"}
        </strong>
        {d.formula.map((x) => (
          <p className="formula" key={x}>
            {x}
          </p>
        ))}
      </section>
      <section className="card">
        <h2>{L("証拠一覧", "Evidence register")}</h2>
        {!d.evidence.length && <Empty />}
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  L("種別", "Type"),
                  L("日付", "Date"),
                  L("観測", "Observation"),
                  L("出典", "Source"),
                ].map((h) => (
                  <th key={h}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {d.evidence.map((e) => (
                <tr key={e.id}>
                  <td>{e.kind}</td>
                  <td>{e.date || "—"}</td>
                  <td>
                    {e.kind === "satellite"
                      ? `VV ${e.vv ?? "—"} / VH ${e.vh ?? "—"} dB · ${e.pixels} px · ${e.orbit || "—"} ${e.reason || ""}`
                      : e.kind === "weather"
                        ? `${e.rain_mm} mm`
                        : [e.assessment, e.vision].filter(Boolean).join(" · ")}
                  </td>
                  <td>{e.source}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      {d.evidence.some((e) => e.kind === "photo") && (
        <section className="card">
          <h2>{L("写真", "Photos")}</h2>
          {d.evidence
            .filter((e) => e.kind === "photo")
            .map((e) => (
              <Thumbnail key={e.id} id={e.id} actor={id.actor} />
            ))}
        </section>
      )}
      <section className="card">
        <h2>{t("audit")}</h2>
        {d.audit.map((a) => (
          <details key={a.id}>
            <summary>
              {a.at.slice(0, 16)} · {a.actor} · {a.entity}
            </summary>
            <pre>
              {JSON.stringify({ before: a.before, after: a.after }, null, 2)}
            </pre>
          </details>
        ))}
      </section>
    </>
  );
}
