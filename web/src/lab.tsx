import { useEffect, useId, useMemo, useState } from "react";
import { ArrowRight, ArrowUpRight, Box, CheckCircle2, ChevronLeft, ChevronRight, CircleHelp, FlaskConical, Layers3, Loader2, Play, Pause, RotateCcw, Search, Sparkles, Workflow } from "lucide-react";
import { Api, Course, errorText } from "./api";
import { SqlLab } from "./sql-lab";
import { Feedback, useLoad } from "./ui";
import "./lab.css";

type Kind = "hanoi" | "sorting" | "binary_search" | "sql_join" | "diagram";
type Node = { id: string; label: string; detail: string; x: number; y: number; tone: "mint" | "blue" | "violet" | "amber" };
type Frame = { title: string; explanation: string; nodes: Node[]; edges: { source: string; target: string }[] };
export type Artifact = { kind: Kind; title: string; overview: string; frames: Frame[]; quiz: { question: string; options: string[]; correct_index: number; explanation: string } };

const presets: Artifact[] = [
  { kind: "hanoi", title: "河內塔 · 遞迴的藝術", overview: "從三根柱子與大小不同的圓盤，探索遞迴如何將複雜問題拆解成相同的子問題。", frames: [], quiz: { question: "四個圓盤最少需要移動幾次？", options: ["8 次", "15 次", "16 次"], correct_index: 1, explanation: "最少移動次數 T(n) = 2T(n−1)+1 = 2ⁿ−1，因此四個圓盤需 15 次。" } },
  { kind: "sorting", title: "氣泡排序 · 交換的節奏", overview: "觀察相鄰元素如何比較與交換，較大的數值在每一輪逐漸移向陣列尾端。", frames: [], quiz: { question: "氣泡排序每次比較哪兩個元素？", options: ["相鄰元素", "首尾元素", "任意兩個元素"], correct_index: 0, explanation: "氣泡排序依序比較相鄰元素，若順序錯誤便交換。" } },
  { kind: "binary_search", title: "二分搜尋 · 每次減半", overview: "在已排序的陣列中，每一步比較中間元素，縮小搜尋範圍，直到找到目標。", frames: [], quiz: { question: "二分搜尋的主要前提是什麼？", options: ["元素全部相同", "陣列已排序", "陣列長度為偶數"], correct_index: 1, explanation: "只有在有序資料中，才能依中間值安全地排除半個搜尋區間。" } },
  { kind: "sql_join", title: "SQL JOIN · 關聯資料", overview: "切換 INNER JOIN 與 LEFT JOIN，觀察沒有配對的資料列如何影響結果。", frames: [], quiz: { question: "LEFT JOIN 遇到右表沒有配對時會如何處理？", options: ["保留左表，右欄為 NULL", "刪除左表該列", "自動新增右表資料"], correct_index: 0, explanation: "LEFT JOIN 保留左表所有資料列，沒有配對的右表欄位為 NULL。" } },
];
const icons = { hanoi: Layers3, sorting: Workflow, binary_search: Search, sql_join: Workflow, diagram: Box };
const colors = ["#36d4ba", "#61a5fa", "#a78bfa", "#f4b864", "#f472a8", "#8bd66d", "#7cd3ed"];
const toneColors = { mint: "#36d4ba", blue: "#75b5ff", violet: "#b5a0ff", amber: "#ffd081" };

function Transport({ step, total, setStep, playing, setPlaying, speed, setSpeed, reset }: { step: number; total: number; setStep: (n: number) => void; playing: boolean; setPlaying: (v: boolean) => void; speed: number; setSpeed: (n: number) => void; reset: () => void }) {
  return <div className="lab-transport">
    <div className="lab-transport-row">
      <button type="button" className="lab-icon-button" aria-label="重新開始實驗" onClick={reset}><RotateCcw size={17}/></button>
      <button type="button" className="lab-icon-button" aria-label="上一步" disabled={step === 0} onClick={() => { setPlaying(false); setStep(step - 1); }}><ChevronLeft size={19}/></button>
      <button type="button" className="lab-play" aria-label={playing ? "暫停動畫" : "播放動畫"} onClick={() => { if (step >= total) setStep(0); setPlaying(!playing); }}>{playing ? <Pause size={19}/> : <Play size={19} fill="currentColor"/>}</button>
      <button type="button" className="lab-icon-button" aria-label="下一步" disabled={step === total} onClick={() => { setPlaying(false); setStep(step + 1); }}><ChevronRight size={19}/></button>
      <span className="lab-counter">{step} <small>/ {total}</small></span>
      <select aria-label="動畫速度" value={speed} onChange={e => setSpeed(Number(e.target.value))}><option value={0.5}>0.5×</option><option value={1}>1×</option><option value={2}>2×</option></select>
    </div>
    <input aria-label="動畫進度" type="range" min={0} max={total} value={step} onChange={e => { setPlaying(false); setStep(Number(e.target.value)); }}/>
  </div>;
}
function usePlayback(total: number) {
  const [step, setStep] = useState(0), [playing, setPlaying] = useState(false), [speed, setSpeed] = useState(1);
  useEffect(() => {
    if (!playing) return;
    if (step >= total) { setPlaying(false); return; }
    const timer = window.setTimeout(() => setStep(s => Math.min(total, s + 1)), 850 / speed);
    return () => window.clearTimeout(timer);
  }, [step, total, speed, playing]);
  function reset() { setPlaying(false); setStep(0); }
  return { step, total, setStep, playing, setPlaying, speed, setSpeed, reset };
}

