import { Fragment, useEffect, useState } from "react";
import {
  ArrowDown,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  CircleHelp,
  GraduationCap,
  Play,
  Pause,
  RotateCcw,
  Sparkles,
  Volume2,
  VolumeX,
} from "lucide-react";
import { Api } from "./api";
import { Feedback, useAction } from "./ui";
import "./classroom.css";

type Scene = {
  title: string;
  teacher: string;
  student: string;
  layout: "flow" | "compare";
  nodes: { label: string; detail: string }[];
};
type Lesson = {
  title: string;
  scenes: Scene[];
  quiz: {
    question: string;
    options: string[];
    correct_index: number;
    explanation: string;
    remediation: string;
    review_scene: number;
  };
};

const sample: Lesson = {
  title: "SQL 互動實驗：LEFT JOIN",
  scenes: [
    {
      title: "兩張表如何串起來？",
      teacher: "把學生表與選課表連在一起。",
      student: "沒選課的人會消失嗎？",
      layout: "flow",
      nodes: [
        { label: "學生", detail: "三位學生" },
        { label: "選課", detail: "兩筆選課" },
      ],
    },
    {
      title: "動手切換 JOIN",
      teacher: "切換 LEFT JOIN，看看小安。",
      student: "沒選課的人也出現了！",
      layout: "compare",
      nodes: [
        { label: "INNER JOIN", detail: "只保留配對" },
        { label: "LEFT JOIN", detail: "保留所有左表" },
      ],
    },
    {
      title: "看懂 NULL 的意義",
      teacher: "右表沒有配對，課程就是 NULL。",
      student: "原來如此！",
      layout: "flow",
      nodes: [
        { label: "無對應選課", detail: "右表未配對" },
        { label: "NULL", detail: "左表仍保留" },
      ],
    },
  ],
  quiz: {
    question: "LEFT JOIN 會如何處理沒有選課的學生？",
    options: [
      "把該學生移除",
      "保留學生，課程顯示 NULL",
      "自動替學生加入一門課",
    ],
    correct_index: 1,
    explanation:
      "LEFT JOIN 會保留左表所有學生，沒有配對的右表欄位以 NULL 表示。",
    remediation:
      "試著切換下面的 INNER JOIN 與 LEFT JOIN，觀察小安那一列。LEFT JOIN 保留小安，但課程欄位是 NULL。",
    review_scene: 1,
  },
};

type Speaker = "teacher" | "student";

const demoSteps: {
  duration: number;
  index: number;
  left: boolean;
  choice: number | null;
  speaker: Speaker;
  text: string;
  label: string;
}[] = [
  { duration: 5000, index: 0, left: false, choice: null, speaker: "teacher",
    text: "學生表有三個人，選課表只有兩筆。", label: "AI 老師講解" },
  { duration: 5000, index: 0, left: false, choice: null, speaker: "student",
    text: "沒選課的小安會消失嗎？", label: "AI 同學提問" },
  { duration: 7000, index: 1, left: true, choice: null, speaker: "teacher",
    text: "切換成 LEFT JOIN，小安也出現在結果中。", label: "即時白板實驗" },
  { duration: 7000, index: 1, left: true, choice: 0, speaker: "teacher",
    text: "答錯了。看白板，小安仍保留，課程欄位是空值。", label: "模擬答錯・補救教學" },
  { duration: 6000, index: 1, left: true, choice: 1, speaker: "teacher",
    text: "答對了，左表所有學生都保留。", label: "再次作答・觀念掌握" },
];

const students = [
  { id: 1, name: "小宇" },
  { id: 2, name: "小林" },
  { id: 3, name: "小安" },
];
const enrollments = [
  { id: 1, course: "資料庫" },
  { id: 2, course: "程式設計" },
];

