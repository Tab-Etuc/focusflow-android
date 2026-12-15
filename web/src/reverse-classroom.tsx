import { useEffect, useRef, useState } from "react";
import {
  ArrowRight, BookOpen, CheckCircle2, GraduationCap, Lightbulb,
  MessageCircle, Mic, RotateCcw, Sparkles, Volume2, VolumeX,
} from "lucide-react";
import { Api, Course, Video } from "./api";
import { Card, Feedback, Pager, Submit, useAction } from "./ui";
import { recognizeVoice, voiceAvailable } from "./device";
import { JoinBoard } from "./classroom";
import { useNeuralSpeech } from "./voice";
import "./reverse-classroom.css";

type Board = { kind: "concept" | "sql_join"; title: string; nodes: string[] };
type Report = {
  scores: { correctness: number; completeness: number; clarity: number; reasoning: number };
  strengths: string[];
  gaps: string[];
  next_step: string;
};
type TeachingSession = {
  id: string;
  version: number;
  topic: string;
  question: string | null;
  feedback: string;
  board: Board | null;
  grounded: boolean;
  rounds: { question: string; answer: string }[];
  report: Report | null;
};

function Whiteboard({ board }: { board: Board }) {
  const [left, setLeft] = useState(false);
  return <section className="reverse-board">
    <div className="reverse-board-label"><Lightbulb size={18}/> 互動白板 · 假設情境</div>
    <h3>{board.title}</h3>
    {board.kind === "sql_join" ? <JoinBoard left={left} setLeft={setLeft} remediate={false}/> :
      <div className="reverse-nodes">{board.nodes.map((node, i) =>
        <div className="reverse-node" key={i}><span>{String(i + 1).padStart(2, "0")}</span>{node}</div>)}</div>}
    <p className="muted">試著利用白板上的情境，解釋你的觀察與原因。</p>
  </section>;
}

function TeachingReport({ report }: { report: Report }) {
  const metrics: [string, number][] = [
    ["觀念正確性", report.scores.correctness], ["解釋完整度", report.scores.completeness],
    ["表達清晰度", report.scores.clarity], ["推理與反例能力", report.scores.reasoning],
  ];
  const score = Math.round(metrics.reduce((sum, [, value]) => sum + value, 0) / metrics.length);
  return <section className="reverse-report">
    <div className="reverse-report-hero"><div><p className="reverse-kicker"><CheckCircle2 size={17}/> TEACHING COMPLETE</p>
      <h2>你的教學成果</h2><p>根據本次實際講解產生的形成性評量。</p></div>
      <div className="reverse-score"><strong>{score}</strong><span>/ 100</span></div>
    </div>
    <div className="reverse-metrics">{metrics.map(([label, value]) =>
      <div key={label}><div className="row spread"><strong>{label}</strong><span>{value} / 100</span></div>
        <progress max={100} value={value} aria-label={label}/></div>)}</div>
    <div className="reverse-report-grid">
      <Card title="已掌握的觀念">{report.strengths.length ? report.strengths.map((text, i) => <p key={i}><CheckCircle2 size={15}/> {text}</p>) : <p>建議先重新釐清基本觀念，再試著講解。</p>}</Card>
      <Card title="可以再補強的地方">{report.gaps.length ? report.gaps.map((text, i) => <p key={i}><Lightbulb size={15}/> {text}</p>) : <p>本次對話未發現明顯缺漏。</p>}</Card>
    </div>
    <div className="reverse-next"><BookOpen size={21}/><div><strong>下一步練習</strong><p>{report.next_step}</p></div></div>
    <p className="muted reverse-disclaimer">AI 回饋供自我複習使用，可能有誤，並非正式課程成績。</p>
  </section>;
}

