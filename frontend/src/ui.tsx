import { useState } from "react";
import { Button } from "./components/ui/button";
import { useLang } from "./i18n";
import { RequestError, type Alert } from "./api";
export { Button };
export function Status({ value }: { value: string }) {
  const { t } = useLang();
  return (
    <span className={"pill " + value}>
      <i />
      {t(value)}
    </span>
  );
}
export function Empty() {
  const { t } = useLang();
  return <p className="quiet">{t("empty")}</p>;
}
export function Action({
  label,
  run,
  done,
}: {
  label: string;
  run: () => Promise<unknown>;
  done?: () => void;
}) {
  const [state, set] = useState(""),
    [detail, explain] = useState(""),
    { L, t } = useLang();
  return (
    <span className="action">
      <Button
        disabled={state === "busy"}
        onClick={async () => {
          set("busy");
          try {
            await run();
            set("ok");
            done?.();
          } catch (e) {
            explain(e instanceof RequestError ? e.message : "");
            set("error");
          }
        }}
      >
        {state === "busy" ? t("loading") : label}
      </Button>
      <small role="status">
        {state === "error"
          ? detail || t("error")
          : state === "ok"
            ? L("完了", "Done")
            : ""}
      </small>
    </span>
  );
}
export function Alerts({
  alerts,
  ack,
}: {
  alerts: Alert[];
  ack?: (id: string) => Promise<unknown>;
}) {
  const { L } = useLang();
  return (
    <div>
      {!alerts.length && <Empty />}
      {alerts.map((a) => (
        <article className="notice" key={a.id}>
          <span className="notice-mark">!</span>
          <div>
            <b>{a.sid.split(":")[0]}</b>
            <p>{L(a.ja, a.en)}</p>
          </div>
          {ack && a.status === "open" ? (
            <Action
              label={L("確認済みにする", "Acknowledge")}
              run={() => ack(a.id)}
            />
          ) : (
            <small>
              {a.status === "open"
                ? L("未確認", "Open")
                : L("確認済み", "Acknowledged")}
            </small>
          )}
        </article>
      ))}
    </div>
  );
}