type Move = [number, number];
function hanoiMoves(n: number, from = 0, to = 2, aux = 1): Move[] {
  if (n === 0) return [];
  return [...hanoiMoves(n - 1, from, aux, to), [from, to], ...hanoiMoves(n - 1, aux, to, from)];
}
function initialPegs(n: number): number[][] { return [Array.from({length:n}, (_, i) => n - i), [], []]; }
function applyMove(pegs: number[][], from: number, to: number): number[][] | null {
  if (from === to || !pegs[from].length) return null;
  const disk = pegs[from].at(-1)!;
  if (pegs[to].length && pegs[to].at(-1)! < disk) return null;
  const next = pegs.map(p => [...p]); next[from].pop(); next[to].push(disk); return next;
}
function Hanoi() {
  const [n, setN] = useState(4), [manual, setManual] = useState(false), [pegs, setPegs] = useState(initialPegs(4)), [source, setSource] = useState<number | null>(null), [attempts, setAttempts] = useState(0), [notice, setNotice] = useState("");
  const moves = useMemo(() => hanoiMoves(n), [n]);
  const playback = usePlayback(moves.length);
  const { step, reset, setPlaying } = playback;
  const shown = useMemo(() => {
    let board = initialPegs(n);
    for (const [from, to] of moves.slice(0, step)) board = applyMove(board, from, to)!;
    return board;
  }, [n, moves, step]);
  const board = manual ? pegs : shown;
  const won = board[2].length === n;
  const lastMove = step ? moves[step - 1] : undefined;
  const pegX = [100, 300, 500];
  function clearManual(count = n) { setPegs(initialPegs(count)); setSource(null); setAttempts(0); setNotice(""); }
  function changeCount(count: number) { reset(); setN(count); clearManual(count); }
  function choosePeg(to: number) {
    if (!manual || won) return;
    if (source === null) { if (pegs[to].length) { setSource(to); setNotice("再選擇目標柱。"); } return; }
    if (source === to) { setSource(null); setNotice(""); return; }
    const next = applyMove(pegs, source, to);
    if (!next) { setNotice("大圓盤不能放在小圓盤上。"); return; }
    setPegs(next); setAttempts(a => a + 1); setSource(null); setNotice("");
  }
  return <>
    <div className="lab-board-head"><div><span className="lab-kicker">RECURSION SIMULATOR</span><h3>將所有圓盤移到 C 柱</h3></div><div className="lab-toggle"><button aria-pressed={!manual} onClick={() => {setManual(false); reset();}}>動畫</button><button aria-pressed={manual} onClick={() => {setPlaying(false); clearManual(); setManual(true);}}>挑戰</button></div></div>
    <div className="lab-metrics"><span>圓盤 <b>{n}</b></span><span>最少步數 <b>{moves.length}</b></span><span>已移動 <b>{manual ? attempts : step}</b></span></div>
    <svg className="lab-hanoi-svg" viewBox="0 0 600 260" role="img" aria-label="河內塔動畫">
      {pegX.map((x,i) => <g key={i}><rect x={x-78} y={36} width={156} height={190} rx={15} fill={source===i ? "#275d58" : "#ffffff08"} stroke={source===i ? "#36d4ba" : "#ffffff13"}/><rect x={x-4} y={56} width={8} height={142} rx={4} fill="#627385"/><rect x={x-77} y={198} width={154} height={7} rx={3.5} fill="#526474"/><text x={x} y={246} textAnchor="middle" fill="#a9b9cc" fontSize="15" fontWeight="700">{"ABC"[i]}</text></g>)}
      {Array.from({length:n},(_,i)=>i+1).map(disk=>{
        const peg=board.findIndex(p=>p.includes(disk)), level=board[peg].indexOf(disk), w=37+disk*15;
        return <g key={disk} className="lab-disk" style={{transform:`translate(${pegX[peg]}px,${188-level*20}px)`}}><rect x={-w/2} y={-17} width={w} height={17} rx={7} fill={colors[disk-1]}/><rect x={-w/2+4} y={-15} width={w-8} height={3} rx={1.5} fill="#ffffff55"/><text x="0" y="-5" textAnchor="middle" fill="#112333" fontSize="11" fontWeight="800">{disk}</text></g>;
      })}
    </svg>
    {manual && <div className="lab-peg-controls">{pegX.map((_,i)=><button key={i} aria-pressed={source===i} aria-label={`選擇 ${"ABC"[i]} 柱`} disabled={won} onClick={()=>choosePeg(i)}>{"ABC"[i]} 柱</button>)}</div>}
    <div className="lab-explain" role="status">{won ? "完成！所有圓盤都移到 C 柱。" : manual ? notice || "選擇一根柱子，再選擇目標柱。" : lastMove ? `第 ${step} 步：將最上方圓盤從 ${"ABC"[lastMove[0]]} 移至 ${"ABC"[lastMove[1]]}。` : "準備開始：大盤在下，小盤在上。"}</div>
    {manual ? <button className="lab-light-button" onClick={()=>clearManual()}><RotateCcw size={15}/>重置挑戰</button> : <Transport {...playback}/>}
    <label className="lab-slider">圓盤數量 <input type="range" min={2} max={7} value={n} onChange={e=>changeCount(Number(e.target.value))}/><b>{n}</b></label>
  </>;
}

