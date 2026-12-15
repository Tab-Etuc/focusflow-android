import { useEffect, useRef, useState } from "react";
import {
  BookOpen,
  CheckCircle2,
  ChevronRight,
  Clapperboard,
  MessageCircle,
  PlayCircle,
  Sparkles,
  Target,
  Clock3,
  GraduationCap,
  FlaskConical,
} from "lucide-react";
import {
  Api,
  ApiError,
  errorLabel,
  Course,
  Video,
  Citation,
  Message,
  Quiz,
  Grade,
  Short,
  label,
  stamp,
} from "./api";
import {
  Card,
  Title,
  Empty,
  Feedback,
  Pager,
  Submit,
  useAction,
  useLoad,
  formAction,
} from "./ui";
import { Media, type Seek } from "./media";
import { OfflineDownload } from "./offline";
import { LineBinding } from "./account";
import { recognizeVoice, voiceAvailable } from "./device";
import type { Session } from "./api";
import { StudyTools, VideoStudy } from "./study";
import { ExtendedResources, MultimodalSearch } from "./feature_parity";
import { Classroom } from "./classroom";
import { InteractiveLab } from "./lab";
import { ReverseClassroom } from "./reverse-classroom";
import "./course-learning.css";

type Transcript = Pick<Citation, "id" | "start_ms" | "end_ms" | "text">;
export function CourseGrid({
  api,
  choose,
}: {
  api: Api;
  choose: (course: Course) => void;
}) {
  return (
    <Pager<Course>
      api={api}
      path="/courses"
      empty="目前沒有已指派的課程"
      render={(courses) => (
        <div className="course-grid">
          {courses.map((course, i) => (
            <button
              key={course.id}
              className="course-tile"
              onClick={() => choose(course)}
            >
              <div className={"course-cover cover-" + (i % 3)}>
                <BookOpen size={42} strokeWidth={1.5} />
                <span>COURSE / {String(i + 1).padStart(2, "0")}</span>
              </div>
              <div className="course-body">
                <div className="row spread">
                  <h2>{course.name}</h2>
                  <ChevronRight size={19} />
                </div>
                <p>{course.description || "觀看教材、AI 問答與重點練習"}</p>
                <small>{label(course.status)}</small>
              </div>
            </button>
          ))}
        </div>
      )}
    />
  );
}
export function StudentCourse({
  api,
  course,
  back,
  open,
}: {
  api: Api;
  course: Course;
  back: () => void;
  open: (v: Video) => void;
}) {
  const [tab, setTab] = useState<"materials" | "classroom" | "lab" | "reverse">("materials");
  const tabs = [
    { id: "materials" as const, label: "課程教材", detail: "影片與學習進度", Icon: BookOpen },
    { id: "classroom" as const, label: "AI 互動教室", detail: "AI 老師帶你學", Icon: Sparkles },
    { id: "lab" as const, label: "AI 互動實驗室", detail: "動手探索知識", Icon: FlaskConical },
    { id: "reverse" as const, label: "AI 反轉教室", detail: "今天換你當老師", Icon: GraduationCap },
  ];
  const progress = useLoad(
    (signal) =>
      api.json<{
        total: number;
        completed: number;
        percent: number;
        items: {
          video_id: number;
          watched_ms: number;
          completed_at: number | null;
        }[];
      }>("/courses/" + course.id + "/progress", "GET", undefined, signal),
    [api, course.id],
  );
  return (
    <>
      <Title
        title={course.name}
        subtitle={course.description || "依照自己的節奏學習"}
        back={back}
      />
      <div className="course-learning-tabs" aria-label="課程學習方式">
        {tabs.map(({id, label, detail, Icon}) => (
          <button type="button" key={id} aria-pressed={tab === id}
            className={"course-learning-tab" + (tab === id ? " active" : "")}
            onClick={() => setTab(id)}>
            <span className="course-learning-icon"><Icon size={23}/></span>
            <span><strong>{label}</strong><small>{detail}</small></span>
            <ChevronRight size={17} className="course-learning-chevron"/>
          </button>
        ))}
      </div>
      {tab === "classroom" ? <Classroom api={api} course={course}/> :
        tab === "lab" ? <InteractiveLab api={api} course={course}/> :
        tab === "reverse" ? <ReverseClassroom api={api} course={course}/> : <>
      <Card title="學習進度">
        <Feedback error={progress.error} />
        <div className="row spread">
          <strong>{progress.data?.percent ?? 0}%</strong>
          <span className="muted">
            已完成 {progress.data?.completed ?? 0} / {progress.data?.total ?? 0}
          </span>
        </div>
        <progress max={100} value={progress.data?.percent ?? 0} />
      </Card>
      <Card title="課程教材">
        <Pager<Video>
          api={api}
          path={"/courses/" + course.id + "/videos"}
          render={(videos) => (
            <div className="stack">
              {videos.map((video) => (
                <button
                  className="list-button"
                  key={video.id}
                  onClick={() => open(video)}
                >
                  <span className="feature-icon">
                    <PlayCircle />
                  </span>
                  <div>
                    <strong>{video.title}</strong>
                    <p className="muted">
                      {video.duration_ms
                        ? stamp(video.duration_ms)
                        : "課程影片"}{" "}
                      ·{" "}
                      {progress.data?.items.find((x) => x.video_id === video.id)
                        ?.completed_at
                        ? "已完成"
                        : "開始學習"}
                    </p>
                  </div>
                  <ChevronRight size={18} />
                </button>
              ))}
            </div>
          )}
        />
      </Card>
      <details className="card"><summary>在 LINE 繼續學習</summary><LineBinding api={api} courseId={course.id} /></details>
      </>}
    </>
  );
}

