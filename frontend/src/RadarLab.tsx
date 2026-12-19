import {useEffect,useState} from "react";
import {useLang} from "./i18n";
type Metric={precision:number;recall:number;f1:number;iou:number;regions:Record<string,Metric>};
type Lab={scene:string;models:Record<string,Metric>;series:[number,string,number,number][];time:{models:Record<string,{mae:number}>};shap:{features:string[];global_shap:number[];local:number[];shift:number[]};registry:{version:string}};
export default function RadarLab(){
 const {L}=useLang(),[data,set]=useState<Lab>(),[region,choose]=useState("All"),[failed,fail]=useState(false);
 useEffect(()=>{fetch("/benchmark.json").then(r=>r.json()).then(set).catch(()=>fail(true))},[]);
 if(!data)return <p>{failed?L("評価データなし","Benchmark unavailable"):"…"}</p>;
 const {shap,series}=data;
 return <section className="card radar">
 <small>SENTINEL-1 / SEN1FLOODS11 · v1.1 · {data.registry.version.slice(0,8)}</small>
 <h2>{L("衛星データによる水域判定","Satellite water detection")}</h2>
 <p>{L("実測ベンチマーク。日本の中干しを証明するものではありません。","Public benchmark. Japanese drainage remains unvalidated.")} · {data.scene}</p>
 <div className="chips">{["radar","labels","water"].map((name,i)=><figure key={name}><img src={"/"+name+".png"} alt={name}/><figcaption>{[L("VV 後方散乱","VV radar"),L("正解マスク","Human labels"),L("水域スコア","LightGBM score")][i]}</figcaption></figure>)}</div>
 <p>{L("緑＝水域、灰＝対象外。画像は固定です。","Teal indicates water, grey is excluded. Fixed example above.")}</p>
 <label>{L("評価地域","Metrics region")} <select value={region} onChange={e=>choose(e.target.value)}>{["All","Mekong","Sri-Lanka"].map(r=><option key={r}>{r}</option>)}</select></label>
 <div style={{overflowX:"auto"}}><table><thead><tr>{["Model","Precision","Recall","F1","IoU"].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{Object.entries(data.models).map(([name,m])=>{const r=region==="All"?m:m.regions[region];return <tr key={name}><td>{name}</td>{[r.precision,r.recall,r.f1,r.iou].map((v,i)=><td key={i}>{v.toFixed(3)}</td>)}</tr>})}</tbody></table></div>
 <details><summary>TreeSHAP · LightGBM</summary><p>{L("平均絶対寄与度、単一画素の寄与度（対数オッズ）、平均値の変化（標準偏差）","Mean absolute effects, one pixel’s signed effects (log odds), and standardized mean shifts")}</p>
 {shap.features.map((f,i)=><div className="effects" key={f}><span>{f}</span><meter min={0} max={Math.max(...shap.global_shap)} value={shap.global_shap[i]}/><span>{shap.global_shap[i].toFixed(2)} · {shap.local[i].toFixed(2)} · {shap.shift[i].toFixed(2)}σ</span></div>)}</details>
 <h3>{L("新潟のVV観測値","Niigata VV observations")} · 2024/05–09 · dB</h3>
 <svg viewBox="0 0 600 100" role="img" aria-label="RTC VV dB"><polyline stroke="#169c88" strokeWidth="3" fill="none" points={series.map((r,i)=>[12+i*48, -r[2]*4].join(",")).join(" ")}/>{series.map((r,i)=><circle key={r[1]} cx={12+i*48} cy={-r[2]*4} r="4" fill="currentColor"><title>{r[1]} · {r[2]} dB</title></circle>)}</svg>
 <p>MAE · {Object.entries(data.time.models).map(([k,v])=>k+" "+v.mae.toFixed(2)+" dB").join(" / ")}</p></section>
}
