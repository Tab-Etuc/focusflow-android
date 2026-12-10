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
  const [role, setRole] = useState<Role>("student"),
    [email, setEmail] = useState(""),
    [password, setPassword] = useState(""),
    [name, setName] = useState(""),
    [base, setBase] = useState(initialBase),
    [register, setRegister] = useState(false);
  const action = useAction();
  async function submit() {
    const endpoint = isNative ? validateBase(base) : "";
    const api = new Api(endpoint);
    const session = await api.json<Session>(
      register
        ? "/auth/register"
        : role === "admin"
          ? "/auth/admin/login"
          : "/auth/login",
      "POST",
      register ? { name, email, password } : { role, email, password },
    );
    if (isNative) localStorage.setItem("focusflow-api", endpoint);
    onLogin(endpoint, session);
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
          <h1>{register ? "建立學生帳號" : "歡迎回來"}</h1>
          <p className="muted">登入 FocusFlow，開始你的學習旅程。</p>
          {!register && (
            <div className="role-picker">
              {roles.map((value) => (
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
            {register && <Field label="姓名" value={name} onChange={setName} />}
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
          </form>
          <button
            className="link"
            onClick={() => {
              setRegister((v) => !v);
              setRole("student");
            }}
          >
            {register ? "返回登入" : "學生自助註冊"}
          </button>
          <p className="footnote">
            同一個 FocusFlow 帳號可在網頁與 Android App 使用。
          </p>
          {!isNative && (
            <a className="link" href="/download-shared.apk">
              下載跨平台 Android APK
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
            description: "從課程影片開始今天的學習",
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
function Notifications({ api }: { api: Api }) {
  const action = useAction();
  const [refresh, setRefresh] = useState(0);
  return (
    <>
      <Title title="通知中心" />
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
function Profile({
  api,
  user,
  onUser,
}: {
  api: Api;
  user: User;
  onUser: (u: User) => void;
}) {
  const [name, setName] = useState(user.name);
  const action = useAction();
  return (
    <>
      <Title title="個人資料" />
      <Card title="帳號資訊">
        <form
          className="stack"
          onSubmit={(e) =>
            formAction(
              e,
              () =>
                void action.run(async () => {
                  const data = await api.json<{ user: User }>(
                    "/me/profile",
                    "PATCH",
                    { name },
                  );
                  onUser(data.user);
                }, "個人資料已更新"),
            )
          }
        >
          <Field label="姓名" value={name} onChange={setName} />
          <p className="muted">
            {user.email} · {label(user.role)}
          </p>
          <Submit busy={action.busy}>儲存</Submit>
        </form>
        <Feedback {...action} />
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
                <div className="row spread data-row" key={u.id}>
                  <div>
                    <strong>{u.name}</strong>
                    <p>
                      {u.email} · {label(u.role)} · {u.active ? "啟用" : "停用"}
                    </p>
                  </div>
                  <button
                    disabled={u.id === user.id || action.busy}
                    className="secondary"
                    onClick={() =>
                      void action.run(async () => {
                        await api.json("/admin/users/" + u.id, "PATCH", {
                          active: !u.active,
                        });
                        setRefresh((r) => r + 1);
                      })
                    }
                  >
                    {u.active ? "停用" : "啟用"}
                  </button>
                </div>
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
  onUser: (u: User) => void;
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
      ? [{ page: "shorts", title: "短影音牆", icon: Clapperboard }]
      : []),
    ...(user.role === "admin"
      ? [{ page: "users", title: "帳號管理", icon: Users }]
      : []),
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
      await api.json("/auth/logout", "POST");
      onLogout();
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
          ) : page === "notifications" ? (
            <Notifications api={api} />
          ) : page === "profile" ? (
            <Profile api={api} user={user} onUser={onUser} />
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
  const logout = useMemo(() => () => setState(null), []);
  return state ? (
    <Workspace
      key={state.session.access_token}
      base={state.base}
      session={state.session}
      onLogout={logout}
      onUser={(u) =>
        setState((old) =>
          old ? { ...old, session: { ...old.session, user: u } } : null,
        )
      }
    />
  ) : (
    <Login onLogin={(base, session) => setState({ base, session })} />
  );
}
createRoot(document.getElementById("root")!).render(<App />);
