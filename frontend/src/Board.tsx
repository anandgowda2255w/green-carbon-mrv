import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  request,
  params,
  statuses,
  type Audit,
  type Identity,
  type Job,
  type Workspace,
} from "./api";
import { useLang } from "./i18n";
import { Action, Status, Empty } from "./ui";
import { ReportButtons } from "./Reports";
export default function Board({
  ws,
  id,
  refresh,
  detail,
}: {
  ws: Workspace;
  id: Identity;
  refresh: () => void;
  detail: (s: string) => void;
}) {
  const { L, t } = useLang(),
    [filter, set] = useState("all"),
    [showAudit, audit] = useState(false);
  const q = useQuery({
    queryKey: ["audit", id],
    queryFn: () => request<Audit[]>("/mrv/audit?" + params(id), id.actor),
    enabled: showAudit,
  });
  return (
    <>
      <div className="card toolbar">
        <select value={filter} onChange={(e) => set(e.target.value)}>
          <option value="all">{t("all")}</option>
          {statuses.map((s) => (
            <option key={s} value={s}>
              {t(s)}
            </option>
          ))}
        </select>
        <Recheck id={id} refresh={refresh} />
        <ReportButtons id={id} />
      </div>
      <div className="board">
        {[
          "declared",
          "collected",
          "unconfirmed",
          "verified",
          "suspicious",
          "ineligible",
          "included",
        ].map((stage) => {
          const rows = ws.fields.filter(
            (f) =>
              f.stage === stage && (filter === "all" || f.status === filter),
          );
          return (
            <section key={stage}>
              <h3>
                {t(stage)} <small>{rows.length}</small>
              </h3>
              {rows.map((f) => (
                <article key={f.sid}>
                  <button onClick={() => detail(f.sid)}>
                    <b>{f.id}</b>
                  </button>
                  <Status value={f.status} />
                  <small>
                    {f.farmer} · {f.area} ha
                  </small>
                  {stage === "verified" && (
                    <Action
                      label={L("草案に追加", "Include in draft")}
                      run={() =>
                        request(
                          "/mrv/season/" + f.sid + "/include",
                          id.actor,
                          {},
                        )
                      }
                      done={refresh}
                    />
                  )}
                </article>
              ))}
            </section>
          );
        })}
      </div>
      <section className="card">
        <button onClick={() => audit(!showAudit)}>
          {t("audit")} {showAudit ? "−" : "+"}
        </button>
        {showAudit &&
          (q.isPending ? (
            <p>{t("loading")}</p>
          ) : q.isError ? (
            <p>{t("error")}</p>
          ) : q.data.length ? (
            q.data.map((a) => (
              <details key={a.id}>
                <summary>
                  {a.at.slice(0, 16)} · {a.actor} · {a.record}
                </summary>
                <pre>
                  {JSON.stringify(
                    { before: a.before, after: a.after },
                    null,
                    2,
                  )}
                </pre>
              </details>
            ))
          ) : (
            <Empty />
          ))}
      </section>
    </>
  );
}

/** Starts the background re-check and polls its progress once a second. */
export function Recheck({
  id,
  refresh,
}: {
  id: Identity;
  refresh: () => void;
}) {
  const { L } = useLang(),
    [job, setJob] = useState(""),
    refreshed = useRef("");
  const q = useQuery({
    queryKey: ["job", job],
    queryFn: () => request<Job>("/mrv/jobs/" + job, id.actor),
    enabled: !!job,
    refetchInterval: (query) =>
      query.state.data?.status === "finished" ? false : 1000,
  });
  const finished = q.data?.status === "finished";
  useEffect(() => {
    // Reload the board once per finished job.
    if (finished && refreshed.current !== job) {
      refreshed.current = job;
      refresh();
    }
  }, [finished, job, refresh]);
  const p = q.data;
  return (
    <span className="inline">
      <Action
        label={L("衛星データを一括再確認", "Recheck satellite evidence")}
        run={async () =>
          setJob(
            (
              await request<{ job: string }>(
                "/mrv/recheck?" + params(id),
                id.actor,
                {},
              )
            ).job,
          )
        }
      />
      {p && (
        <span className="progress">
          <progress
            aria-label={L("再確認の進捗", "Recheck progress")}
            value={p.done + p.failed}
            max={p.total || 1}
          />
          <small>
            {p.done + p.failed} / {p.total}
            {p.failed ? " · " + L("失敗", "failed") + " " + p.failed : ""}
          </small>
        </span>
      )}
    </span>
  );
}
