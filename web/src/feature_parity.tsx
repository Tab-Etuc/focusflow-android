import { useState } from "react";
import { Api, Citation, Page, label } from "./api";
import { Card, Empty, Feedback, Field, Pager, Title, useAction, useLoad } from "./ui";

interface FAQ { question: string; answer: string; hit_count: number; citations: Citation[] }
interface Topic { question: string; count: number }
interface Segment extends Citation { count: number }
interface CourseStats {
  videos: number; segments: number; opened: number; completed: number; watched_ms: number;
  questions: number; top_questions: Topic[]; top_segments: Segment[];
}
interface Resource { id: number; title: string; url: string; keywords: string }

export function CourseInsights({api, root}: {api:Api; root:string}) {
  const stats = useLoad(signal => api.json<CourseStats>(root+"/learning-stats","GET",undefined,signal),[api,root]);
  const faqs = useLoad(signal => api.json<Page<FAQ>>(root+"/faqs","GET",undefined,signal),[api,root]);
  const resources = useLoad(signal => api.json<Page<Resource>>(root+"/learning-resources","GET",undefined,signal),[api,root]);
  const [title,setTitle]=useState(""),[url,setUrl]=useState(""),[keywords,setKeywords]=useState("");
  const action=useAction();
  return <>
    <Card title="課程學習統計">
      <Feedback busy={stats.loading} error={stats.error}/>
      {stats.data && <>
        <div className="parity-metrics">
          {([["影片",stats.data.videos],["AI 索引片段",stats.data.segments],["提問",stats.data.questions],["開啟紀錄",stats.data.opened],["完成觀看",stats.data.completed],["累計觀看分鐘",Math.round(stats.data.watched_ms/60000)]] as const).map(([name,value])=><div key={name}><small>{name}</small><strong>{value.toLocaleString("zh-TW")}</strong></div>)}
        </div>
        <h3>熱門提問</h3>
        {stats.data.top_questions.length ? stats.data.top_questions.map(item=><div className="row spread data-row" key={item.question}><span>{item.question}</span><b>{item.count} 次</b></div>):<Empty>尚無提問紀錄</Empty>}
        <h3>熱門教材片段</h3>
        {stats.data.top_segments.length ? stats.data.top_segments.map(item=><div className="data-row" key={item.id}><b>{item.title} · {Math.floor(item.start_ms/1000)} 秒 · {item.count} 次</b><p>{item.text}</p></div>):<Empty>尚無引用紀錄</Empty>}
      </>}
    </Card>
    <Card title="FAQ 常見問題">
      <Feedback busy={faqs.loading} error={faqs.error}/>
      {faqs.data?.items.length ? faqs.data.items.map(item=><details className="data-row" key={item.question}><summary>{item.question} · 快取命中 {item.hit_count} 次</summary><p>{item.answer}</p></details>):<Empty>尚無快取回答</Empty>}
      <button className="secondary" disabled={action.busy} onClick={()=>{if(window.confirm("清除此課程所有 FAQ 快取？"))void action.run(async()=>{await api.json(root+"/faq","DELETE");faqs.reload();},"FAQ 已清除")}}>清除 FAQ</button>
    </Card>
    <Card title="延伸學習資源">
      <p className="muted">維護已授權的公開教材，系統依問題關鍵字推薦，不會混入課程 AI 回答的來源。</p>
      <form className="stack" onSubmit={e=>{e.preventDefault();void action.run(async()=>{await api.json(root+"/learning-resources","POST",{title,url,keywords});setTitle("");setUrl("");setKeywords("");resources.reload();},"教材已加入")}}>
        <Field label="資源名稱" value={title} onChange={setTitle}/><Field label="公開 HTTPS 網址" value={url} onChange={setUrl} type="url"/><Field label="關鍵字（逗號分隔）" value={keywords} onChange={setKeywords}/>
        <button className="primary" disabled={action.busy}>新增資源</button>
      </form>
      <Feedback busy={resources.loading} error={resources.error}/>
      {resources.data?.items.map(item=><div className="data-row row spread" key={item.id}><div><a href={item.url} target="_blank" rel="noreferrer">{item.title}</a><p>{item.keywords}</p></div><button className="secondary" disabled={action.busy} onClick={()=>void action.run(async()=>{await api.json(root+"/learning-resources/"+item.id,"DELETE");resources.reload();})}>移除</button></div>)}
      <Feedback {...action}/>
    </Card>
  </>;
}
interface LibraryVideo { id:number;title:string;owner:string;source_kind:string;status:string;segment_count:number;course_names:string|null }
export function AdminVideoLibrary({api}:{api:Api}) {
  const [search,setSearch]=useState(""),[filter,setFilter]=useState(""),[revision,setRevision]=useState(0);
  const action=useAction();
  return <>
    <Title title="全站影片管理" subtitle="檢視教師、課程、處理狀態與 AI 索引"/>
    <Card><form className="row" onSubmit={e=>{e.preventDefault();setFilter(search)}}><Field label="搜尋影片" value={search} onChange={setSearch} required={false}/><button className="primary">搜尋</button></form><Feedback {...action}/></Card>
    <Card title="影片清單">
      <Pager<LibraryVideo> key={filter+":"+revision} api={api} path={"/admin/video-library?search="+encodeURIComponent(filter)} render={items=>items.map(v=><div className="data-row row spread" key={v.id}>
        <div><strong>{v.title}</strong><p>{v.owner} · {v.course_names||"未掛載課程"} · {label(v.status)} · {v.segment_count} 個片段</p></div>
        <button className="secondary" disabled={action.busy||v.status==="processing"} onClick={()=>{if(window.confirm("永久刪除影片與相關索引？"))void action.run(async()=>{await api.json("/admin/video-library/"+v.id,"DELETE");setRevision(x=>x+1);},"影片已刪除")}}>刪除</button>
      </div>)}/>
    </Card>
  </>;
}
interface Stats {
  questions:number;line_questions:number;web_questions:number;answered:number;failed:number;unique_opened:number;completed:number;watched_ms:number;
  events:{event:string;count:number}[];
  ai_usage:{provider:string;model:string;calls:number;reported_calls:number;prompt_tokens:number|null;completion_tokens:number|null;estimated_usd?:number|null}[];
}
export function AdminInsights({api}:{api:Api}) {
  const [days,setDays]=useState(30);
  const stats=useLoad(signal=>api.json<Stats>("/admin/learning-stats?days="+days,"GET",undefined,signal),[api,days]);
  const integrations=useLoad(signal=>api.json<{services:Record<string,boolean>}>("/admin/integrations","GET",undefined,signal),[api]);
  const d=stats.data;
  const probe=useAction();
  return <>
    <Title title="使用統計與整合設定" subtitle="依實際資料統計，不以假資料補足"/>
    <Card title="學習活動" side={<select aria-label="統計期間" value={days} onChange={e=>setDays(Number(e.target.value))}><option value={7}>近 7 天</option><option value={30}>近 30 天</option><option value={90}>近 90 天</option></select>}>
      <Feedback busy={stats.loading} error={stats.error}/>
      {d&&<><div className="parity-metrics">{([["總提問",d.questions],["網頁提問",d.web_questions],["LINE 提問",d.line_questions],["有回答",d.answered],["失敗",d.failed],["近期開啟影片紀錄",d.unique_opened],["其中完成觀看",d.completed],["累計觀看分鐘（上述紀錄）",Math.round(d.watched_ms/60000)]] as const).map(([name,value])=><div key={name}><small>{name}</small><strong>{value.toLocaleString("zh-TW")}</strong></div>)}</div>
      <h3>事件分類</h3>{d.events.map(item=><div className="row spread data-row" key={item.event}><span>{item.event}</span><b>{item.count}</b></div>)}</>}
    </Card>
    <Card title="AI 模型用量"><p className="muted">僅累計供應商實際回報的 Token；未回傳用量的呼叫會另列。地端模型沒有預設費率。</p>
      {!d?.ai_usage.length?<Empty>尚無模型用量紀錄</Empty>:d.ai_usage.map(item=><div className="data-row" key={item.provider+":"+item.model}><b>{item.model} · {item.provider}</b><p>成功回應 {item.calls} 次 · 已知輸入 {item.prompt_tokens??"未回報"} · 已知輸出 {item.completion_tokens??"未回報"} Token · 有用量資料 {item.reported_calls} 次 · 估計費用 {item.estimated_usd==null?"未設定費率":"US$ "+item.estimated_usd.toFixed(4)}</p></div>)}
    </Card>
    <Card title="外部服務"><Feedback busy={integrations.loading} error={integrations.error}/>
      {Object.entries(integrations.data?.services??{}).map(([name,ready])=><div className="data-row row spread" key={name}><b>{name}</b><span className="tag">{ready?"已設定":"API 尚未配置"}</span>{["LLM","Embedding","多模態 Embedding"].includes(name)&&<button className="secondary" disabled={!ready||probe.busy} onClick={()=>void probe.run(async()=>{await api.json("/admin/integrations/test/"+({"LLM":"llm","Embedding":"embedding","多模態 Embedding":"multimodal"}[name]),"POST");},"連線測試成功")}>測試連線</button>}</div>)}
      <Feedback {...probe}/>
      <p className="muted">使用正式服務帳號的私有環境設定檔配置憑證，金鑰不會出現在頁面或 API 回應中。</p>
    </Card>
    <YoutubeOperations api={api}/>
  </>;
}
interface YoutubeJob {id:number;title:string;status:string;error:string|null;youtube_id:string|null}
function YoutubeOperations({api}:{api:Api}) {
  const jobs=useLoad(signal=>api.json<{configured:boolean;lectures:YoutubeJob[];shorts:YoutubeJob[];queued:YoutubeJob[];cleanup:{youtube_id:string;attempted_at:number}[]}>("/admin/youtube-jobs","GET",undefined,signal),[api]);
  const action=useAction();
  const [checks,setChecks]=useState<Record<string,string>>({});
  return <Card title="YouTube 任務及異常復原">
    <Feedback busy={jobs.loading} error={jobs.error}/>{jobs.data&&!jobs.data.configured&&<p className="muted">API 尚未配置</p>}
    <p className="muted">上傳結果不明時保留紀錄，避免重複發布；可確認已知影片的播放狀態及重排隱私清理。</p>
    {jobs.data&&[["課程影片",jobs.data.lectures],["短影音",jobs.data.shorts],["等待上傳",jobs.data.queued]].map(([name,items])=><div key={name as string}><h3>{name as string}</h3>{!(items as YoutubeJob[]).length&&<Empty>尚無紀錄</Empty>}{(items as YoutubeJob[]).map(item=><div className="data-row row spread" key={item.id}><div><b>{item.title}</b><p>{item.status} {item.error||""} {checks[item.youtube_id||""]||""}</p></div>{item.youtube_id&&<button className="secondary" disabled={!jobs.data?.configured||action.busy} onClick={()=>void action.run(async()=>{const response=await api.json<{playable:boolean}>("/admin/youtube-jobs/check","POST",{youtube_id:item.youtube_id});setChecks(old=>({...old,[item.youtube_id!]:response.playable?"可播放":"不可播放"}));})}>檢查播放</button>}</div>)}</div>)}
    <h3>隱私清理佇列</h3>{jobs.data?.cleanup.length===0&&<Empty>尚無待清理影片</Empty>}{jobs.data?.cleanup.map(item=><div className="data-row row spread" key={item.youtube_id}><b>{item.youtube_id}</b><button className="secondary" disabled={!jobs.data?.configured||action.busy} onClick={()=>void action.run(async()=>{await api.json("/admin/youtube-jobs/retry-cleanup","POST",{youtube_id:item.youtube_id});jobs.reload();},"已重新排程")}>重新排程</button></div>)}
    <button className="link" onClick={jobs.reload}>更新任務</button><Feedback {...action}/>
  </Card>;
}
export function ExtendedResources({api,root,question}:{api:Api;root:string;question:string}) {
  const [items,setItems]=useState<{title:string;url:string}[]>();
  const [configured,setConfigured]=useState(true);
  const action=useAction();
  return <div className="stack">
    <button className="link" disabled={action.busy} onClick={()=>void action.run(async()=>{const response=await api.json<{items:{title:string;url:string}[];configured:boolean}>(root+"/extended-resources","POST",{question});setItems(response.items);setConfigured(response.configured);})}>查找延伸教材</button>
    <Feedback {...action}/>
    {items&&(!configured?<p className="muted">此課程尚未設定延伸資源</p>:items.length?items.map(item=><a href={item.url} key={item.url} target="_blank" rel="noreferrer">{item.title} ↗</a>):<small className="muted">目前沒有符合的延伸教材</small>)}
  </div>;
}