type SortFrame = { values: number[]; active: number[]; sorted: number; text: string };
function sortFrames(input: number[]): SortFrame[] {
  const arr=[...input], frames: SortFrame[]=[{values:[...arr], active:[], sorted:0, text:"先觀察尚未排序的陣列。"}];
  for (let end=arr.length-1;end>0;end--) {
    for(let i=0;i<end;i++){
      frames.push({values:[...arr],active:[i,i+1],sorted:arr.length-1-end,text:`比較 ${arr[i]} 與 ${arr[i+1]}。`});
      if(arr[i]>arr[i+1]){
        [arr[i],arr[i+1]]=[arr[i+1],arr[i]];
        frames.push({values:[...arr],active:[i,i+1],sorted:arr.length-1-end,text:"左側較大，交換這兩個元素。"});
      }
    }
    frames.push({values:[...arr],active:[],sorted:arr.length-end,text:"本輪最大值已移至正確位置。"});
  }
  frames.push({values:[...arr],active:[],sorted:arr.length,text:"所有元素都已排序。"});return frames;
}
function shuffleValues(values: number[]): number[] {
  const shuffled = [...values];
  for (let i = shuffled.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [shuffled[i], shuffled[j]] = [shuffled[j], shuffled[i]];
  }
  // Ensure the button produces a different arrangement even if the shuffle
  // returns the original permutation.
  if (shuffled.every((value, i) => value === values[i])) {
    [shuffled[0], shuffled[1]] = [shuffled[1], shuffled[0]];
  }
  return shuffled;
}

function Sorting() {
  const [values,setValues]=useState([64,22,85,38,51,14]);
  const frames=useMemo(()=>sortFrames(values),[values]);
  const playback=usePlayback(frames.length-1), frame=frames[playback.step];
  return <>
    <div className="lab-board-head"><div><span className="lab-kicker">ALGORITHM SIMULATOR</span><h3>相鄰比較，逐輪交換</h3></div><button className="lab-light-button" onClick={()=>{playback.reset();setValues(shuffleValues);}}>重新排列</button></div>
    <div className="lab-metrics"><span>元素 <b>{values.length}</b></span><span>已定位 <b>{frame.sorted}</b></span></div>
    <div className="lab-bars" role="img" aria-label="排序動畫">{frame.values.map((v,i)=><div className={"lab-bar"+(frame.active.includes(i)?" comparing":i>=frame.values.length-frame.sorted?" sorted":"")} key={v} style={{left:`${i*100/frame.values.length+2}%`,width:`${100/frame.values.length-4}%`,height:`${v}%`}}><b>{v}</b></div>)}</div>
    <div className="lab-explain" role="status">{frame.text}</div><Transport {...playback}/>
  </>;
}

