import { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  ArrowRight,
  BookOpen,
  Bell,
  Clapperboard,
  GraduationCap,
  LayoutDashboard,
  LogOut,
  Menu,
  PlayCircle,
  Settings,
  Sparkles,
  Users,
  X,
} from "lucide-react";
import {
  Api,
  Course,
  Video,
  User,
  Session,
  Role,
  Notification,
  AdminUser,
  initialBase,
  isNative,
  validateBase,
  label,
  errorText,
} from "./api";
import {
  Card,
  Title,
  Feedback,
  Empty,
  Field,
  Submit,
  Pager,
  useLoad,
  useAction,
  formAction,
} from "./ui";
import { CourseGrid, StudentCourse, Lesson, ShortsWall } from "./student";
import { ManageCourses, ManageCourse } from "./teacher";
import {
  AccountRecovery,
  FullProfile,
  LineBinding,
  Reports,
  Announcement,
} from "./account";
import { OfflineLibrary, Notes } from "./offline";
import {
  saveSession,
  restoreSession,
  clearSession,
  sessionStillActive,
} from "./local";
import { ApiError } from "./api";
import { AdminUserEditor } from "./admin_user";
import { AdminInsights, AdminVideoLibrary } from "./feature_parity";
import "./style.css";

const roles = ["student", "teacher", "admin"] as const;
const Logo = () => (
  <span className="brand">
    <span className="brand-mark">
      <Sparkles size={23} />
    </span>
    FocusFlow<span className="brand-dot">.</span>
  </span>
);

function Login({
  onLogin,
}: {
  onLogin: (base: string, session: Session) => void;
}) {
  const adminEntry = !isNative && new URLSearchParams(window.location.search).get("role") === "admin";
  const [role, setRole] = useState<Role>(adminEntry ? "admin" : "student"),
    [email, setEmail] = useState(""),
    [password, setPassword] = useState(""),
    [name, setName] = useState(""),
    [base, setBase] = useState(initialBase),
    [register, setRegister] = useState(false);
  const [recovery, setRecovery] = useState<"reset" | "activate">();
  const action = useAction();
  async function signIn(path: string, body?: object) {
    const endpoint = isNative ? validateBase(base) : "";
    const session = await new Api(endpoint).json<Session>(path, "POST", body);
    if (isNative) localStorage.setItem("focusflow-api", endpoint);
    onLogin(endpoint, session);
  }
  function submit() {
    const path = register
      ? "/auth/register"
      : role === "admin"
        ? "/auth/admin/login"
        : "/auth/login";
    return signIn(path, register ? { name, email, password } : { role, email, password });
  }
  return (
    <div className="login-layout">
      <div className="login-hero">
        <Logo />
        <div className="hero-art">
          <span className="hero-orbit orbit-1" />
          <span className="hero-orbit orbit-2" />
          <div className="hero-card">
            <Sparkles size={48} />
            <strong>
              學習，
              <br />
              不再有卡關時刻。
            </strong>
            <div className="hero-chips">
              <span>
                <PlayCircle size={16} /> 課程影片
              </span>
              <span>
                <Sparkles size={16} /> AI 即時解惑
              </span>
              <span>
                <Clapperboard size={16} /> 智慧短影音
              </span>
            </div>
          </div>
        </div>
        <p className="eyebrow">YOUR LEARNING COMPANION</p>
        <h1>
          每一堂課，
          <br />
          都值得好好理解。
        </h1>
        <p>讓 AI 成為你的學習助手，從教材到問答、練習、複習，一站完成。</p>
      </div>
      <div className="login-panel">
        <div className="login-inner">
          <div className="mobile-brand">
            <Logo />
          </div>
          <p className="eyebrow">WELCOME TO FOCUSFLOW</p>
          <h1>{adminEntry ? "管理員登入" : register ? "建立學生帳號" : "歡迎回來"}</h1>
          <p className="muted">登入 FocusFlow，開始你的學習旅程。</p>
          {recovery ? (
            <AccountRecovery
              api={new Api(isNative ? base : "")}
              mode={recovery}
              onSession={(s) => onLogin(isNative ? validateBase(base) : "", s)}
              back={() => setRecovery(undefined)}
            />
          ) : (
            <>
              {!register && (
                <div className="role-picker">
                  {roles.filter(value => !adminEntry || value === "admin").map((value) => (
                    <button
                      key={value}
                      className={role === value ? "selected" : ""}
                      onClick={() => setRole(value)}
                    >
                      {label(value)}
                    </button>
                  ))}
                </div>
              )}
              <form
                className="stack"
                onSubmit={(e) => formAction(e, () => void action.run(submit))}
              >
                {isNative && (
                  <Field
                    label="伺服器 HTTPS 網址"
                    value={base}
                    onChange={setBase}
                    type="url"
                  />
                )}
                {register && (
                  <Field label="姓名" value={name} onChange={setName} />
                )}
                <Field
                  label="Email"
                  value={email}
                  onChange={setEmail}
                  type="email"
                />
                <Field
                  label="密碼"
                  type="password"
                  value={password}
                  onChange={setPassword}
                />
                <Feedback {...action} />
                <Submit busy={action.busy}>
                  {register ? "註冊並登入" : "登入"} <ArrowRight size={18} />
                </Submit>
                {!register && !adminEntry && (
                  <button
                    className="secondary"
                    type="button"
                    disabled={action.busy}
                    onClick={() => void action.run(() => signIn("/auth/demo-login"))}
                  >
                    Demo 試用
                  </button>
                )}
              </form>
              {!adminEntry && <button
                className="link"
                onClick={() => {
                  setRegister((v) => !v);
                  setRole("student");
                }}
              >
                {register ? "返回登入" : "學生自助註冊"}
              </button>}
              {adminEntry && <a href="/app/">返回一般登入</a>}
              <div className="row wrap">
                <button
                  className="link"
                  onClick={() => {
                    if (isNative) {
                      try {
                        validateBase(base);
                      } catch (e) {
                        void action.run(async () => {
                          throw e;
                        });
                        return;
                      }
                    }
                    setRecovery("reset");
                  }}
                >
                  忘記密碼
                </button>
                <button
                  className="link"
                  onClick={() => {
                    if (isNative) {
                      try {
                        validateBase(base);
                      } catch (e) {
                        void action.run(async () => {
                          throw e;
                        });
                        return;
                      }
                    }
                    setRecovery("activate");
                  }}
                >
                  啟用受邀帳號
                </button>
              </div>
            </>
          )}
          <p className="footnote">
            同一個 FocusFlow 帳號可在網頁與 Android App 使用。
          </p>
          {!isNative && (
            <a className="link" href="/download.apk">
              下載 Android APK
            </a>
          )}
        </div>
      </div>
    </div>
  );
}

