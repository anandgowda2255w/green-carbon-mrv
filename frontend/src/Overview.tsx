import {
  BarChart,
  Bar,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
} from "recharts";
import { Sprout, Layers, ScanLine, Bell } from "lucide-react";
import { colors, fmt, statuses, type Workspace } from "./api";
import { useLang } from "./i18n";
import { Alerts, Empty, Status } from "./ui";
export default function Overview({
  ws,
  detail,
}: {
  ws: Workspace;
  detail: (sid: string) => void;
}) {
  const { L, t } = useLang(),
    n = ws.fields.length,
    verified = ws.fields.filter((f) => f.status === "verified").length;
  const open = ws.alerts.filter((a) => a.status === "open");
  const cards = [
    {
      icon: Sprout,
      label: L("確認済みの推計削減量", "Confirmed reduction"),
      value: fmt(ws.confirmed.reduction_tco2e),
      unit: "t CO₂e",
      note:
        ws.confirmed_fields +
        " / " +
        n +
        L("筆を確認 · 申告合計 ", " fields confirmed · declared total ") +
        fmt(ws.total.reduction_tco2e),
    },
    {
      icon: Layers,
      label: L("登録圃場", "Registered fields"),
      value: n,
      unit: L("筆", "fields"),
      note: L("対象年度の圃場", "In selected season"),
    },
    {
      icon: ScanLine,
      label: L("観測と整合", "Verified fields"),
      value: fmt(n ? (100 * verified) / n : 0, 0),
      unit: "%",
      note:
        L("整合した圃場", "Consistent fields") + " · " + verified + " / " + n,
    },
    {
      icon: Bell,
      label: L("未確認の通知", "Open alerts"),
      value: open.length,
      unit: L("件", "alerts"),
      note: L("アドバイザーで確認", "Review in Advisor"),
    },
  ];
  const slices = statuses.map((k) => ({
    key: k,
    name: t(k),
    value: ws.fields.filter((f) => f.status === k).length,
  }));
  const monthly = Object.entries(ws.monthly).map(([month, value]) => ({
    month,
    value: Number(value.toFixed(3)),
  }));
  return (
    <>
      <section className="metrics">
        {cards.map(({ icon: Icon, ...c }) => (
          <article className="metric" key={c.label}>
            <div className="metric-label">
              <Icon size={17} />
              {c.label}
            </div>
            <strong>
              {c.value} <small>{c.unit}</small>
            </strong>
            <footer>{c.note}</footer>
          </article>
        ))}
      </section>
      <div className="grid2">
        <section className="card">
          <h2>{L("月別の削減量（申告ベース）", "Monthly reduction (all declared)")}</h2>
          <p className="quiet">
            t CO₂e ·{" "}
            {L("中干し延長日数で配分", "Allocated by extended drainage days")}
          </p>
          {monthly.length ? (
            <ResponsiveContainer width="100%" height={205}>
              <BarChart data={monthly}>
                <CartesianGrid vertical={false} strokeDasharray="3 4" />
                <XAxis dataKey="month" />
                <YAxis width={38} />
                <Tooltip />
                <Bar
                  dataKey="value"
                  name="t CO₂e"
                  fill="#49896e"
                  maxBarSize={64}
                  radius={[5, 5, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <Empty />
          )}
        </section>
        <section className="card">
          <h2>{L("検証ステータス", "Verification status")}</h2>
          <div className="donut">
            <ResponsiveContainer width="50%" height={180}>
              <PieChart>
                <Pie
                  data={slices}
                  dataKey="value"
                  innerRadius="63%"
                  outerRadius="88%"
                  paddingAngle={2}
                >
                  {slices.map((s) => (
                    <Cell key={s.key} fill={colors[s.key]} />
                  ))}
                </Pie>
              </PieChart>
            </ResponsiveContainer>
            <div>
              {slices.map((s) => (
                <p key={s.key}>
                  <Status value={s.key} /> <b>{s.value}</b>
                </p>
              ))}
            </div>
          </div>
        </section>
      </div>
      <div className="grid2">
        <section className="card">
          <h2>{L("圃場別ランキング", "Field ranking")}</h2>
          {[...ws.fields]
            .sort(
              (a, b) =>
                (b.estimate?.reduction_tco2e || 0) -
                (a.estimate?.reduction_tco2e || 0),
            )
            .slice(0, 5)
            .map((f, i) => (
              <button
                className="rank"
                key={f.sid}
                onClick={() => detail(f.sid)}
              >
                <span>{i + 1}</span>
                <b>{f.id}</b>
                <Status value={f.status} />
                <strong>
                  {fmt(f.estimate?.reduction_tco2e || 0)} <small>t CO₂e</small>
                </strong>
              </button>
            ))}
        </section>
        <section className="card">
          <h2>{L("最近の通知", "Recent alerts")}</h2>
          <Alerts alerts={open.slice(0, 3)} />
        </section>
      </div>
      <section className="card">
        <h2>{L("圃場別の推計区間", "Field estimates and intervals")}</h2>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>{L("圃場", "Field")}</th>
                <th>{L("状態", "Status")}</th>
                <th>t CO₂e</th>
                <th>95%</th>
              </tr>
            </thead>
            <tbody>
              {ws.fields.map((f) => (
                <tr key={f.sid}>
                  <td>
                    <button onClick={() => detail(f.sid)}>{f.id}</button>
                  </td>
                  <td>
                    <Status value={f.status} />
                  </td>
                  <td>
                    {f.estimate ? fmt(f.estimate.reduction_tco2e, 3) : "—"}
                  </td>
                  <td>
                    {f.estimate
                      ? fmt(f.estimate.low_tco2e, 3) +
                        " – " +
                        fmt(f.estimate.high_tco2e, 3)
                      : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <p className="quiet">
        {ws.methodology_pending
          ? t("jcreditPending")
          : ws.methodology + " · " + ws.version}{" "}
        · {L("変動係数", "Varying factors")}: {ws.varying_factors.join(", ")}
      </p>
    </>
  );
}
