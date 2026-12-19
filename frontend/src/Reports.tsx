import RadarLab from "./RadarLab";
import { useState } from "react";
import { request, download, params, type Identity } from "./api";
import { useLang } from "./i18n";
import { Action } from "./ui";
export function ReportButtons({ id }: { id: Identity }) {
  return (
    <div className="inline">
      {["xlsx", "pdf"].map((ext) => (
        <Action
          key={ext}
          label={ext.toUpperCase()}
          run={() =>
            download(
              "/mrv/draft/" + ext + "?" + params(id),
              id.actor,
              "monitoring-" + id.year + "." + ext,
            )
          }
        />
      ))}
    </div>
  );
}
const columns = [
  "field_id",
  "farmer_name",
  "prefecture",
  "lat",
  "lon",
  "area_ha",
  "year",
  "season_start",
  "season_end",
  "drainage_start",
  "drainage_end",
  "past_drainage_days_y1",
  "past_drainage_days_y2",
];
export default function Reports({
  id,
  refresh,
}: {
  id: Identity;
  refresh: () => void;
}) {
  const { L } = useLang(),
    [file, setFile] = useState<File | null>(null),
    [errors, setErrors] = useState<
      { row: number; field: string; message: string }[]
    >([]),
    [count, saved] = useState<number | null>(null);
  const [form, set] = useState<Record<string, string>>({
    year: String(id.year),
  });
  async function upload(file: Blob) {
    const body = new FormData();
    body.append("file", file, "fields.csv");
    const r = await request<{ saved: number; errors: typeof errors }>(
      "/fields",
      id.actor,
      body,
    );
    setErrors(r.errors);
    saved(r.saved);
    refresh();
  }
  return (
    <>
      <section className="card">
        <h2>{L("モニタリング報告書（草案）", "Monitoring report draft")}</h2>
        <p>
          {id.project} · {id.year} · Draft, not an official submission
        </p>
        <ReportButtons id={id} />
        <ReviewPanel key={params(id)+id.actor} id={id}/>
      </section>
      <RadarLab />
      <section className="card">
        <h2>{L("圃場データの登録", "Field data import")}</h2>
        <p>
          {L(
            "CSVと入力フォームは imports プロジェクトに登録されます。",
            "CSV and form entries are stored in the imports project.",
          )}
        </p>
        <input
          type="file"
          accept=".csv"
          onChange={(e) => setFile(e.target.files?.[0] || null)}
        />
        {file && (
          <Action
            label={L("CSVを登録", "Import CSV")}
            run={() => upload(file)}
          />
        )}
        <details>
          <summary>{L("1筆を手入力", "Enter one field")}</summary>
          <div className="form-grid">
            {columns.map((k) => (
              <label key={k}>
                {k}
                <input
                  type={
                    k.endsWith("start") || k.endsWith("end") ? "date" : "text"
                  }
                  value={form[k] || ""}
                  onChange={(e) => set({ ...form, [k]: e.target.value })}
                />
              </label>
            ))}
          </div>
          <Action
            label={L("登録", "Register field")}
            run={() =>
              upload(
                new Blob([
                  columns.join(",") +
                    "\n" +
                    columns
                      .map(
                        (k) =>
                          '"' + (form[k] || "").replaceAll('"', '""') + '"',
                      )
                      .join(","),
                ]),
              )
            }
          />
        </details>
        {count !== null && (
          <p>
            {L("保存件数", "Saved records")}: {count}
          </p>
        )}
        {errors.map((e, i) => (
          <p key={i}>
            {e.row} · {e.field} · {e.message}
          </p>
        ))}
      </section>
      <section className="card">
        <h2>{L("全圃場の年間集計", "Annual calculation export")}</h2>
        <p>
          {L(
            "全プロジェクト合算。入力・結果・月次推計・定数を収録。",
            "Across projects, with annual inputs, results, allocations and assumptions.",
          )}
        </p>
        <div className="inline">
          {["xlsx", "pdf"].map((ext) => (
            <Action
              key={ext}
              label={ext.toUpperCase()}
              run={() =>
                download(
                  "/report." + ext + "?year=" + id.year,
                  id.actor,
                  "annual-" + id.year + "." + ext,
                )
              }
            />
          ))}
        </div>
      </section>
    </>
  );
}

type Review = {id:string;source:string;status:string;lines:string[];reviewer?:string};
function ReviewPanel({id}:{id:Identity}){
 const {L,i18n}=useLang();
 const [doc,update]=useState<Review>();
 async function act(path:string){
  const value=await request<Review>("/mrv/review"+path,id.actor,{});
  update(value);
 }
 return <div style={{marginTop:"1rem"}}>
 <Action label={L("根拠付き草案を作成","Prepare cited draft")} run={()=>act("?"+params(id)+"&language="+i18n.language)}/>
 {doc&&<>
 <p>{doc.source} · {doc.status} · {doc.reviewer}</p>
 <div style={{maxHeight:325,overflow:"auto",padding:14,background:"var(--wash)",overflowWrap:"anywhere"}}>{doc.lines.map((line,i)=><p key={i}>{line}</p>)}</div>
 {doc.status==="pending"&&<div className="inline">
 <Action label={L("草案を承認","Approve draft")} run={()=>act("/"+doc.id+"/approved")}/>
 <Action label={L("差し戻す","Reject draft")} run={()=>act("/"+doc.id+"/rejected")}/>
 </div>}
 {doc.status==="approved"&&<a download="reviewed-draft.txt" href={"data:text/plain;charset=utf-8,"+encodeURIComponent([...doc.lines,doc.id,doc.status+" · "+doc.reviewer].join("\n"))}>{L("確認済み草案を保存","Save reviewed draft")}</a>}
 </>}
 </div>
}