export function JoinBoard({
  left,
  setLeft,
  remediate,
}: {
  left: boolean;
  setLeft: (value: boolean) => void;
  remediate: boolean;
}) {
  const result = students.flatMap<{
    id: number;
    name: string;
    course: string | null;
  }>((student) => {
    const matches = enrollments.filter((entry) => entry.id === student.id);
    return matches.length
      ? matches.map((entry) => ({ ...student, course: entry.course }))
      : left
        ? [{ ...student, course: null }]
        : [];
  });
  return (
    <div className="class-join">
      <div className="class-board-label">
        <span>即時資料實驗</span>
        <span>{result.length} 筆結果</span>
      </div>
      <div className="class-sources">
        <div>
          <h3>Students</h3>
          {students.map((s) => (
            <div className="class-data" key={s.id}>
              <span>{s.id}</span>
              {s.name}
            </div>
          ))}
        </div>
        <div className="class-link">
          <ArrowRight size={22} />
          <small>id</small>
        </div>
        <div>
          <h3>Enrollments</h3>
          {enrollments.map((e) => (
            <div className="class-data" key={e.id}>
              <span>{e.id}</span>
              {e.course}
            </div>
          ))}
          <div className="class-data missing">無對應資料</div>
        </div>
      </div>
      <div className="class-join-switch" aria-label="JOIN 類型">
        <button
          type="button"
          aria-pressed={!left}
          onClick={() => setLeft(false)}
        >
          INNER JOIN
        </button>
        <button type="button" aria-pressed={left} onClick={() => setLeft(true)}>
          LEFT JOIN
        </button>
      </div>
      <div className="class-down">
        <ArrowDown size={20} />
      </div>
      <div className="class-result" aria-live="polite" aria-label="查詢結果">
        <div className="class-result-head">
          <span>學生</span>
          <span>課程</span>
        </div>
        {result.map((row) => (
          <div
            className={
              "class-result-row" + (row.course === null ? " unmatched" + (remediate ? " spotlight" : "") : "")
            }
            key={row.id}
          >
            <span>{row.name}</span>
            <span>{row.course ?? "NULL"}</span>
          </div>
        ))}
      </div>
      <p className="class-board-note">
        {left
          ? "所有左表資料都保留，無配對的右表欄位為 NULL。"
          : "僅顯示有對應選課資料的學生。"}
      </p>
    </div>
  );
}

function ConceptBoard({ scene }: { scene: Scene }) {
  return (
    <div className="class-concepts" aria-label="概念白板">
      <div className="class-board-label">
        <span>AI 生成白板</span>
        <span>{scene.layout === "flow" ? "流程圖" : "概念比較"}</span>
      </div>
      <div className={"class-nodes " + scene.layout}>
        {scene.nodes.map((node, index) => (
          <Fragment key={index}>
            {index > 0 && scene.layout === "flow" && (
              <ArrowDown className="class-node-arrow" size={22} />
            )}
            <div
              className="class-node"
              style={{ animationDelay: index * 90 + "ms" }}
            >
              <span className="class-number">
                {String(index + 1).padStart(2, "0")}
              </span>
              <div>
                <strong>{node.label}</strong>
                <p>{node.detail}</p>
              </div>
            </div>
          </Fragment>
        ))}
      </div>
    </div>
  );
}

function speak(lines: { text: string; speaker: Speaker }[]) {
  if (!("speechSynthesis" in window)) return;
  const synth = window.speechSynthesis;
  synth.cancel();
  const voices = synth.getVoices();
  const chinese = voices.filter((v) => /^zh/i.test(v.lang));
  const taiwan = chinese.filter((v) => /^zh[-_]TW$/i.test(v.lang));
  const preferred = taiwan.length ? taiwan : chinese;
  for (const line of lines) {
    const utterance = new SpeechSynthesisUtterance(line.text);
    utterance.lang = "zh-TW";
    const voice = preferred[line.speaker === "student" && preferred.length > 1 ? 1 : 0];
    if (voice) utterance.voice = voice;
    utterance.rate = 1.12;
    utterance.pitch = line.speaker === "student" ? 1.2 : 0.95;
    synth.speak(utterance);
  }
}

