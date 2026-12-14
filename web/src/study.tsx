import { useState } from "react";
import { ArrowRight, BookOpen, CheckCircle2, Clapperboard, Clock3, Compass, GraduationCap, Layers3, Lightbulb, Loader2, PlayCircle, Sparkles, X } from "lucide-react";
import { Api, Citation, Message, errorText, stamp } from "./api";
import { Artifact, ArtifactCanvas } from "./lab";
import { Media } from "./media";
import { useLoad } from "./ui";
import "./study.css";

type Explanation = { text: string; cited_ids: number[] };
type Story = { title: string; hook: string; scenes: { narration: string; visual: string; cited_ids: number[] }[] };
type Guide = { chapters: { title: string; takeaway: string; cited_ids: number[] }[] };
type Result<T> = { content: T; citations: Citation[] };
type Mode = "plain" | "exam" | "example" | "visual" | "short";
type Content = Explanation | Artifact | Story;
const modes = [
  { id: "plain", label: "白話解說", icon: Lightbulb },
  { id: "exam", label: "考前重點", icon: GraduationCap },
  { id: "example", label: "舉例理解", icon: BookOpen },
  { id: "visual", label: "互動動畫", icon: Layers3 },
  { id: "short", label: "短講腳本", icon: Clapperboard },
] as const;

function SourceLinks({items,choose}:{items:Citation[];choose:(c:Citation)=>void}){
  return <div className="study-source-links">{items.map(c=><button key={c.id} title={c.title} onClick={()=>choose(c)}><PlayCircle size={13}/>{stamp(c.start_ms)}–{stamp(c.end_ms)}</button>)}</div>;
}
function Visual({artifact}:{artifact:Artifact}){
  const [choice,setChoice]=useState<number|null>(null);
  return <div className="study-visual lab">
    <div className="lab-canvas"><div className="lab-canvas-top"><span><Layers3 size={15}/> INTERACTIVE LESSON</span><span><i/> {artifact.kind==="diagram"?"AI 圖解":"互動示例"}</span></div><ArtifactCanvas artifact={artifact}/></div>
    <div className="study-visual-quiz"><small>理解檢測</small><h4>{artifact.quiz.question}</h4>
      <div className="lab-answers">{artifact.quiz.options.map((option,i)=><button key={i} aria-pressed={choice===i} className={choice===i?(i===artifact.quiz.correct_index?"correct":"wrong"):""} onClick={()=>setChoice(i)}><span>{String.fromCharCode(65+i)}</span>{option}{choice===i&&i===artifact.quiz.correct_index&&<CheckCircle2 size={16}/>}</button>)}</div>
      {choice!==null&&<p role="status" className="study-quiz-feedback">{choice===artifact.quiz.correct_index?artifact.quiz.explanation:"再操作一次動畫，觀察每一步的變化。"}</p>}
    </div>
  </div>;
}

export function StudyTools({api,root,conversation,message,choose}:{api:Api;root:string;conversation:number;message:Message;choose:(c:Citation)=>void}){
  const [selected,setSelected]=useState<Mode|null>(null);
  const [results,setResults]=useState<Partial<Record<Mode,Result<Content>>>>({});
  const [busy,setBusy]=useState<Mode|null>(null);
  const [error,setError]=useState("");
  if(!["answered","partial"].includes(message.status)||!message.citations.length)return null;
  async function open(mode:Mode,retry=false){
    if(busy)return;
    if(selected===mode&&!retry){setSelected(null);return;}
    setSelected(mode);setError("");
    if(results[mode])return;
    setBusy(mode);
    try{
      const result=await api.json<Result<Content>>(root+"/conversations/"+conversation+"/messages/"+message.id+"/study/"+mode,"POST");
      setResults(old=>({...old,[mode]:result}));
    }catch(e){setError(errorText(e));}finally{setBusy(null);}
  }
  const result=selected?results[selected]:undefined;
  const active=modes.find(m=>m.id===selected);
  return <div className="study-tools">
    <div className="study-tools-label"><Sparkles size={15}/><span>延伸學習</span><small>依原始教材生成</small></div>
    <div className="study-actions">{modes.map(({id,label,icon:Icon})=><button type="button" key={id} aria-pressed={selected===id} disabled={!!busy} onClick={()=>void open(id)}><Icon size={15}/>{label}</button>)}</div>
    {selected&&<section className="study-artifact" aria-label={active?.label}>
      <header><span>{active&&<active.icon size={16}/>} {active?.label}</span><button type="button" aria-label="收起延伸教材" onClick={()=>setSelected(null)}><X size={17}/></button></header>
      {busy===selected&&<div className="study-wait" role="status"><Loader2 className="lab-spin" size={23}/><div><b>正在設計教材</b><p>生成內容並核對影片證據</p></div></div>}
      {error&&!busy&&<div className="study-error" role="alert">{error}<button type="button" onClick={()=>void open(selected,true)}>重新生成</button></div>}
      {result&&<div className="study-material">
        {selected==="visual"?<><h3>{(result.content as Artifact).title}</h3><p>{(result.content as Artifact).overview}</p><Visual key={message.id+":"+selected} artifact={result.content as Artifact}/><SourceLinks items={result.citations} choose={choose}/></>:
         selected==="short"?<><div className="study-story-intro"><Clapperboard size={24}/><div><h3>{(result.content as Story).title}</h3><p>{(result.content as Story).hook}</p></div></div>
           <div className="study-scenes">{(result.content as Story).scenes.map((scene,i)=><div key={i}><span>{String(i+1).padStart(2,"0")}</span><div><p>{scene.narration}</p><small>畫面：{scene.visual}</small><SourceLinks items={result.citations.filter(c=>scene.cited_ids.includes(c.id))} choose={choose}/></div></div>)}</div><small className="study-disclosure">個人複習腳本；正式短影片由教師生成及審核發布。</small></>:
           <><p className="study-explanation">{(result.content as Explanation).text}</p><SourceLinks items={result.citations.filter(c=>(result.content as Explanation).cited_ids.includes(c.id))} choose={choose}/></>}
      </div>}
    </section>}
  </div>;
}