const searchValues=[3,8,12,19,25,31,42,56,73,89];
function searchFrames(target:number){
  let l=0,r=searchValues.length-1;
  const frames=[{l,r,mid:-1,text:"從完整的已排序陣列開始。"}];
  while(l<=r){
    const mid=Math.floor((l+r)/2), val=searchValues[mid];
    frames.push({l,r,mid,text:`檢查中點 ${val}：${val===target?"找到目標。":val<target?"目標較大，保留右半邊。":"目標較小，保留左半邊。"}`});
    if(val===target)return frames;
    if(val<target)l=mid+1;else r=mid-1;
  }
  frames.push({l,r,mid:-1,text:"搜尋範圍已空，陣列中沒有目標。"});return frames;
}
function BinarySearch(){
  const [target,setTarget]=useState(42),frames=useMemo(()=>searchFrames(target),[target]),playback=usePlayback(frames.length-1),frame=frames[playback.step];
  return <>
    <div className="lab-board-head"><div><span className="lab-kicker">SEARCH SIMULATOR</span><h3>每次排除一半候選</h3></div><label className="lab-target">目標 <select value={target} onChange={e=>{playback.reset();setTarget(Number(e.target.value));}}>{[...searchValues,50].sort((a,b)=>a-b).map(v=><option key={v}>{v}</option>)}</select></label></div>
    <div className="lab-metrics"><span>目標 <b>{target}</b></span><span>候選 <b>{Math.max(0,frame.r-frame.l+1)}</b></span></div>
    <div className="lab-search-array" role="img" aria-label="二分搜尋動畫">{searchValues.map((v,i)=><div key={v} className={i===frame.mid?"mid":i<frame.l||i>frame.r?"excluded":""}><small>{i}</small><b>{v}</b></div>)}</div>
    <div className="lab-explain" role="status">{frame.text}</div><Transport {...playback}/>
  </>;
}

function Diagram({frames}:{frames:Frame[]}){
  const playback=usePlayback(frames.length-1),frame=frames[playback.step], [selected,setSelected]=useState<string|null>(null), marker=useId();
  const node=frame.nodes.find(n=>n.id===selected);
  return <>
    <div className="lab-board-head"><div><span className="lab-kicker">AI GENERATED · VISUAL LESSON</span><h3>{frame.title}</h3></div><span className="lab-step-chip">場景 {playback.step+1} / {frames.length}</span></div>
    <div className="lab-diagram">
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><defs><marker id={marker} markerWidth="5" markerHeight="5" refX="4" refY="2.5" orient="auto"><path d="M0 0 L5 2.5 L0 5z" fill="#7898b4"/></marker></defs>{frame.edges.map(e=>{
        const a=frame.nodes.find(n=>n.id===e.source)!,b=frame.nodes.find(n=>n.id===e.target)!;
        const dx=b.x-a.x,dy=b.y-a.y,scale=1/Math.max(Math.abs(dx)/13,Math.abs(dy)/10);
        return <line key={e.source+":"+e.target} x1={a.x+dx*scale} y1={a.y+dy*scale} x2={b.x-dx*scale} y2={b.y-dy*scale} stroke="#7898b4" strokeWidth=".5" markerEnd={`url(#${marker})`}/>;
      })}</svg>
      {frame.nodes.map(n=><button key={n.id} className="lab-node" aria-pressed={selected===n.id} style={{left:n.x+"%",top:n.y+"%",borderColor:toneColors[n.tone],color:toneColors[n.tone]}} onClick={()=>setSelected(n.id)}>{n.label}</button>)}
    </div>
    <div className="lab-explain" role="status">{node ? <><b>{node.label}：</b>{node.detail}</> : frame.explanation}</div><Transport {...playback}/>
  </>;
}

export function ArtifactCanvas({ artifact }: { artifact: Artifact }) {
  if (artifact.kind === "hanoi") return <Hanoi/>;
  if (artifact.kind === "sorting") return <Sorting/>;
  if (artifact.kind === "binary_search") return <BinarySearch/>;
  if (artifact.kind === "sql_join") return <SqlLab embedded/>;
  return <Diagram frames={artifact.frames}/>;
}

type LabProfile = { scope: "sql" | "course"; presets: Kind[]; topics: string[] };

export function InteractiveLab({ api, course }: { api: Api; course: Course }) {
  const profile = useLoad(
    signal => api.json<LabProfile>("/lab/courses/" + course.id, "GET", undefined, signal),
    [api, course.id, course.revision],
  );
  if (profile.loading) return <Feedback busy/>;
  if (!profile.data) return <div className="stack"><Feedback error={profile.error}/><button className="secondary" onClick={profile.reload}>重新載入實驗室</button></div>;
  return profile.data.scope === "sql" ? <SqlLab/> :
    <CourseLab key={course.id + ":" + course.revision} api={api} course={course} profile={profile.data}/>;
}