export function Classroom({ api }: { api: Api }) {
  const [lesson, setLesson] = useState(sample);
  const [topic, setTopic] = useState("");
  const [index, setIndex] = useState(0);
  const [left, setLeft] = useState(false);
  const [choice, setChoice] = useState<number | null>(null);
  const [playing, setPlaying] = useState(false);
  const [voice, setVoice] = useState(false);
  const [demoStep, setDemoStep] = useState<number | null>(null);
  const action = useAction();
  const scene = lesson.scenes[index];
  const isSample = lesson === sample;
  const correct = choice === lesson.quiz.correct_index;
  const canSpeak = "speechSynthesis" in window;
  const demo = demoStep !== null ? demoSteps[demoStep] : undefined;
  const demoDone = demoStep === demoSteps.length;

  useEffect(() => {
    if (!voice || !canSpeak || demoDone) return;
    if (demo) speak([demo]);
    else if (choice === null)
      speak([
        { text: scene.teacher, speaker: "teacher" },
        { text: scene.student, speaker: "student" },
      ]);
    else
      speak([{
        text: correct ? lesson.quiz.explanation : lesson.quiz.remediation,
        speaker: "teacher",
      }]);
    return () => window.speechSynthesis.cancel();
  }, [scene, voice, choice, correct, lesson, demo, demoDone, canSpeak]);

  useEffect(() => {
    if (demoStep === null || !demo) return;
    const timer = window.setTimeout(() => {
      const next = demoStep + 1;
      const frame = demoSteps[next];
      setDemoStep(next);
      if (frame) {
        setIndex(frame.index);
        setLeft(frame.left);
        setChoice(frame.choice);
      }
    }, demo.duration);
    return () => window.clearTimeout(timer);
  }, [demoStep, demo]);
  useEffect(() => {
    if (!playing) return;
    const timer = window.setTimeout(() => {
      if (index < 2) {
        setIndex(index + 1);
        if (isSample) setLeft(true);
      } else {
        setPlaying(false);
      }
    }, 7000);
    return () => window.clearTimeout(timer);
  }, [index, playing, isSample]);

  function startDemo() {
    reset(sample);
    setDemoStep(0);
    if (canSpeak) setVoice(true);
  }
  function reset(next: Lesson) {
    setDemoStep(null);
    setPlaying(false);
    setLesson(next);
    setIndex(0);
    setLeft(false);
    setChoice(null);
  }
  function move(next: number) {
    setDemoStep(null);
    setPlaying(false);
    setChoice(null);
    setIndex(next);
    if (isSample) setLeft(next > 0);
  }
  function answer(value: number) {
    setDemoStep(null);
    setPlaying(false);
    setChoice(value);
    if (value !== lesson.quiz.correct_index) {
      setIndex(lesson.quiz.review_scene);
      if (isSample) setLeft(true);
    }
  }
  async function generate() {
    const next = await api.json<Lesson>("/classroom/generate", "POST", {
      topic: topic.trim(),
    });
    reset(next);
  }

  return (
    <div className={"classroom" + (demoStep !== null ? " presenting" : "")}>
      <div className="class-hero">
        <div>
          <p className="eyebrow">
            <Sparkles size={15} /> FOCUSFLOW · INTERACTIVE CLASSROOM
          </p>
          <h1>AI 互動教室</h1>
          <p>與 AI 老師、虛擬同學一起探索知識，動手理解每個概念。</p>
        </div>
        <span className="class-live">
          <span /> {isSample ? "即開即學 · 範例課程" : "AI 生成 · 互動課程"}
        </span>
      </div>
      <form
        className="class-generate"
        onSubmit={(event) => {
          event.preventDefault();
          void action.run(generate);
        }}
      >
        <label htmlFor="class-topic">想學什麼？</label>
        <input
          id="class-topic"
          placeholder="例如：二分搜尋、光合作用"
          value={topic}
          maxLength={60}
          onChange={(e) => setTopic(e.target.value)}
        />
        <button
          className="class-primary"
          disabled={action.busy || !topic.trim()}
          type="submit"
        >
          <Sparkles size={17} /> 生成課堂
        </button>
        {!isSample && (
          <button
            className="class-secondary"
            type="button"
            onClick={() => reset(sample)}
          >
            回到範例
          </button>
        )}
      </form>
      <Feedback {...action} />
      <section className="class-stage">
        <header className="class-stage-header">
          <div>
            <p className="eyebrow">
              LESSON {String(index + 1).padStart(2, "0")} / 03
            </p>
            <h2>{lesson.title}</h2>
          </div>
          <div className="class-stage-controls">
            {isSample && (
              <button
                type="button"
                className="class-primary"
                onClick={() => {
                  if (demoStep !== null) {
                    setDemoStep(null);
                    setVoice(false);
                  } else startDemo();
                }}
              >
                {demo ? <Pause size={17} /> : <Play size={17} />}
                {demo ? "停止展示" : demoDone ? "離開展示" : "30 秒展示"}
              </button>
            )}
            <button
              className="class-secondary"
              type="button"
              onClick={() => {
                if (playing) setPlaying(false);
                else {
                  setDemoStep(null);
                  setChoice(null);
                  setIndex(0);
                  setLeft(false);
                  setPlaying(true);
                  if (canSpeak) setVoice(true);
                }
              }}
            >
              <span>{playing ? <Pause size={16} /> : <Play size={16} />}</span>
              {playing ? "暫停" : "快速導覽"}
            </button>
            {canSpeak && (
              <button
                className="class-secondary"
                type="button"
                aria-pressed={voice}
                onClick={() => setVoice(!voice)}
              >
                {voice ? <Volume2 size={17} /> : <VolumeX size={17} />}{" "}
                {voice ? "語音開啟" : "語音講解"}
              </button>
            )}
            <button
              className="class-icon"
              type="button"
              aria-label="重新開始"
              onClick={() => reset(lesson)}
            >
              <RotateCcw size={18} />
            </button>
          </div>
        </header>
        {demoStep !== null && (
          <div className="class-demo-status" role="status">
            <div>
              <strong>30 秒自動展示 · {demo?.label ?? "展示完成"}</strong>
              <small>示範流程，包含模擬作答</small>
            </div>
            <div className="class-demo-track" aria-label="展示進度">
              {demoSteps.map((frame, i) => (
                <span
                  key={i}
                  className={i < demoStep ? "done" : i === demoStep ? "active" : ""}
                  style={{ flex: frame.duration }}
                />
              ))}
            </div>
          </div>
        )}
        <div className="class-progress">
          {lesson.scenes.map((item, i) => (
            <button
              type="button"
              key={i}
              aria-current={i === index ? "step" : undefined}
              className={i === index ? "active" : i < index ? "done" : ""}
              onClick={() => move(i)}
            >
              <span>0{i + 1}</span>
              <strong>{item.title}</strong>
            </button>
          ))}
        </div>
        <div className="class-grid">
          <div className="class-board">
            {isSample ? (
              <JoinBoard left={left} remediate={choice !== null && !correct} setLeft={(value) => {
                setDemoStep(null);
                setPlaying(false);
                setLeft(value);
              }} />
            ) : (
              <ConceptBoard key={index} scene={scene} />
            )}
          </div>
          <div className="class-dialog" aria-live="polite">
            <h3>
              <BookOpen size={17} /> {scene.title}
            </h3>
            <div className={"class-role teacher" + (demo?.speaker === "teacher" ? " speaking" : "")}>
              <div className="class-avatar">
                <GraduationCap size={23} />
              </div>
              <div>
                <span>AI 老師</span>
                <p>{demo?.speaker === "teacher" ? demo.text : scene.teacher}</p>
              </div>
            </div>
            <div className={"class-role student" + (demo?.speaker === "student" ? " speaking" : "")}>
              <div className="class-avatar">
                <CircleHelp size={21} />
              </div>
              <div>
                <span>AI 同學 · 虛擬角色</span>
                <p>{demo?.speaker === "student" ? demo.text : scene.student}</p>
              </div>
            </div>
            <div className="class-lesson-nav">
              <button
                type="button"
                className="class-secondary"
                disabled={index === 0}
                onClick={() => move(index - 1)}
              >
                <ChevronLeft size={17} /> 上一步
              </button>
              <button
                type="button"
                className="class-secondary"
                disabled={index === 2}
                onClick={() => move(index + 1)}
              >
                下一步 <ChevronRight size={17} />
              </button>
            </div>
          </div>
          <section className="class-checkpoint">
            <div className="class-check-title">
              <span className="class-quiz-icon">
                <Sparkles size={22} />
              </span>
              <div>
                <p className="eyebrow">KNOWLEDGE CHECK</p>
                <h2>{lesson.quiz.question}</h2>
              </div>
            </div>
            <div className="class-options">
              {lesson.quiz.options.map((option, i) => (
                <button
                  key={i}
                  type="button"
                  aria-pressed={choice === i}
                  className={
                    choice === i ? (correct ? "correct" : "wrong") : ""
                  }
                  onClick={() => answer(i)}
                >
                  <span>{String.fromCharCode(65 + i)}</span>
                  {option}
                </button>
              ))}
            </div>
            {choice !== null && (
              <div
                className={"class-feedback " + (correct ? "correct" : "wrong")}
                role="status"
              >
                {correct ? <CheckCircle2 size={24} /> : <Sparkles size={24} />}
                <div>
                  <strong>
                    {correct ? "觀念掌握！" : "AI 補救教學 · 已切換到對應白板"}
                  </strong>
                  <p>
                    {correct
                      ? lesson.quiz.explanation
                      : lesson.quiz.remediation}
                  </p>
                </div>
                {!correct && (
                  <button type="button" onClick={() => {
                    setDemoStep(null);
                    setChoice(null);
                  }}>
                    重新挑戰
                  </button>
                )}
              </div>
            )}
          </section>
        </div>
      </section>
    </div>
  );
}