export function ReverseClassroom({ api, course }: { api: Api; course: Course }) {
  const [session, setSession] = useState<TeachingSession | null>(null);
  const [topic, setTopic] = useState("");
  const [video, setVideo] = useState<Video | null>(null);
  const [answer, setAnswer] = useState("");
  const [voice, setVoice] = useState(true);
  const [recording, setRecording] = useState(false);
  const [mutedVersion, setMutedVersion] = useState<number | null>(null);
  const [recordError, setRecordError] = useState("");
  const action = useAction();
  const bottom = useRef<HTMLDivElement>(null);
  const root = "/courses/" + course.id + "/reverse-classroom";
  const line = session?.question ?? "";
  const speech = useNeuralSpeech(api, line ? [{ text: line, speaker: "student" }] : [], voice && !recording && session?.version !== mutedVersion);
  useEffect(() => {
    if (session) bottom.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [session]);
  async function start() {
    setSession(await api.json<TeachingSession>(root, "POST", { topic: topic.trim(), video_id: video?.id ?? null }));
    setAnswer("");
    setRecordError("");
  }
  async function submit(finish: boolean) {
    if (!session) return;
    const next = await api.json<TeachingSession>(root + "/" + session.id + "/turn", "POST", {
      answer: answer.trim(), finish, version: session.version,
    });
    setSession(next);
    setAnswer("");
    setRecordError("");
  }
  async function record() {
    setMutedVersion(session?.version ?? null);
    setRecording(true);
    setRecordError("");
    try {
      const text = await recognizeVoice();
      setAnswer(previous => (previous ? previous + "\n" + text : text).slice(0, 1800));
    } catch (e) {
      setRecordError(e instanceof Error ? e.message : "語音辨識失敗，請再試一次。");
    } finally {
      setRecording(false);
    }
  }
  function reset() {
    setMutedVersion(null);
    setSession(null);
    setAnswer("");
    setRecordError("");
  }
  return <div className="reverse-classroom">
    <header className="reverse-hero">
      <div><p className="reverse-kicker"><GraduationCap size={18}/> FOCUSFLOW / LEARN BY TEACHING</p>
        <h1>今天，換你當老師。</h1>
        <p>把學會的知識，用自己的話教給一位充滿好奇的 AI 學生。</p>
        <span className="reverse-course"><BookOpen size={15}/> {course.name}</span>
      </div>
      <div className="reverse-hero-art" aria-hidden="true"><div className="reverse-orbit"/><div className="reverse-student-icon"><MessageCircle size={46}/></div><Sparkles size={30}/><span>WHY?</span></div>
    </header>
    {!session ? <section className="reverse-start">
      <Card className="reverse-start-form" title="選擇教學主題">
        <p className="muted">讓 AI 從課程中出題，或選擇一部影片與指定觀念。約 3–5 輪追問後會提供教學回饋。</p>
        <label className="field"><span>想教的觀念（選填）</span><input value={topic} maxLength={120} onChange={e => setTopic(e.target.value)} placeholder="例如：LEFT JOIN、二分搜尋"/></label>
        <div className="row spread"><strong>教材範圍</strong>{video && <button className="link" onClick={() => setVideo(null)} disabled={action.busy}>改為整門課程</button>}</div>
        {video ? <p className="reverse-selection"><CheckCircle2 size={18}/> {video.title}</p> :
          <div className="reverse-video-list"><Pager<Video> api={api} path={"/courses/" + course.id + "/videos"}
            empty="尚無影片，將依課程主題出題" render={videos => <div className="stack">
              {videos.map(v => <button key={v.id} type="button" className="list-button" disabled={action.busy} onClick={() => setVideo(v)}>
                <BookOpen size={18}/><span>{v.title}</span><ArrowRight size={16}/></button>)}
            </div>}/></div>}
        <Feedback {...action}/>
        <button className="primary reverse-start-button" disabled={action.busy} onClick={() => void action.run(start)}><Sparkles size={19}/> {action.busy ? "AI 正在準備問題" : "開始教學"} <ArrowRight size={18}/></button>
      </Card>
      <div className="reverse-steps">
        {[["01", "AI 向你提問", "從課程內容挑選適合的觀念。"], ["02", "用自己的話解釋", "語音或文字皆可，試著舉例與說明原因。"], ["03", "接受深入追問", "AI 會根據你剛才的回答提出反例與疑惑。"], ["04", "掌握學習弱點", "取得四項能力評分與下一步複習建議。"]].map(([n,t,d]) =>
          <div key={n}><span>{n}</span><div><strong>{t}</strong><p>{d}</p></div></div>)}
      </div>
    </section> : <>
      <div className="reverse-session-header"><div><span className="reverse-kicker">{session.report ? "SESSION COMPLETE" : "TEACHING SESSION"}</span><h2>{session.topic}</h2><p className="muted">{session.grounded ? "已載入相關課程逐字稿" : "依課程主題與一般知識練習"}</p></div>
        <div className="reverse-session-actions"><button className="secondary" type="button" aria-pressed={voice} onClick={() => setVoice(!voice)}>{voice ? <Volume2 size={18}/> : <VolumeX size={18}/>} {voice ? "語音開啟" : "語音關閉"}</button>
          <button className="secondary" type="button" disabled={action.busy || recording} onClick={reset}><RotateCcw size={17}/> {session.report ? "再練一次" : "重新開始"}</button></div>
      </div>
      <div className="reverse-progress" aria-label="教學輪次">
        {Array.from({length:5}, (_, i) => <span key={i} className={i < session.rounds.length ? "done" : i === session.rounds.length && !session.report ? "active" : ""}/>)}
        <small>{session.report ? "已完成" : "第 " + (session.rounds.length + 1) + " 輪"} · 已回答 {session.rounds.length} 題</small>
      </div>
      <section className="reverse-dialogue" aria-label="教學對話">
        {session.rounds.map((round, i) => <div className="reverse-round" key={i}>
          <div className="reverse-message student"><div className="reverse-avatar"><MessageCircle size={21}/></div><div><small>AI 學生 · 第 {i + 1} 輪</small><p>{round.question}</p></div></div>
          <div className="reverse-message teacher"><div><small>你 · 老師</small><p>{round.answer}</p></div><div className="reverse-avatar"><GraduationCap size={22}/></div></div>
        </div>)}
        {!session.report && <div className="reverse-message student current"><div className="reverse-avatar"><MessageCircle size={22}/></div><div><small>AI 學生 · {session.rounds.length ? "延伸追問" : "第一個問題"}</small>
          {session.feedback && <p className="reverse-feedback">{session.feedback}</p>}
          <p>{session.question}</p>
          {voice && <div className="reverse-voice-status">{speech.status === "loading" ? "正在準備語音…" : <button className="link" type="button" onClick={() => mutedVersion === session.version ? setMutedVersion(null) : speech.replay()} disabled={recording}><Volume2 size={15}/> 播放問題</button>}{speech.error && <span role="status">{speech.error}</span>}</div>}
        </div></div>}
        {session.report && session.feedback && <p className="reverse-final-feedback">{session.feedback}</p>}
        <div ref={bottom}/>
      </section>
      {session.report ? <TeachingReport report={session.report}/> : <>
        {session.board && <Whiteboard board={session.board} key={session.version}/>}
        <form className="reverse-answer" onSubmit={e => { e.preventDefault(); void action.run(() => submit(false)); }}>
          <label htmlFor="reverse-answer"><GraduationCap size={19}/> 輪到你講解了</label>
          <textarea id="reverse-answer" value={answer} onChange={e => setAnswer(e.target.value)} maxLength={1800} rows={4} disabled={action.busy} placeholder="試著用自己的話解釋，舉個例子或說明原因…"/>
          <div className="row spread wrap"><div className="row wrap">
            {voiceAvailable && <button type="button" className="secondary" disabled={recording || action.busy} onClick={() => void record()}><Mic size={17}/> {recording ? "正在聆聽…" : "語音講解"}</button>}
            <span className="muted">{answer.length} / 1800</span></div>
            <div className="row wrap"><button type="button" className="secondary" disabled={action.busy || recording || (!answer.trim() && !session.rounds.length)} onClick={() => void action.run(() => submit(true))}>結束並評量</button>
              <Submit busy={action.busy} disabled={recording || !answer.trim()}>回答學生 <ArrowRight size={18}/></Submit></div></div>
          {recordError && <Feedback error={recordError}/>}<Feedback {...action}/>
        </form>
      </>}
    </>}
  </div>;
}
