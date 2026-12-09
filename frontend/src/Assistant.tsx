import { useState } from "react";
import { Send, BookOpen } from "lucide-react";
import { request, type Citation, type Identity } from "./api";
import { useLang } from "./i18n";
import { Action } from "./ui";
type Turn = {
  question: string;
  answer: string;
  tools: string[];
  citations: Citation[];
};
export default function Assistant({ id }: { id: Identity }) {
  const { L } = useLang(),
    [question, set] = useState(""),
    [turns, setTurns] = useState<Turn[]>([]);
  return (
    <section className="card chat">
      <h2>
        <BookOpen size={20} />{" "}
        {L("圃場データと資料への質問", "Ask about fields and documents")}
      </h2>
      {turns.map((r, i) => (
        <article key={i}>
          <b>{r.question}</b>
          <p className="answer">{r.answer}</p>
          <small>{r.tools.join(" · ")}</small>
          {r.citations.map((c, j) => (
            <details key={j}>
              <summary className="chip">
                {c.file} · p. {c.page}
              </summary>
              <p>{c.text}</p>
            </details>
          ))}
        </article>
      ))}
      <label>
        {L("質問", "Question")}
        <textarea
          value={question}
          onChange={(e) => set(e.target.value)}
          placeholder={L("今年の削減量は？", "What is the annual reduction?")}
        />
      </label>
      <div className="inline">
        <Send size={16} />
        <Action
          label={L("送信", "Send question")}
          run={async () => {
            if (!question.trim()) return;
            const r = await request<Omit<Turn, "question">>("/chat", id.actor, {
              question,
              year: id.year,
              project: id.project,
            });
            setTurns((old) => [...old, { question, ...r }]);
            set("");
          }}
        />
      </div>
    </section>
  );
}