type Context = { hotspots:{id:number;learners:number;questions:number;citation:Citation}[]; shorts:{id:number;title:string}[]; personal:Citation[] };
export function VideoStudy({api,path,root,choose,contextRevision}:{api:Api;path:string;root:string;choose:(c:Citation)=>void;contextRevision:number}){
  const context=useLoad(signal=>api.json<Context>(path+"/review-context","GET",undefined,signal),[api,path,contextRevision]);
  const [guide,setGuide]=useState<Result<Guide>|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState(""),[short,setShort]=useState<number|null>(null);
  async function generate(){
    if(busy)return;setBusy(true);setError("");
    try{setGuide(await api.json<Result<Guide>>(path+"/study-guide","POST"));}
    catch(e){setError(errorText(e));}finally{setBusy(false);}
  }
  return <section className="video-study">
    <div className="study-guide-head"><div><span><Compass size={15}/> AI STUDY MAP</span><h2>這部影片，這樣學。</h2><p>把長篇課程整理成可直接跳轉的複習路徑。</p></div><button className="study-primary" disabled={busy} onClick={()=>void generate()}>{busy?<Loader2 className="lab-spin" size={16}/>:<Sparkles size={16}/>} {guide?"重新取得":"生成影片導覽"}</button></div>
    {busy&&<div className="study-wait" role="status"><Loader2 className="lab-spin" size={20}/> 分析逐字稿重點與時間碼…</div>}
    {error&&<p className="study-error" role="alert">{error}</p>}
    {guide&&<div className="study-chapters">{guide.content.chapters.map((chapter,i)=><div className="study-chapter" key={i}><span>{String(i+1).padStart(2,"0")}</span><div><h3>{chapter.title}</h3><p>{chapter.takeaway}</p><SourceLinks items={guide.citations.filter(c=>chapter.cited_ids.includes(c.id))} choose={choose}/></div></div>)}<small>依逐字稿節選生成；點擊時間碼回到完整講解。</small></div>}
    {context.error&&<p className="study-error">{context.error}</p>}
    {!!context.data?.personal.length&&<div className="study-context"><h3><Clock3 size={16}/> 你曾問過的片段</h3><SourceLinks items={context.data.personal} choose={choose}/></div>}
    {!!context.data?.hotspots.length&&<div className="study-context"><h3><Lightbulb size={16}/> 本週大家關注的片段</h3>{context.data.hotspots.map(h=><button key={h.id} className="study-hotspot" onClick={()=>choose(h.citation)}><PlayCircle size={18}/><div><b>{stamp(h.citation.start_ms)} · {h.learners} 位同學提問</b><p>{h.citation.text}</p></div><ArrowRight size={15}/></button>)}</div>}
    {!!context.data?.shorts.length&&<div className="study-context"><h3><Clapperboard size={16}/> 相關教學短影音</h3>{context.data.shorts.map(s=><button key={s.id} className="study-hotspot" onClick={()=>setShort(short===s.id?null:s.id)}><PlayCircle size={18}/><b>{s.title}</b><ArrowRight size={15}/></button>)}{short!==null&&<Media key={short} api={api} path={root+"/short-assets/"+short+"/media"} vertical/>}</div>}
  </section>;
}