function CourseLab({ api, course, profile }: { api: Api; course: Course; profile: LabProfile }) {
  const available = presets.filter(p => profile.presets.includes(p.kind));
  const [artifact, setArtifact] = useState<Artifact | null>(() => available[0] ?? null);
  const [topic, setTopic] = useState(profile.topics[0] ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [choice, setChoice] = useState<number | null>(null);
  const [revision, setRevision] = useState(0);
  const [generated, setGenerated] = useState(false);

  function select(next: Artifact, fromModel = false) {
    setArtifact(next);
    setChoice(null);
    setRevision(r => r + 1);
    setGenerated(fromModel);
    setError("");
  }
  async function generate() {
    if (!topic || busy) return;
    setBusy(true);
    setError("");
    try {
      const result = await api.json<Artifact>("/lab/generate", "POST", { topic, course_id: course.id });
      select(result, true);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  const Icon = artifact ? icons[artifact.kind] : Sparkles;
  return <section className="lab">
    <header className="lab-hero"><div><span className="lab-eyebrow"><FlaskConical size={15}/> FOCUSFLOW / LAB</span><h1>讓知識<span>動起來。</span></h1><p>{course.name} · 以課程教材建立互動實驗。</p></div><div className="lab-hero-art" aria-hidden="true"><div/><div/><div/><Sparkles size={43}/></div></header>
    <form className="lab-composer" onSubmit={e => { e.preventDefault(); void generate(); }}>
      <Sparkles size={22}/><div><label htmlFor="lab-topic">選擇課程主題</label><select id="lab-topic" value={topic} disabled={busy} onChange={e => setTopic(e.target.value)}>{profile.topics.map(t => <option key={t} value={t}>{t}</option>)}</select></div>
      <button type="submit" disabled={busy || !topic}>{busy ? <Loader2 className="lab-spin" size={19}/> : <ArrowUpRight size={19}/>}<span>{busy ? "正在設計" : "生成互動教材"}</span></button>
    </form>
    {error && <p className="lab-error" role="alert">{error}</p>}
    {!!available.length && <div className="lab-library">{available.map(p => { const P = icons[p.kind]; return <button key={p.kind} disabled={busy} className={artifact === p ? "selected" : ""} onClick={() => select(p)}><span className="lab-library-icon"><P size={22}/></span><span><b>{p.title.split(" · ")[0]}</b><small>{p.title.split(" · ")[1]}</small></span><ChevronRight size={16}/></button>; })}</div>}
    <section className="lab-workspace" aria-busy={busy}>
      {artifact ? <>
        <div className="lab-canvas" key={revision}><div className="lab-canvas-top"><span><Icon size={16}/> INTERACTIVE STUDIO</span><span><i/> {generated ? "AI 生成" : "實際運算"}</span></div><ArtifactCanvas artifact={artifact}/></div>
        <aside className="lab-guide"><div className="lab-guide-top"><span className="lab-guide-icon"><Sparkles size={22}/></span><span>AI LEARNING COMPANION</span></div><h2>{artifact.title}</h2><p>{artifact.overview}</p><hr/><div className="lab-quiz-label"><CircleHelp size={17}/> 理解檢測</div><h3>{artifact.quiz.question}</h3>
          <div className="lab-answers">{artifact.quiz.options.map((o,i) => <button key={i} aria-pressed={choice === i} className={choice === i ? (i === artifact.quiz.correct_index ? "correct" : "wrong") : ""} onClick={() => setChoice(i)}><span>{String.fromCharCode(65+i)}</span>{o}{choice === i && i === artifact.quiz.correct_index && <CheckCircle2 size={17}/>}</button>)}</div>
          {choice !== null && <div className={"lab-quiz-feedback " + (choice === artifact.quiz.correct_index ? "correct" : "wrong")} role="status"><b>{choice === artifact.quiz.correct_index ? "答對了！" : "再想一下"}</b><p>{choice === artifact.quiz.correct_index ? artifact.quiz.explanation : "試著回到動畫，觀察每一步的變化，再重新作答。"}</p></div>}
          <div className="lab-note">{generated ? "AI 生成教材，內容仍需核對。" : "互動結果由程式即時計算。"}</div>
        </aside>
      </> : <div className="lab-guide"><Sparkles size={28}/><h2>準備開始實驗</h2><p>選擇本課程的教材主題，讓 AI 生成可以逐步操作的互動圖解。</p></div>}
      {busy && <div className="lab-loading" role="status"><div className="lab-orbit"><Sparkles size={28}/></div><h3>正在設計你的互動教材</h3><p>整理概念、規劃畫面與理解測驗…</p></div>}
    </section>
  </section>;
}