export function MultimodalIndex({api,path}:{api:Api;path:string}) {
  const status=useLoad(signal=>api.json<{configured:boolean;status:string;vectors:number;error?:string}>(path+"/multimodal","GET",undefined,signal),[api,path]);
  const [consent,setConsent]=useState(false);
  const action=useAction();
  return <details><summary>影像／音訊語意索引</summary><div className="stack">
    <Feedback busy={status.loading} error={status.error}/>
    <p>{status.data?.configured?"狀態："+status.data.status+" · "+status.data.vectors+" 個向量":status.data?"API 尚未配置":"讀取設定中"}</p>
    {status.data?.error&&<p className="muted">{status.data.error}</p>}
    <label className="check"><input type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)}/>同意將授權教材的取樣影像與音訊送至外部 Embedding API</label>
    <button className="secondary" disabled={!consent||!status.data?.configured||action.busy||["pending","running"].includes(status.data?.status||"")} onClick={()=>void action.run(async()=>{await api.json(path+"/multimodal","POST",{consent:true});status.reload();},"已排入索引工作")}>建立多模態索引</button>
    {status.data&&(status.data.status!=="not_indexed"||status.data.vectors>0)&&<button className="secondary" disabled={action.busy} onClick={()=>{if(window.confirm("取消索引工作並刪除本機多模態索引？"))void action.run(async()=>{await api.json(path+"/multimodal","DELETE");setConsent(false);status.reload();},"已移除多模態索引")}}>取消並移除索引</button>}
    <button className="link" onClick={status.reload}>更新狀態</button><Feedback {...action}/>
  </div></details>;
}
export function MultimodalSearch({api,root,choose}:{api:Api;root:string;choose:(c:Citation)=>void}) {
  const status=useLoad(signal=>api.json<{configured:boolean;vectors:number}>(root+"/multimodal-status","GET",undefined,signal),[api,root]);
  const [question,setQuestion]=useState("");
  const [items,setItems]=useState<(Citation&{modality:string;score:number})[]>();
  const action=useAction();
  return <Card title="影像／音訊語意搜尋"><Feedback busy={status.loading} error={status.error}/>
    {status.data&&!status.data.configured?<p className="muted">API 尚未配置</p>:status.data?.vectors===0?<Empty>教師尚未建立多模態索引</Empty>:null}
    <form className="stack" onSubmit={e=>{e.preventDefault();void action.run(async()=>{setItems((await api.json<{items:(Citation&{modality:string;score:number})[]}>(root+"/multimodal-search","POST",{question})).items);})}}>
      <Field label="描述想尋找的畫面或聲音" value={question} onChange={setQuestion}/>
      <button className="secondary" disabled={!status.data?.configured||!status.data.vectors||!question.trim()||action.busy}>搜尋教材片段</button>
    </form><Feedback {...action}/>
    {items?.length===0&&<Empty>沒有可搜尋的片段</Empty>}
    {items?.map(item=><button className="list-button" key={item.id} onClick={()=>choose(item)}><b>{item.title}</b><p>{item.modality==="audio"?"音訊":"影像"} · {Math.floor(item.start_ms/1000)} 秒 · {item.text}</p></button>)}
  </Card>;
}