function AnswerText({ text }: { text: string }) {
  return (
    <>
      {text
        .split(/(\*\*[^*]+\*\*)/g)
        .map((part, i) =>
          part.startsWith("**") && part.endsWith("**") ? (
            <b key={i}>{part.slice(2, -2)}</b>
          ) : (
            part
          ),
        )}
    </>
  );
}
function Citations({
  items,
  choose,
}: {
  items: Citation[];
  choose: (c: Citation) => void;
}) {
  return items.length > 0 ? (
    <div className="citations">
      <small>相關教材片段 · {items.length}</small>
      {items.map((c) => (
        <button className="citation" key={c.id} onClick={() => choose(c)}>
          <div className="citation-time"><PlayCircle size={16}/><b>{stamp(c.start_ms)}</b><small>– {stamp(c.end_ms)}</small></div>
          <div>
            <strong>{c.title}</strong>
            <p>{c.text}</p>
          </div>
          <ChevronRight size={16} />
        </button>
      ))}
    </div>
  ) : null;
}
function QuizPanel({
  api,
  path,
  choose,
}: {
  api: Api;
  path: string;
  choose: (c: Citation) => void;
}) {
  const [quiz, setQuiz] = useState<Quiz>(),
    [answers, setAnswers] = useState<number[]>([]),
    [grade, setGrade] = useState<Grade>();
  const action = useAction();
  return (
    <Card title="AI 互動測驗" side={<Target size={21} />}>
      <Feedback {...action} />
      {!quiz ? (
        <button
          className="primary"
          disabled={action.busy}
          onClick={() =>
            void action.run(async () => {
              const result = await api.json<Quiz>(path + "/quiz", "POST");
              setQuiz(result);
              setAnswers(result.questions.map(() => -1));
              setGrade(undefined);
            })
          }
        >
          產生三題練習
        </button>
      ) : (
        <form
          className="stack"
          onSubmit={(e) =>
            formAction(
              e,
              () =>
                void action.run(async () =>
                  setGrade(
                    await api.json<Grade>(
                      path + "/quiz/" + quiz.id + "/grade",
                      "POST",
                      { answers },
                    ),
                  ),
                ),
            )
          }
        >
          {quiz.questions.map((q, i) => (
            <fieldset key={i} className="quiz-question">
              <legend>
                {i + 1}. {q.question}
              </legend>
              {q.options.map((option, j) => (
                <label
                  key={j}
                  className={"option " + (answers[i] === j ? "selected" : "")}
                >
                  <input
                    type="radio"
                    name={"question-" + i}
                    checked={answers[i] === j}
                    disabled={!!grade}
                    onChange={() =>
                      setAnswers((old) => old.map((v, k) => (k === i ? j : v)))
                    }
                  />
                  <span>
                    {String.fromCharCode(65 + j)}. {option}
                  </span>
                  {grade && grade.items[i].correct_index === j && (
                    <CheckCircle2 size={17} />
                  )}
                </label>
              ))}
              {grade && (
                <>
                  <p
                    className={
                      grade.items[i].correct ? "success-text" : "danger-text"
                    }
                  >
                    {grade.items[i].correct ? "答對了" : "再複習一下"} ·{" "}
                    {grade.items[i].explanation}
                  </p>
                  <Citations items={grade.items[i].citations} choose={choose} />
                </>
              )}
            </fieldset>
          ))}
          {grade ? (
            <div className="grade">
              <strong>
                得分：{grade.score} / {grade.total}
              </strong>
              <button
                type="button"
                className="secondary"
                onClick={() => {
                  setGrade(undefined);
                  setAnswers(quiz.questions.map(() => -1));
                }}
              >
                再練習一次
              </button>
            </div>
          ) : (
            <Submit busy={action.busy} disabled={answers.some((a) => a < 0)}>
              提交測驗
            </Submit>
          )}
        </form>
      )}
    </Card>
  );
}
function ChatPanel({
  api,
  root,
  choose,
  onAnswered,
  currentSegment,
}: {
  api: Api;
  root: string;
  choose: (c: Citation) => void;
  onAnswered: () => void;
  currentSegment?: Transcript;
}) {
  const faq = useLoad(signal => api.json<{items:{question:string}[]}>(root+"/faqs?limit=5","GET",undefined,signal),[api,root]);
  const conversations = useLoad(
    (signal) =>
      api.list<{ id: number }>(
        root + "/conversations",
        0,
        "before",
        signal,
      ),
    [api, root],
  );
  const [olderConversations, setOlderConversations] = useState<number[]>([]);
  const [olderCursor, setOlderCursor] = useState<number | string | null>();
  const conversationCursor = olderCursor === undefined ? conversations.data?.next_cursor : olderCursor;
  const [selected, setSelected] = useState<number | null>(),
    [question, setQuestion] = useState(""),
    [preview, setPreview] = useState("");
  const [submitted, setSubmitted] = useState(""),
    [messages, setMessages] = useState<Message[]>([]);
  const [loadError, setLoadError] = useState(""),
    [loadingHistory, setLoadingHistory] = useState(false),
    [hasOlder, setHasOlder] = useState(false);
  const [messageCursor, setMessageCursor] = useState<number | undefined>();
  const request = useRef<AbortController | null>(null);
  const historyRef = useRef<HTMLDivElement>(null);
  const followLatest = useRef(true);
  const prependPosition = useRef<{height:number; top:number} | null>(null);
  const answeredCallback = useRef(onAnswered);
  answeredCallback.current = onAnswered;
  const retry = useRef<{
    question: string;
    id: string;
    conversation: number;
  } | null>(null);
  const action = useAction();
  const conversationIds = Array.from(new Set([
    ...(conversations.data?.items.map(c => c.id) ?? []),
    ...olderConversations,
    ...(selected != null ? [selected] : []),
  ])).sort((a, b) => b - a);
  useEffect(() => {
    if (selected === undefined && conversations.data)
      setSelected(conversations.data.items[0]?.id ?? null);
  }, [selected, conversations.data]);
  useEffect(() => {
    followLatest.current = true;
    prependPosition.current = null;
    setMessages([]);
    setMessageCursor(undefined);
    setHasOlder(false);
    setLoadError("");
    if (!selected) {
      setLoadingHistory(false);
      return;
    }
    const controller = new AbortController();
    setLoadingHistory(true);
    api
      .list<Message>(
        root + "/conversations/" + selected + "/messages",
        0,
        "before",
        controller.signal,
      )
      .then((page) => {
        if (!controller.signal.aborted) {
          setMessages((old) =>
            [
              ...old,
              ...page.items.filter((m) => !old.some((x) => x.id === m.id)),
            ].sort((a, b) => a.id - b.id),
          );
          setMessageCursor(
            typeof page.next_cursor === "number" ? page.next_cursor : undefined,
          );
          setHasOlder(page.next_cursor != null);
        }
      })
      .catch((err) => {
        if (!controller.signal.aborted)
          setLoadError(String(err.message || err));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingHistory(false);
      });
    return () => controller.abort();
  }, [api, root, selected]);
  useEffect(() => () => request.current?.abort(), []);
  const pendingId = messages.find(m => m.status === "pending")?.id;
  useEffect(() => {
    if (pendingId == null || selected == null) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const message = await api.json<Message>(
          root + "/conversations/" + selected + "/messages/" + pendingId,
          "GET", undefined, controller.signal,
        );
        if (controller.signal.aborted) return;
        setLoadError("");
        if (message.status !== "pending") {
          setMessages(old => old.map(m => m.id === message.id ? message : m));
          answeredCallback.current();
          return;
        }
      } catch (err) {
        if (controller.signal.aborted) return;
        if (err instanceof ApiError && [401, 403, 404].includes(err.status)) {
          setLoadError(err.message);
          return;
        }
      }
      timer = setTimeout(poll, 2000);
    }
    timer = setTimeout(poll, 1000);
    return () => { controller.abort(); clearTimeout(timer); };
  }, [api, root, selected, pendingId]);

  useEffect(() => {
    const element = historyRef.current;
    if (!element) return;
    if (prependPosition.current !== null) {
      element.scrollTop = prependPosition.current.top + element.scrollHeight - prependPosition.current.height;
      prependPosition.current = null;
    } else if (followLatest.current) {
      element.scrollTop = element.scrollHeight;
    }
  }, [messages, submitted, preview, loadingHistory]);

  async function createConversation() {
    const created = await api.json<{ id: number }>(root + "/conversations", "POST");
    // Preserve loaded history while refreshing the newest page.
    setOlderConversations(old => Array.from(new Set([...old, ...conversationIds])));
    setSelected(created.id);
    conversations.reload();
    return created.id;
  }
  const submit = (preset?:string) =>
    void action.run(async () => {
      const text = (preset ?? question).trim();
      if (!text || pendingId != null) return;
      let id = selected;
      if (!id) id = await createConversation();
      const pending = retry.current;
      const requestId =
        pending?.question === text && pending.conversation === id
          ? pending.id
          : crypto.randomUUID();
      retry.current = { question: text, id: requestId, conversation: id };
      followLatest.current = true;
      setSubmitted(text);
      setPreview("");
      const controller = new AbortController();
      request.current = controller;
      try {
        const message = await api.ask(
          root + "/conversations/" + id + "/messages",
          text,
          requestId,
          setPreview,
          controller.signal,
        );
        setMessages((old) =>
          [...old.filter((m) => m.id !== message.id), message].sort(
            (a, b) => a.id - b.id,
          ),
        );
        setQuestion("");
        retry.current = null;
        onAnswered();
      } finally {
        setSubmitted("");
        setPreview("");
        request.current = null;
      }
    });
  return (
    <Card title="AI 助教" side={<Sparkles size={21} />} className="chat-card">
      <div className="chat-intro">
        <span className="feature-icon">
          <Sparkles />
        </span>
        <p>有教材依據時附上可跳轉引用。相關概念也可用一般知識補充。</p>
      </div>
      <Feedback
        error={conversations.error || loadError || action.error}
        busy={loadingHistory}
      />
      <div className="row">
        <select
          aria-label="課程對話"
          value={selected ?? ""}
          disabled={action.busy}
          onChange={(e) => setSelected(Number(e.target.value) || null)}
        >
          <option value="">新對話</option>
          {conversationIds.map((id) => (
            <option key={id} value={id}>
              對話 #{id}
            </option>
          ))}
        </select>
        <button
          className="secondary"
          disabled={action.busy}
          onClick={() =>
            void action.run(async () => { await createConversation(); })
          }
        >
          新對話
        </button>
      </div>
      {conversationCursor != null && (
        <button
          className="link"
          disabled={action.busy}
          onClick={() => void action.run(async () => {
            const page = await api.list<{ id: number }>(
              root + "/conversations", conversationCursor, "before",
            );
            setOlderConversations(old => Array.from(new Set([
              ...old, ...conversationIds, ...page.items.map(c => c.id),
            ])));
            setOlderCursor(page.next_cursor ?? null);
          })}
        >
          載入較早對話
        </button>
      )}
      <div className="chat-history" ref={historyRef} onScroll={e => {
        const element = e.currentTarget;
        followLatest.current = element.scrollHeight - element.scrollTop - element.clientHeight < 48;
      }}>
        {!messages.length && !submitted && !loadingHistory && (
          <div className="stack"><Empty>試著問「LEFT JOIN 保留哪一張表？」</Empty>{!!faq.data?.items.length&&<><small className="muted">同學常問</small>{faq.data.items.slice(0,3).map(item=><button className="secondary" key={item.question} disabled={action.busy} onClick={()=>submit(item.question)}>{item.question}</button>)}</>}</div>
        )}
        {messages.map((m) => (
          <div key={m.id} className="chat-message">
            <div className="question-bubble">
              <small>你的問題</small>
              <p>{m.question}</p>
            </div>
            <div className="answer">
              <strong>
                <Sparkles size={16} /> FocusFlow AI
              </strong>
              <p>
                <AnswerText text={m.answer || (m.status === "pending" ? "正在生成回答…" : label(m.status))} />
                {m.error && " · " + errorLabel(m.error)}
              </p>
              <Citations items={m.citations} choose={choose} />
              {m.answer && m.status !== "pending" && <><button className="link" onClick={()=>void action.run(async()=>{await navigator.clipboard.writeText(m.answer!);},"已複製回答")}>複製回答</button><ExtendedResources api={api} root={root} question={m.question}/></>}
              {selected != null && <StudyTools key={m.id+":"+m.attempt} api={api} root={root} conversation={selected} message={m} choose={choose}/>}
              {m.status === "failed" && m.attempt < 3 && (
                <button
                  className="secondary"
                  disabled={action.busy}
                  onClick={() =>
                    void action.run(async () => {
                      const next = await api.json<Message>(
                        root +
                          "/conversations/" +
                          selected +
                          "/messages/" +
                          m.id +
                          "/retry",
                        "POST",
                      );
                      setMessages((old) =>
                        old.map((item) => (item.id === m.id ? next : item)),
                      );
                      onAnswered();
                    })
                  }
                >
                  重新回答
                </button>
              )}
            </div>
          </div>
        ))}
        {submitted && (
          <div className="chat-message">
            <div className="question-bubble">
              <small>你的問題</small>
              <p>{submitted}</p>
            </div>
            <div className="answer">
              <strong>FocusFlow AI</strong>
              <p>{preview || "正在查找課程教材…"}</p>
            </div>
          </div>
        )}
      </div>
      {hasOlder && (
        <button
          className="link"
          disabled={action.busy}
          onClick={() =>
            void action.run(async () => {
              const next = await api.list<Message>(
                root + "/conversations/" + selected + "/messages",
                messageCursor,
                "before",
              );
              const history = historyRef.current;
              prependPosition.current = history ? {height:history.scrollHeight, top:history.scrollTop} : null;
              setMessages((old) =>
                [
                  ...old,
                  ...next.items.filter((m) => !old.some((x) => x.id === m.id)),
                ].sort((a, b) => a.id - b.id),
              );
              setHasOlder(next.next_cursor != null);
              setMessageCursor(
                typeof next.next_cursor === "number"
                  ? next.next_cursor
                  : undefined,
              );
            })
          }
        >
          載入更多對話紀錄
        </button>
      )}
      <form onSubmit={(e) => formAction(e, () => submit())} className="stack">
        {currentSegment && <button type="button" className="secondary" disabled={action.busy||pendingId!=null} onClick={()=>submit(("請解釋這段：「"+currentSegment.text.slice(0,38)+"」").slice(0,50))}>這段在講什麼</button>}
        <label className="field">
          <span>問題（最多 50 字）</span>
          <textarea
            aria-label="問題（最多 50 字）"
            value={question}
            maxLength={50}
            onChange={(e) => setQuestion(e.target.value)}
            required
            disabled={action.busy}
            placeholder="今天想問什麼？"
          />
        </label>
        <div className="row spread">
          <small className="muted">{question.length}/50</small>
          {voiceAvailable && (
            <button
              type="button"
              className="secondary"
              disabled={action.busy}
              onClick={() =>
                void action.run(async () =>
                  setQuestion((await recognizeVoice()).slice(0, 50)),
                )
              }
            >
              語音提問
            </button>
          )}
          <Submit busy={action.busy} disabled={!question.trim() || pendingId != null}>
            提問 <MessageCircle size={17} />
          </Submit>
        </div>
      </form>
    </Card>
  );
}
export function Lesson({
  api,
  session,
  course,
  video,
  initialSeek = 0,
  back,
  changeVideo,
}: {
  api: Api;
  session: Session;
  course: Course;
  video: Video;
  initialSeek?: number;
  back: () => void;
  changeVideo: (video: Video, seconds: number) => void;
}) {
  const root = "/courses/" + course.id,
    path = root + "/videos/" + video.id;
  const [seek, setSeek] = useState<Seek>({ seconds: initialSeek, revision: 0 }),
    [time, setTime] = useState(initialSeek);
  const transcript = useLoad(
    (signal) =>
      api.list<Transcript>(path + "/transcript", undefined, "after", signal),
    [api, path],
  );
  const [segments, setSegments] = useState<Transcript[]>([]),
    [cursor, setCursor] = useState<number | string | null>();
  const mediaAction = useAction();
  const [contextRevision, setContextRevision] = useState(0);
  useEffect(() => {
    if (transcript.data) {
      setSegments(transcript.data.items);
      setCursor(transcript.data.next_cursor);
    }
  }, [transcript.data]);
  useEffect(() => {
    void api.json(path + "/opened", "POST").catch(() => {});
  }, [api, path]);
  const choose = (c: Citation) => {
    if (c.video_id === video.id)
      setSeek((old) => ({
        seconds: c.start_ms / 1000,
        revision: (old?.revision || 0) + 1,
      }));
    else
      void mediaAction.run(async () =>
        changeVideo(
          await api.json<Video>(root + "/videos/" + c.video_id),
          c.start_ms / 1000,
        ),
      );
  };
  return (
    <>
      <Title
        title={video.title}
        subtitle={course.name + " · 課程學習"}
        back={back}
      />
      <Feedback error={mediaAction.error} />
      <div className="study-workspace-banner"><span><Sparkles size={16}/> FOCUSFLOW · AI LEARNING STUDIO</span><div><span><PlayCircle size={15}/> 原始課程</span><span><Clock3 size={15}/> 時間碼回溯</span><span><Sparkles size={15}/> 互動複習</span></div></div>
      <div className="lesson-layout study-workspace">
        <div className="stack">
          <Card title="課程影片">
            <Media
              api={api}
              path={path + "/media"}
              youtube={video.playback_youtube_id || video.youtube_id}
              fallbackLocal={video.source_kind==="local"}
              seek={seek}
              onTime={setTime}
              onProgress={(start, end) =>
                void api
                  .json(path + "/progress", "POST", {
                    start_ms: start,
                    end_ms: end,
                  })
                  .catch(() => {})
              }
            />
          </Card>
          {video.source_kind === "local" && (
            <OfflineDownload
              api={api}
              session={session}
              course={course.id}
              video={video.id}
            />
          )}
          <VideoStudy key={path} api={api} path={path} root={root} choose={choose} contextRevision={contextRevision}/>
          <MultimodalSearch api={api} root={root} choose={choose}/>
          <Card title="同步逐字稿">
            <Feedback error={transcript.error} busy={transcript.loading} />
            {segments.length === 0 && <Empty>尚無逐字稿</Empty>}
            <div className="transcript">
              {segments.map((segment) => (
                <button
                  key={segment.id}
                  className={
                    time * 1000 >= segment.start_ms &&
                    time * 1000 < segment.end_ms
                      ? "active"
                      : ""
                  }
                  onClick={() =>
                    setSeek((old) => ({
                      seconds: segment.start_ms / 1000,
                      revision: (old?.revision || 0) + 1,
                    }))
                  }
                >
                  <strong>{stamp(segment.start_ms)}</strong>
                  <span>{segment.text}</span>
                </button>
              ))}
            </div>
            {cursor != null && (
              <button
                className="link"
                onClick={() =>
                  void mediaAction.run(async () => {
                    const next = await api.list<Transcript>(
                      path + "/transcript",
                      cursor,
                    );
                    setSegments((old) => [
                      ...old,
                      ...next.items.filter(
                        (s) => !old.some((x) => x.id === s.id),
                      ),
                    ]);
                    setCursor(next.next_cursor);
                  })
                }
                disabled={mediaAction.busy}
              >
                載入更多逐字稿
              </button>
            )}
          </Card>
          <QuizPanel api={api} path={path} choose={choose} />
        </div>
        <ChatPanel api={api} root={root} choose={choose} currentSegment={segments.find(s=>time*1000>=s.start_ms&&time*1000<s.end_ms)} onAnswered={()=>setContextRevision(n=>n+1)} />
      </div>
    </>
  );
}