type DashboardData = {
  courses: number;
  videos?: number;
  completed?: number;
  questions_today?: number;
  questions_limit?: number;
  published?: number;
  enrollments?: number;
  questions?: number;
  unread: number;
  users?: Record<string, number>;
  video_status?: Record<string, number>;
  services?: Record<string, string>;
  recent_events?: {
    id: number;
    action: string;
    actor: string;
    created_at: number;
  }[];
};
function Dashboard({
  api,
  user,
  navigate,
}: {
  api: Api;
  user: User;
  navigate: (page: string) => void;
}) {
  const result = useLoad(
    (signal) => api.json<DashboardData>("/dashboard", "GET", undefined, signal),
    [api],
  );
  const d = result.data;
  const stats =
    user.role === "student"
      ? [
          ["我的課程", d?.courses],
          ["已完成影片", d?.completed],
          [
            "今日提問",
            d ? d.questions_today + " / " + d.questions_limit : undefined,
          ],
          ["未讀通知", d?.unread],
        ]
      : [
          ["管理課程", d?.courses],
          ["已發布課程", d?.published],
          ["修課人數", d?.enrollments],
          ["累計問答", d?.questions],
        ];
  const features =
    user.role === "student"
      ? [
          {
            title: "我的課程",
            description: "課程影片、AI 互動教室、實驗室與反轉教室",
            icon: BookOpen,
            page: "courses",
          },
          {
            title: "短影音牆",
            description: "快速掌握每堂課的重點",
            icon: Clapperboard,
            page: "shorts",
          },
          {
            title: "通知中心",
            description: "課程更新與學習消息",
            icon: Bell,
            page: "notifications",
          },
        ]
      : [
          {
            title: "課程管理",
            description: "管理教材、修課與 AI 教學短片",
            icon: BookOpen,
            page: "courses",
          },
          {
            title: "通知中心",
            description: "查看最新的系統與課程消息",
            icon: Bell,
            page: "notifications",
          },
          ...(user.role === "admin"
            ? [
                {
                  title: "帳號管理",
                  description: "管理學生及教師帳號",
                  icon: Users,
                  page: "users",
                },
              ]
            : []),
        ];
  return (
    <>
      <div className="welcome">
        <div>
          <p className="eyebrow">{label(user.role)}工作台 · LEARNING SPACE</p>
          <h1>你好，{user.name}</h1>
          <p>
            {user.role === "student"
              ? "今天想複習什麼？從課程開始你的學習。"
              : "今天也讓每個學生的學習更有效率。"}
          </p>
          <button className="light-button" onClick={() => navigate("courses")}>
            {user.role === "student" ? "我的課程" : "課程管理"}{" "}
            <ArrowRight size={18} />
          </button>
        </div>
        <div className="welcome-art">
          <BookOpen size={108} strokeWidth={0.75} />
          <Sparkles className="art-star" size={39} />
        </div>
      </div>
      <Feedback error={result.error} busy={result.loading} />
      <div className="stats">
        {stats.map(([name, value]) => (
          <Card key={name}>
            <span className="muted">{name}</span>
            <div className="stat-value">{value ?? "—"}</div>
          </Card>
        ))}
      </div>
      {user.role !== "student" && d?.video_status && (
        <Card title="教材處理狀態">
          <div className="row wrap">
            {Object.entries(d.video_status).map(([status, count]) => (
              <span className="tag" key={status}>
                {label(status)}：{count}
              </span>
            ))}
          </div>
        </Card>
      )}
      {user.role === "admin" && d?.services && (
        <div className="two-col">
          <Card title="服務狀態">
            {Object.entries(d.services).map(([name, status]) => (
              <div className="row spread" key={name}>
                <strong>{name}</strong>
                <span className="tag">{status}</span>
              </div>
            ))}
          </Card>
          <Card title="帳號統計">
            {Object.entries(d.users || {}).map(([role, count]) => (
              <div className="row spread" key={role}>
                <strong>{label(role)}</strong>
                <span>{count}</span>
              </div>
            ))}
          </Card>
        </div>
      )}
      {user.role === "admin" && d?.recent_events && (
        <Card title="近期稽核紀錄">
          {d.recent_events.map((item) => (
            <div key={item.id} className="data-row">
              <strong>{item.action}</strong>
              <p>
                {item.actor} ·{" "}
                {new Date(item.created_at * 1000).toLocaleString("zh-TW")}
              </p>
            </div>
          ))}
        </Card>
      )}
      <h2 className="section-title">探索功能</h2>
      <div className="feature-grid">
        {features.map(({ title, description, icon: Icon, page }) => (
          <button className="feature" key={page} onClick={() => navigate(page)}>
            <span className="feature-icon">
              <Icon size={25} />
            </span>
            <h3>{title}</h3>
            <p>{description}</p>
            <ArrowRight size={19} className="feature-arrow" />
          </button>
        ))}
      </div>
    </>
  );
}
function Notifications({
  api,
  user,
  onOpen,
}: {
  api: Api;
  user: User;
  onOpen: (n: Notification) => void;
}) {
  const action = useAction();
  const [refresh, setRefresh] = useState(0);
  return (
    <>
      <Title title="通知中心" />
      {user.role === "admin" && <Announcement api={api} />}
      <button
        className="secondary"
        disabled={action.busy}
        onClick={() =>
          void action.run(async () => {
            await api.json("/notifications/read-all", "POST");
            setRefresh((r) => r + 1);
          })
        }
      >
        全部標為已讀
      </button>
      <Feedback {...action} />
      <Card>
        <Pager<Notification>
          key={refresh}
          api={api}
          path="/notifications"
          parameter="before"
          render={(items) => (
            <div className="stack">
              {items.map((n) => (
                <button
                  className="list-button"
                  key={n.id}
                  onClick={() =>
                    void action.run(async () => {
                      await api.json(
                        "/notifications/" + n.id + "/read",
                        "POST",
                      );
                      setRefresh((r) => r + 1);
                      onOpen(n);
                    })
                  }
                >
                  <span className="feature-icon">
                    <Bell />
                  </span>
                  <div>
                    <strong>
                      {n.title} {!n.read_at && <span className="unread-dot" />}
                    </strong>
                    <p>{n.body}</p>
                  </div>
                </button>
              ))}
            </div>
          )}
        />
      </Card>
    </>
  );
}
function AdminUsers({ api, user }: { api: Api; user: User }) {
  const [refresh, setRefresh] = useState(0),
    [search, setSearch] = useState(""),
    [query, setQuery] = useState(""),
    [role, setRole] = useState<Role>("student"),
    [name, setName] = useState(""),
    [email, setEmail] = useState(""),
    [password, setPassword] = useState("");
  const action = useAction();
  return (
    <>
      <Title title="帳號管理" />
      <Card title="建立帳號">
        <form
          className="stack"
          onSubmit={(e) =>
            formAction(
              e,
              () =>
                void action.run(async () => {
                  await api.json("/admin/users", "POST", {
                    role,
                    name,
                    email,
                    password,
                  });
                  setName("");
                  setEmail("");
                  setPassword("");
                  setRefresh((x) => x + 1);
                }, "帳號已建立"),
            )
          }
        >
          <div className="two-col">
            <Field label="姓名" value={name} onChange={setName} />
            <Field
              label="Email"
              type="email"
              value={email}
              onChange={setEmail}
            />
          </div>
          <div className="two-col">
            <Field
              label="初始密碼"
              type="password"
              value={password}
              onChange={setPassword}
            />
            <label className="field">
              <span>角色</span>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value as Role)}
              >
                {roles.map((r) => (
                  <option value={r} key={r}>
                    {label(r)}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <Submit busy={action.busy}>建立帳號</Submit>
        </form>
        <Feedback {...action} />
      </Card>
      <Card title="使用者列表">
        <form
          className="row"
          onSubmit={(e) => formAction(e, () => setQuery(search))}
        >
          <input
            aria-label="搜尋帳號"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="搜尋姓名或 Email"
          />
          <Submit>搜尋</Submit>
        </form>
        <Pager<AdminUser>
          key={query + ":" + refresh}
          api={api}
          path={"/admin/users?search=" + encodeURIComponent(query)}
          render={(items) => (
            <div className="stack">
              {items.map((u) => (
                <AdminUserEditor
                  key={u.id}
                  api={api}
                  item={u}
                  actor={user}
                  reload={() => setRefresh((r) => r + 1)}
                />
              ))}
            </div>
          )}
        />
      </Card>
    </>
  );
}

function Workspace({
  base,
  session,
  onLogout,
  onUser,
}: {
  base: string;
  session: Session;
  onLogout: () => void;
  onUser: (u: Partial<Session> & { user: User }) => void;
}) {
  const [page, setPage] = useState("home"),
    [course, setCourse] = useState<Course>(),
    [video, setVideo] = useState<Video>(),
    [initialSeek, setInitialSeek] = useState(0),
    [menu, setMenu] = useState(false);
  const user = session.user;
  const api = useMemo(
    () => new Api(base, session.access_token, onLogout),
    [base, session.access_token, onLogout],
  );
  const action = useAction();
  useEffect(() => {
    if (user.role !== "student") return;
    const params = new URLSearchParams(window.location.search);
    if(params.get("line_callback")==="1") {
      const code=params.get("code"),oauthState=params.get("state");
      window.history.replaceState(null,"",window.location.pathname);
      setPage("line");
      if(code&&oauthState)void action.run(async()=>{await api.json("/line/login/complete","POST",{code,state:oauthState});setPage("home");setTimeout(()=>setPage("line"),0);},"LINE 帳號已綁定");
      else void action.run(async()=>{throw new Error("LINE 授權未完成")});
      return;
    }
    const courseId = Number(params.get("course"));
    const videoId = Number(params.get("video"));
    const seconds = Number(params.get("t") || 0);
    if (!Number.isSafeInteger(courseId) || courseId <= 0 || !Number.isSafeInteger(videoId) || videoId <= 0 || !Number.isFinite(seconds) || seconds < 0) return;
    const controller = new AbortController();
    void (async () => {
      try {
        const [selectedCourse, selectedVideo] = await Promise.all([
          api.json<Course>("/courses/" + courseId, "GET", undefined, controller.signal),
          api.json<Video>("/courses/" + courseId + "/videos/" + videoId, "GET", undefined, controller.signal),
        ]);
        if (controller.signal.aborted) return;
        setCourse(selectedCourse);
        setVideo(selectedVideo);
        setInitialSeek(Math.min(seconds, (selectedVideo.duration_ms || 0) / 1000 || seconds));
        setPage("courses");
        window.history.replaceState(null, "", window.location.pathname);
      } catch (error) {
        if (!controller.signal.aborted) {
          window.history.replaceState(null, "", window.location.pathname);
          void action.run(async () => { throw error; });
        }
      }
    })();
    return () => controller.abort();
  }, [api, user.role]);
  function navigate(next: string) {
    setPage(next);
    setCourse(undefined);
    setVideo(undefined);
    setMenu(false);
  }
  const nav = [
    { page: "home", title: "工作台", icon: LayoutDashboard },
    {
      page: "courses",
      title: user.role === "student" ? "我的課程" : "課程管理",
      icon: BookOpen,
    },
    ...(user.role === "student"
      ? [
          { page: "shorts", title: "短影音牆", icon: Clapperboard },
          { page: "offline", title: "離線教材", icon: BookOpen },
          { page: "notes", title: "離線筆記", icon: BookOpen },
          { page: "line", title: "LINE 助教", icon: Sparkles },
        ]
      : []),
    ...(user.role === "admin"
      ? [{ page: "users", title: "帳號管理", icon: Users }, { page: "video-library", title: "全站影片", icon: PlayCircle }, {page:"insights",title:"使用統計",icon:Activity}]
      : []),
    {
      page: "reports",
      title: user.role === "admin" ? "問題回報管理" : "問題回報",
      icon: Activity,
    },
    { page: "notifications", title: "通知中心", icon: Bell },
    { page: "profile", title: "個人資料", icon: Settings },
  ];
  const choose = (c: Course) => {
    setCourse(c);
    setVideo(undefined);
  };
  const open = (v: Video, seconds = 0) => {
    setVideo(v);
    setInitialSeek(seconds);
  };
  const logout = () =>
    void action.run(async () => {
      try {
        await api.json("/auth/logout", "POST");
      } finally {
        onLogout();
      }
    });
  return (
    <div className="app-shell">
      <aside className={"sidebar " + (menu ? "open" : "")}>
        <button className="brand-button" onClick={() => navigate("home")}>
          <Logo />
        </button>
        <div className="nav-caption">工作空間</div>
        <nav>
          {nav.map(({ page: id, title, icon: Icon }) => (
            <button
              key={id}
              className={page === id ? "active" : ""}
              onClick={() => navigate(id)}
            >
              <Icon size={20} />
              {title}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="avatar">{user.name.slice(0, 1)}</div>
          <div className="sidebar-person">
            <strong>{user.name}</strong>
            <small>{label(user.role)}</small>
          </div>
          <button
            className="icon-button"
            aria-label="登出"
            disabled={action.busy}
            onClick={logout}
          >
            <LogOut size={19} />
          </button>
        </div>
      </aside>
      {menu && (
        <button
          className="overlay"
          aria-label="關閉選單"
          onClick={() => setMenu(false)}
        />
      )}
      <div className="main-shell">
        <header className="topbar">
          <button
            className="icon-button mobile-menu"
            aria-label="選單"
            onClick={() => setMenu((v) => !v)}
          >
            {menu ? <X /> : <Menu />}
          </button>
          <span className="topbar-title">
            <GraduationCap size={20} />{" "}
            {nav.find((n) => n.page === page)?.title}
          </span>
          <div className="row">
            <span className="tag">{label(user.role)}</span>
            <button
              className="icon-button"
              aria-label="通知"
              onClick={() => navigate("notifications")}
            >
              <Bell size={21} />
            </button>
          </div>
        </header>
        <main className="content">
          <Feedback error={action.error} />
          {page === "home" ? (
            <Dashboard api={api} user={user} navigate={navigate} />
          ) : page === "courses" ? (
            user.role === "student" ? (
              course ? (
                video ? (
                  <Lesson
                    key={course.id + ":" + video.id}
                    api={api}
                    session={session}
                    course={course}
                    video={video}
                    initialSeek={initialSeek}
                    back={() => setVideo(undefined)}
                    changeVideo={open}
                  />
                ) : (
                  <StudentCourse
                    key={course.id}
                    api={api}
                    course={course}
                    back={() => setCourse(undefined)}
                    open={open}
                  />
                )
              ) : (
                <>
                  <Title title="我的課程" subtitle="找到屬於自己的學習節奏" />
                  <CourseGrid api={api} choose={choose} />
                </>
              )
            ) : course ? (
              <ManageCourse
                key={course.id}
                api={api}
                course={course}
                onUpdate={setCourse}
                back={() => setCourse(undefined)}
              />
            ) : (
              <ManageCourses api={api} choose={choose} />
            )
          ) : page === "shorts" && user.role === "student" ? (
            <ShortsWall api={api} />
          ) : page === "users" && user.role === "admin" ? (
            <AdminUsers api={api} user={user} />
          ) : page === "video-library" && user.role === "admin" ? (
            <AdminVideoLibrary api={api}/>
          ) : page === "insights" && user.role === "admin" ? (
            <AdminInsights api={api}/>
          ) : page === "notifications" ? (
            <Notifications
              api={api}
              user={user}
              onOpen={(n) => {
                if (n.course_id)
                  void action.run(async () => {
                    const c = await api.json<Course>("/courses/" + n.course_id);
                    navigate("courses");
                    setCourse(c);
                    if (
                      n.kind === "video_ready" &&
                      n.target_id &&
                      user.role === "student"
                    )
                      open(
                        await api.json<Video>(
                          "/courses/" + c.id + "/videos/" + n.target_id,
                        ),
                      );
                  });
              }}
            />
          ) : page === "profile" ? (
            <FullProfile api={api} user={user} onUpdate={onUser} />
          ) : page === "reports" ? (
            <Reports api={api} user={user} />
          ) : page === "line" && user.role === "student" ? (
            <LineBinding api={api} />
          ) : page === "notes" && user.role === "student" ? (
            <Notes api={api} session={session} />
          ) : page === "offline" && user.role === "student" ? (
            <OfflineLibrary api={api} session={session} />
          ) : (
            <Empty />
          )}
        </main>
        <footer className="app-footer">FocusFlow · AI-powered learning</footer>
      </div>
    </div>
  );
}
function App() {
  const [state, setState] = useState<{ base: string; session: Session } | null>(
    null,
  );
  const [loading, setLoading] = useState(true),
    [error, setError] = useState("");
  const logout = useMemo(
    () => () => {
      if (state) void clearSession(state.base, state.session).catch(() => {});
      setState((old) => (old === state ? null : old));
    },
    [state],
  );
  useEffect(() => {
    let active = true;
    void restoreSession()
      .then(async (stored) => {
        if (!stored) return;
        try {
          const user = await new Api(
            stored.base,
            stored.session.access_token,
          ).json<User>(
            "/auth/me",
            "GET",
            undefined,
            AbortSignal.timeout(10000),
          );
          stored.session.user = user;
          await saveSession(stored.base, stored.session);
        } catch (e) {
          if (e instanceof ApiError && [401, 403].includes(e.status)) {
            await clearSession();
            return;
          }
          if (
            stored.session.user.role !== "student" ||
            (e instanceof ApiError && e.status < 500)
          )
            return;
        }
        if (active && (new URLSearchParams(window.location.search).get("role")!=="admin" || stored.session.user.role==="admin")) setState(stored);
      })
      .catch((e) => setError(errorText(e)))
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);
  useEffect(() => {
    if (!state) return;
    const check = () => {
      if (Date.now() >= state.session.expires_at * 1000) logout();
      else
        void sessionStillActive(state.base, state.session)
          .then((ok) => {
            if (!ok) setState((old) => (old === state ? null : old));
          })
          .catch(() => {});
    };
    const timer = setInterval(check, 3000);
    const online = () => {
      void new Api(state.base, state.session.access_token, logout)
        .json("/auth/me")
        .catch(() => {});
    };
    window.addEventListener("online", online);
    return () => {
      clearInterval(timer);
      window.removeEventListener("online", online);
    };
  }, [state, logout]);
  async function apply(base: string, session: Session) {
    try {
      await saveSession(base, session);
      setState({ base, session });
      setError("");
    } catch (e) {
      setError(errorText(e));
    }
  }
  if (loading)
    return (
      <main className="content">
        <Feedback busy />
      </main>
    );
  return (
    <>
      {error && <Feedback error={error} />}{" "}
      {state ? (
        <Workspace
          key={state.session.access_token}
          base={state.base}
          session={state.session}
          onLogout={logout}
          onUser={(u) => void apply(state.base, { ...state.session, ...u })}
        />
      ) : (
        <Login onLogin={(base, session) => void apply(base, session)} />
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
if (
  !isNative &&
  "serviceWorker" in navigator &&
  location.pathname.startsWith("/app/")
) {
  void navigator.serviceWorker
    .register("./sw.js", { scope: "./" })
    .catch(() => {});
}
