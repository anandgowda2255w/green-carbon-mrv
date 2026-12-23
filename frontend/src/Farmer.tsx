import { useState } from "react";
import { Mic, Camera, Droplets, Sun } from "lucide-react";
import { request, fmt, type Plot, type Identity } from "./api";
import { Action, Button, Status } from "./ui";
import { useLang } from "./i18n";
type Proposal = { field_id: string; action: "start" | "end"; day: string };
type Speech = {
  lang: string;
  processLocally?: boolean;
  start: () => void;
  onresult: ((e: { results: { transcript: string }[][] }) => void) | null;
  onerror: (() => void) | null;
};
export default function Farmer({
  fields,
  id,
  refresh,
}: {
  fields: Plot[];
  id: Identity;
  refresh: () => void;
}) {
  const { L, t } = useLang(),
    [selected, setSelected] = useState(fields[0]?.id),
    [day, setDay] = useState(
      new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Tokyo" }).format(
        new Date(),
      ),
    );
  const f = fields.find((f) => f.id === selected) || fields[0];
  const [text, setText] = useState(""),
    [proposal, setProposal] = useState<Proposal | null>(null),
    [msg, setMsg] = useState(""),
    [photo, setPhoto] = useState<File | null>(null);
  if (!f) return <p>{t("empty")}</p>;
  const save = async (action: string, day: string, field = f.id) => {
    await request(
      "/mrv/season/" + field + ":" + id.year + "/declaration",
      id.actor,
      { action, day },
    );
    refresh();
  };
  function listen() {
    const w = window as unknown as {
      SpeechRecognition?: new () => Speech;
      webkitSpeechRecognition?: new () => Speech;
    };
    const Rec = w.SpeechRecognition || w.webkitSpeechRecognition;
    const fallback = () =>
      setMsg(
        L(
          "端末内音声認識を利用できません。文章を入力してください。",
          "On-device speech is unavailable. Type your declaration below.",
        ),
      );
    if (!Rec) {
      fallback();
      return;
    }
    const rec = new Rec();
    if (!("processLocally" in rec)) {
      fallback();
      return;
    }
    rec.processLocally = true;
    rec.lang = "ja-JP";
    rec.onresult = (e) => {
      setText(e.results[0][0].transcript);
      setProposal(null);
    };
    rec.onerror = fallback;
    try {
      rec.start();
    } catch {
      fallback();
    }
  }
  return (
    <div className="farmer">
      <section className="card">
        <label>
          {L("担当圃場", "Your field")}
          <select
            value={f.id}
            onChange={(e) => {
              setSelected(e.target.value);
              setProposal(null);
            }}
          >
            {fields.map((x) => (
              <option key={x.id}>{x.id}</option>
            ))}
          </select>
        </label>
        <div className="section-head">
          <h2>{f.id}</h2>
          <Status value={f.status} />
        </div>
        <p>
          {fmt(f.estimate?.reduction_tco2e || 0)} t CO₂e · {f.area} ha
        </p>
        <label>
          {L("記録日", "Declaration date")}
          <input
            type="date"
            value={day}
            max={new Intl.DateTimeFormat("sv-SE", {
              timeZone: "Asia/Tokyo",
            }).format(new Date())}
            onChange={(e) => setDay(e.target.value)}
          />
        </label>
        <div className="split">
          <div>
            <Sun />
            <Action
              label={L("中干し開始", "Start drainage")}
              run={() => save("start", day)}
            />
          </div>
          <div>
            <Droplets />
            <Action
              label={L("中干し終了", "End drainage")}
              run={() => save("end", day)}
            />
          </div>
        </div>
        <p className="quiet">
          {L(
            "対象シーズンの日付を選んでください。開始を記録すると終了日は未記録に戻ります。訂正は1回までです。その後は集約者に連絡してください。",
            "Choose a date in the selected season. Recording a start opens a new drainage window. You can correct the dates once. After that, contact your coordinator.",
          )}
        </p>
      </section>
      <section className="card">
        <h2>
          <Mic size={18} /> {L("音声で申告", "Voice declaration")}
        </h2>
        <Button variant="outline" onClick={listen}>
          {L("日本語で話す", "Speak Japanese")}
        </Button>
        <p role="status">{msg}</p>
        <textarea
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setProposal(null);
          }}
          placeholder="昨日から3番の田んぼで中干しを始めた"
        />
        <Action
          label={L("内容を読み取る", "Preview interpretation")}
          run={async () =>
            setProposal(
              await request<Proposal>("/mrv/voice", id.actor, {
                text,
                year: id.year,
                project: id.project,
              }),
            )
          }
        />
        {proposal && (
          <div className="confirm">
            <b>{L("申告内容の確認", "Confirm declaration")}</b>
            <p>
              {proposal.field_id} · {proposal.day} ·{" "}
              {proposal.action === "start"
                ? L("開始", "Start")
                : L("終了", "End")}
            </p>
            <Action
              label={L("確認して保存", "Confirm and save")}
              run={async () => {
                await save(proposal.action, proposal.day, proposal.field_id);
                setProposal(null);
              }}
            />
          </div>
        )}
      </section>
      <section className="card">
        <h2>
          <Camera size={18} /> {L("写真の記録", "Photo evidence")}
        </h2>
        <input
          type="file"
          accept="image/jpeg,image/png"
          onChange={(e) => setPhoto(e.target.files?.[0] || null)}
        />
        {photo && (
          <Action
            label={L("写真を登録", "Upload photo")}
            run={async () => {
              const data = new FormData();
              data.append("file", photo);
              await request("/mrv/season/" + f.sid + "/photo", id.actor, data);
              refresh();
              setPhoto(null);
            }}
          />
        )}
      </section>
    </div>
  );
}
