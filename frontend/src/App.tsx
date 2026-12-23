import { lazy, Suspense, useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Sprout,
  LayoutDashboard,
  Map as MapIcon,
  Layers,
  Bell,
  Columns3,
  FileText,
  MessagesSquare,
  Tractor,
  Moon,
  Languages,
  Menu,
  ChevronRight,
  Leaf,
} from "lucide-react";
import { load, request, type Account, type Identity } from "./api";
import { useLang } from "./i18n";
import { Alerts, Button, Empty } from "./ui";
import Overview from "./Overview";
import FieldDetail from "./FieldDetail";
import Farmer from "./Farmer";
import Board from "./Board";
import Reports from "./Reports";
import Assistant from "./Assistant";
const MapPage = lazy(() => import("./MapPage"));
const navigation = {
  overview: LayoutDashboard,
  map: MapIcon,
  detail: Layers,
  advisor: Bell,
  board: Columns3,
  reports: FileText,
  assistant: MessagesSquare,
  farmer: Tractor,
};
type Page = keyof typeof navigation;
function current(): Page {
  const p = location.pathname.slice(1);
  return p in navigation ? (p as Page) : "overview";
}
// With an account the app runs as that signed-in user; without one, as the demo role switcher.
export default function App({
  account,
  onSignOut,
}: { account?: Account; onSignOut?: () => void } = {}) {
  const { L, t, i18n } = useLang(),
    qc = useQueryClient(),
    [page, show] = useState<Page>(current);
  const [actor, setActor] = useState(
      account?.actor ?? (current() === "farmer" ? "farmer-1" : "aggregator"),
    ),
    // The demo data covers 2025 and 2026
    [year, setYear] = useState(account ? new Date().getFullYear() : 2026),
    [chosen, setProject] = useState("niigata-demo"),
    [sid, select] = useState("");
  const [dark, theme] = useState(localStorage.getItem("theme") === "dark"),
    [menu, open] = useState(false);
  const projects = useQuery({
    queryKey: ["projects", actor],
    queryFn: () =>
      request<{ id: string; name: string }[]>("/mrv/projects", actor),
  });
  // A real installation has no demo project, so fall back to the first one there is
  const listed = projects.data;
  const project =
    listed?.length && !listed.some((p) => p.id === chosen)
      ? listed[0].id
      : chosen;
  const id: Identity = { actor, year, project };
  const workspace = useQuery({
    queryKey: ["workspace", id],
    queryFn: () => load(id),
    enabled: Boolean(listed?.length),
    retry: 1,
  });
  const ws = workspace.data;
  function go(p: Page) {
    show(p);
    history.pushState(null, "", p === "overview" ? "/" : "/" + p);
    open(false);
  }
  function detail(next: string) {
    select(next);
    go("detail");
  }
  function refresh() {
    void qc.invalidateQueries();
  }
  useEffect(() => {
    const pop = () => show(current());
    window.addEventListener("popstate", pop);
    return () => window.removeEventListener("popstate", pop);
  }, []);
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("theme", dark ? "dark" : "light");
  }, [dark]);
  useEffect(() => {
    document.documentElement.lang = i18n.language;
  }, [i18n.language]);
  const isAggregator = account
    ? account.role === "aggregator"
    : actor === "aggregator";
  const allowed: Page[] =
    isAggregator
      ? (Object.keys(navigation) as Page[])
      : ["farmer", "detail", "advisor"];
  const active = allowed.includes(page) ? page : "farmer";
  const picked = ws?.fields.find((f) => f.sid === sid) || ws?.fields[0];
  return (
    <div className="shell">
      <aside className={"sidebar " + (menu ? "shown" : "")}>
        <div className="brand">
          <span>
            <Sprout size={24} />
          </span>
          Green Carbon
        </div>
        <div className="workspace-label">
          {L("プロジェクト管理", "Project workspace")}
        </div>
        <nav>
          {allowed.map((p) => {
            const Icon = navigation[p];
            return (
              <button
                key={p}
                className={active === p ? "on" : ""}
                onClick={() => go(p)}
              >
                <Icon size={18} />
                {t(p)}
              </button>
            );
          })}
        </nav>
        {!account && (
          <div className="sidebar-bottom">
            <Leaf size={18} />
            <span>{L("合成データのデモ", "Synthetic data demo")}</span>
          </div>
        )}
      </aside>
      <main>
        <header className="top">
          <button
            className="mobile-menu"
            aria-label={L("メニュー", "Menu")}
            onClick={() => open(!menu)}
          >
            <Menu />
          </button>
          <div className="crumb">
            Green Carbon <ChevronRight size={13} /> {t(active)}
          </div>
          <div className="top-controls">
            <button
              aria-label={L("言語を変更", "Change language")}
              onClick={() => {
                const lang = i18n.language === "ja" ? "en" : "ja";
                void i18n.changeLanguage(lang);
                localStorage.setItem("language", lang);
              }}
            >
              <Languages size={17} /> {i18n.language === "ja" ? "EN" : "日本語"}
            </button>
            <button
              aria-label={L("配色を変更", "Change theme")}
              onClick={() => theme(!dark)}
            >
              <Moon size={17} />
            </button>
            {account ? (
              <button
                className="account"
                aria-label={L("サインアウト", "Sign out")}
                onClick={onSignOut}
              >
                {account.actor} · {L("サインアウト", "Sign out")}
              </button>
            ) : (
              <select
                aria-label={L("デモ用ロール", "Demo role")}
                value={actor}
                onChange={(e) => {
                  setActor(e.target.value);
                  setProject("niigata-demo");
                  go(e.target.value === "aggregator" ? "overview" : "farmer");
                }}
              >
                <option value="aggregator">
                  {L("デモ · 集約者", "Demo · Aggregator")}
                </option>
                {[1, 2, 3, 4].map((n) => (
                  <option key={n} value={"farmer-" + n}>
                    {L("デモ · 農家", "Demo · Farmer")} {n}
                  </option>
                ))}
              </select>
            )}
          </div>
        </header>
        <div className="content">
          <div className="page-heading">
            <div>
              <p className="eyebrow">FIELD MONITORING / MRV</p>
              <h1>{t(active)}</h1>
            </div>
            <div className="filters">
              <select
                aria-label="Project"
                value={project}
                onChange={(e) => setProject(e.target.value)}
              >
                {(projects.data?.length
                  ? projects.data
                  : [{ id: project }]
                ).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.id === "niigata-demo"
                      ? L("新潟平野 · デモ", "Niigata Plain · Demo")
                      : p.id}
                  </option>
                ))}
              </select>
              <label className="year">
                <input
                  aria-label="Year"
                  type="number"
                  value={year}
                  onChange={(e) => setYear(Number(e.target.value))}
                />
              </label>
            </div>
          </div>
          {listed && !listed.length ? (
            isAggregator ? (
              <Reports id={id} refresh={refresh} />
            ) : (
              <Empty />
            )
          ) : projects.isError || workspace.isError ? (
            <div className="card" role="alert">
              {t("error")}{" "}
              <Button onClick={refresh}>{t("retry")}</Button>
            </div>
          ) : !ws ? (
            <p>{t("loading")}</p>
          ) : !ws.fields.length &&
            active !== "reports" &&
            active !== "assistant" ? (
            <Empty />
          ) : (
            <Suspense fallback={<p>{t("loading")}</p>}>
              {active === "overview" && <Overview ws={ws} detail={detail} />}
              {active === "map" && (
                <MapPage fields={ws.fields} detail={detail} />
              )}
              {active === "detail" && picked && (
                <>
                  <label className="picker">
                    {L("圃場", "Field")}
                    <select
                      value={picked.sid}
                      onChange={(e) => select(e.target.value)}
                    >
                      {ws.fields.map((f) => (
                        <option key={f.sid} value={f.sid}>
                          {f.id}
                        </option>
                      ))}
                    </select>
                  </label>
                  <FieldDetail field={picked} id={id} />
                </>
              )}
              {active === "advisor" && (
                <>
                  <section className="card">
                    <h2>{L("排水管理の通知", "Drainage alerts")}</h2>
                    <Alerts
                      alerts={ws.alerts}
                      ack={async (key) => {
                        await request("/mrv/acknowledge", actor, { id: key });
                        refresh();
                      }}
                    />
                  </section>
                  <section className="card">
                    <h2>{L("圃場ごとの目標日", "Drainage target dates")}</h2>
                    {ws.fields.map((f) => (
                      <p key={f.sid}>
                        {f.id} · {f.days_drained} {L("日経過", "days drained")}{" "}
                        ({f.as_of}) → {f.advice || "—"}
                      </p>
                    ))}
                  </section>
                </>
              )}
              {active === "board" && (
                <Board id={id} ws={ws} refresh={refresh} detail={detail} />
              )}
              {active === "reports" && <Reports id={id} refresh={refresh} />}
              {active === "assistant" && (
                <Assistant key={actor + year} id={id} />
              )}
              {active === "farmer" && (
                <>
                  <Farmer
                    key={actor + year}
                    fields={ws.fields}
                    id={id}
                    refresh={refresh}
                  />
                  <section className="card">
                    <h2>{t("advisor")}</h2>
                    <Alerts alerts={ws.alerts} />
                  </section>
                </>
              )}
            </Suspense>
          )}
        </div>
      </main>
    </div>
  );
}