export function ShortsWall({ api }: { api: Api }) {
  return (
    <>
      <Title
        title="短影音牆"
        subtitle="把每個課堂觀念，變成隨時都能複習的精華短片"
      />
      <Pager<Short>
        api={api}
        path="/shorts"
        parameter="cursor"
        empty="目前沒有已發布的短影音"
        render={(items) => <ShortPlayer api={api} items={items} />}
      />
    </>
  );
}
function ShortTile({api,item,onClick}:{api:Api;item:Short;onClick:()=>void}) {
  const [thumbnail,setThumbnail]=useState("");
  useEffect(()=>{const controller=new AbortController();let objectUrl="";if(!item.youtube_id)void api.blob("/courses/"+item.course_id+"/short-assets/"+item.id+"/thumbnail",controller.signal).then(blob=>{if(!controller.signal.aborted){objectUrl=URL.createObjectURL(blob);setThumbnail(objectUrl)}}).catch(()=>{});return()=>{controller.abort();if(objectUrl)URL.revokeObjectURL(objectUrl)}},[api,item.id,item.course_id,item.youtube_id]);
  const source=item.youtube_id&&/^[A-Za-z0-9_-]{11}$/.test(item.youtube_id)?"https://i.ytimg.com/vi/"+item.youtube_id+"/hqdefault.jpg":thumbnail;
  return <button className="short-wall-tile" onClick={onClick}><div>{source?<img src={source} alt="" loading="lazy" />:<PlayCircle size={46}/>}</div><section><strong>{item.title}</strong><small className="muted">{item.course_name}</small>{item.published_at&&<small className="muted">{new Date(item.published_at*1000).toLocaleDateString("zh-TW")}</small>}</section></button>;
}
function ShortPlayer({ api, items }: { api: Api; items: Short[] }) {
  const [index,setIndex]=useState<number|null>(null);
  const dialog=useRef<HTMLDialogElement>(null);
  const item=index===null?undefined:items[index];
  useEffect(()=>{if(item&&!dialog.current?.open)dialog.current?.showModal();else if(!item&&dialog.current?.open)dialog.current?.close()},[item]);
  return <>
    <div className="short-wall-grid">{items.map((short,i)=><ShortTile key={short.id} api={api} item={short} onClick={()=>setIndex(i)}/>)}</div>
    <dialog ref={dialog} className="short-wall-dialog" onCancel={()=>setIndex(null)} onClick={e=>{if(e.target===dialog.current)setIndex(null)}}>
      {item&&<div className="stack">
        <div className="row spread"><div><h2>{item.title}</h2><p className="muted">{item.course_name}</p></div><button className="secondary" aria-label="關閉短影音" onClick={()=>setIndex(null)}>關閉</button></div>
        <Media key={item.id} api={api} path={"/courses/"+item.course_id+"/short-assets/"+item.id+"/media"} youtube={item.youtube_id} vertical/>
        <div className="row spread"><button className="secondary" disabled={index===0} onClick={()=>setIndex(i=>Math.max(0,(i??0)-1))}>上一支</button><span>{(index??0)+1} / {items.length}</span><button className="secondary" disabled={index===items.length-1} onClick={()=>setIndex(i=>Math.min(items.length-1,(i??0)+1))}>下一支</button></div>
      </div>}
    </dialog>
  </>;
}
