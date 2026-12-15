import { useEffect,useState } from "react";
import { Api,ScriptDetail,label } from "./api";
import { Card,Feedback,Empty,useAction,useLoad } from "./ui";

export function SceneEditor({api,root,id,version,index,scene,reload}:{api:Api;root:string;id:number;version:number;index:number;scene:ScriptDetail["versions"][number]["content"]["scenes"][number];reload:()=>void}) {
  const [narration,setNarration]=useState(scene.narration),[visual,setVisual]=useState(scene.visual),[feedback,setFeedback]=useState("");
  const action=useAction();
  const edit=(mode:"edit"|"rewrite"|"remove")=>void action.run(async()=>{
    await api.json(root+"/short-scripts/"+id+"/scenes/"+index,"PATCH",{version,action:mode,narration,visual,feedback});reload();
  },"已建立新腳本版本");
  return <details>
    <summary>逐句編輯 / AI 重寫</summary>
    <label className="field"><span>旁白文字</span><textarea value={narration} onChange={e=>setNarration(e.target.value)} maxLength={800}/></label>
    <label className="field"><span>畫面</span><textarea value={visual} onChange={e=>setVisual(e.target.value)} maxLength={500}/></label>
    <label className="field"><span>AI 修改意見</span><textarea value={feedback} onChange={e=>setFeedback(e.target.value)} maxLength={1000}/></label>
    <div className="row wrap"><button className="secondary" disabled={action.busy||!narration.trim()||!visual.trim()} onClick={()=>edit("edit")}>儲存此幕</button><button className="secondary" disabled={action.busy} onClick={()=>edit("rewrite")}>AI 重寫此幕</button><button className="secondary" disabled={action.busy} onClick={()=>{if(window.confirm("移除此幕並保留歷史版本？"))edit("remove")}}>移除此幕</button></div>
    <Feedback {...action}/>
  </details>;
}
export function FlowReview({api,root,id,version}:{api:Api;root:string;id:number;version:number}){
  const [result,setResult]=useState<{coherent:boolean;suggestion:string}>();
  const action=useAction();
  return <div className="stack"><button className="secondary" disabled={action.busy} onClick={()=>void action.run(async()=>setResult(await api.json(root+"/short-scripts/"+id+"/flow-check","POST",{version})))}>AI 檢查腳本銜接</button>
    <Feedback {...action}/>{result&&<p>{result.coherent?"腳本銜接正常":"建議調整"}：{result.suggestion}</p>}</div>;
}
interface Generation {id:number;topic:string;status:string;script_id:number|null;error:string|null}
export function RecutPanel({api,root,scriptId,version,reload}:{api:Api;root:string;scriptId:number;version:number;reload:()=>void}){
  const consent=useLoad(signal=>api.json<{terms:string;terms_version:number;granted:boolean}>(root+"/media-consent","GET",undefined,signal),[api,root]);
  const action=useAction();
  return <details className="data-row"><summary>原課程影像自動剪輯</summary>
    <Feedback error={consent.error} busy={consent.loading}/>{consent.data&&<><p>{consent.data.terms}</p><p>目前授權：{consent.data.granted?"已授權":"尚未授權"}</p>
    <button className="secondary" disabled={action.busy} onClick={()=>{const granted=!consent.data!.granted;if(window.confirm(granted?"確認已取得原課程影像與原音的使用及發布授權？":"撤回將取消工作並下架原片剪輯成品，確定撤回？"))void action.run(async()=>{await api.json(root+"/media-consent","PUT",{terms_version:consent.data!.terms_version,granted});consent.reload();reload();},granted?"授權已記錄":"已撤回授權")}}>{consent.data.granted?"撤回授權":"確認授權"}</button>
    <button className="primary" disabled={!consent.data.granted||action.busy} onClick={()=>void action.run(async()=>{await api.json(root+"/short-scripts/"+scriptId+"/render","POST",{version,mode:"recut",consent:true,ai_disclosed:true});reload();},"已排入原片剪輯")}>自動剪輯原課程片段</button>
    <p className="muted">使用已核准腳本引用的完整教材片段，保留原音並加入直式畫面與字幕。</p></>}<Feedback {...action}/>
  </details>
}
export function GenerationQueue({api,root,topics,open,reload}:{api:Api;root:string;topics:{topic:string;count:number}[];open:(id:number)=>void;reload:()=>void}){
  const [topic,setTopic]=useState("");
  const jobs=useLoad(signal=>api.json<{items:Generation[]}>(root+"/short-generations","GET",undefined,signal),[api,root]);
  const action=useAction();
  const running=jobs.data?.items.some(x=>x.status==="pending"||x.status==="running");
  useEffect(()=>{if(!running)return;const timer=window.setInterval(jobs.reload,3000);return()=>clearInterval(timer)},[running,jobs.reload]);
  return <Card title="背景腳本生成">
    <p className="muted">最多五個背景工作，可取消尚未完成的生成。取消後舊結果不會覆蓋目前腳本。</p>
    <div className="row wrap"><select aria-label="背景生成主題" value={topic} onChange={e=>setTopic(e.target.value)}><option value="">選擇主題</option>{topics.map(t=><option key={t.topic}>{t.topic}</option>)}</select><button className="primary" disabled={!topic||action.busy} onClick={()=>void action.run(async()=>{await api.json(root+"/short-generations","POST",{topic});jobs.reload();},"已排入背景生成")}>背景生成</button></div>
    <Feedback busy={jobs.loading} error={jobs.error}/><Feedback {...action}/>
    {!jobs.data?.items.length&&<Empty>目前沒有背景工作</Empty>}
    {jobs.data?.items.map(job=><div className="row spread data-row" key={job.id}><div><b>{job.topic}</b><p>{label(job.status)} {job.error||""}</p></div>{["pending","running"].includes(job.status)?<button className="secondary" disabled={action.busy} onClick={()=>void action.run(async()=>{await api.json(root+"/short-generations/"+job.id+"/cancel","POST");jobs.reload();},"已取消")}>取消</button>:job.script_id?<button className="secondary" onClick={()=>{reload();open(job.script_id!)}}>查看腳本</button>:null}</div>)}
    <button className="link" onClick={()=>{jobs.reload();reload()}}>更新背景工作</button>
  </Card>;
}
