import { useState, useEffect } from "react";
import QRCode from "qrcode";
import { Api, User, Session, Course, label, isNative } from "./api";
import {
  Card,
  Title,
  Feedback,
  Field,
  Submit,
  Pager,
  useLoad,
  useAction,
  formAction,
} from "./ui";

export function PrivateImage({
  api,
  path,
  alt,
}: {
  api: Api;
  path: string;
  alt: string;
}) {
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    let objectUrl = "";
    setUrl("");
    setError("");
    api
      .blob(path, controller.signal)
      .then((blob) => {
        if (!controller.signal.aborted) {
          objectUrl = URL.createObjectURL(blob);
          setUrl(objectUrl);
        }
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [api, path]);
  return url ? (
    <img className="private-image" src={url} alt={alt} />
  ) : (
    <Feedback error={error} busy={!error} />
  );
}

export function AccountRecovery({
  api,
  onSession,
  back,
  mode,
}: {
  api: Api;
  onSession: (s: Session) => void;
  back: () => void;
  mode: "reset" | "activate";
}) {
  const [email, setEmail] = useState(""),
    [code, setCode] = useState(""),
    [password, setPassword] = useState("");
  const action = useAction();
  return (
    <Card title={mode === "reset" ? "重設密碼" : "啟用受邀帳號"}>
      {mode === "reset" && (
        <>
          <Field label="Email" type="email" value={email} onChange={setEmail} />
          <button
            className="secondary"
            disabled={action.busy || !email}
            onClick={() =>
              void action.run(async () => {
                await api.json("/auth/reset/request", "POST", { email });
              }, "若帳號存在，已送出驗證碼")
            }
          >
            寄送驗證碼
          </button>
        </>
      )}
      <form
        className="stack"
        onSubmit={(e) =>
          formAction(
            e,
            () =>
              void action.run(async () => {
                if (mode === "activate")
                  onSession(
                    await api.json<Session>("/auth/activate", "POST", {
                      code,
                      password,
                    }),
                  );
                else {
                  await api.json("/auth/reset/confirm", "POST", {
                    email,
                    code,
                    new_password: password,
                  });
                  back();
                }
              }),
          )
        }
      >
        <Field
          label={mode === "reset" ? "六位驗證碼" : "邀請碼"}
          value={code}
          onChange={setCode}
        />
        <Field
          label="新密碼"
          type="password"
          value={password}
          onChange={setPassword}
        />
        <Submit busy={action.busy} disabled={password.length < 8 || !code}>
          {" "}
          {mode === "reset" ? "重設密碼" : "啟用並登入"}
        </Submit>
      </form>
      <Feedback {...action} />
      <button className="link" onClick={back}>
        返回登入
      </button>
    </Card>
  );
}
export function FullProfile({
  api,
  user,
  onUpdate,
}: {
  api: Api;
  user: User;
  onUpdate: (u: Partial<Session> & { user: User }) => void;
}) {
  const [name, setName] = useState(user.name),
    [email, setEmail] = useState(user.email),
    [current, setCurrent] = useState(""),
    [password, setPassword] = useState(""),
    [file, setFile] = useState<File>();
  const action = useAction();
  const resource = useLoad(
    (signal) =>
      api.json<User & { has_avatar: boolean }>(
        "/me/profile",
        "GET",
        undefined,
        signal,
      ),
    [api],
  );
  const [avatarVersion, setAvatarVersion] = useState(0);
  return (
    <>
      <Title title="個人資料" />
      <Card title="頭像">
        <Feedback error={resource.error} busy={resource.loading} />
        {resource.data?.has_avatar && (
          <PrivateImage
            key={avatarVersion}
            api={api}
            path="/me/avatar"
            alt="個人頭像"
          />
        )}
        <label className="field">
          <span>選擇頭像（1 MiB 以內）</span>
          <input
            type="file"
            accept="image/jpeg,image/png,image/webp"
            onChange={(e) => setFile(e.target.files?.[0])}
          />
        </label>
        <div className="row wrap">
          <button
            className="secondary"
            disabled={!file || action.busy}
            onClick={() =>
              void action.run(async () => {
                if (!file || file.size > 1048576)
                  throw new Error("頭像須小於 1 MiB");
                const form = new FormData();
                form.append("file", file);
                await api.form("/me/avatar", "PUT", form);
                setFile(undefined);
                setAvatarVersion((v) => v + 1);
                resource.reload();
              }, "頭像已更新")
            }
          >
            更新頭像
          </button>
          {resource.data?.has_avatar && (
            <button
              className="secondary"
              disabled={action.busy}
              onClick={() =>
                void action.run(async () => {
                  await api.json("/me/avatar", "DELETE");
                  resource.reload();
                }, "頭像已移除")
              }
            >
              移除頭像
            </button>
          )}
        </div>
      </Card>
      <Card title="帳號與安全">
        <form
          className="stack"
          onSubmit={(e) =>
            formAction(
              e,
              () =>
                void action.run(async () => {
                  const body: Record<string, string> = {};
                  if (name !== user.name) body.name = name;
                  if (email !== user.email) body.email = email;
                  if (password) body.new_password = password;
                  if (current) body.current_password = current;
                  const data = await api.json<
                    Partial<Session> & { user: User }
                  >("/me/profile", "PATCH", body);
                  setCurrent("");
                  setPassword("");
                  onUpdate(data);
                }, "個人資料已更新"),
            )
          }
        >
          <Field label="姓名" value={name} onChange={setName} />
          <Field label="Email" type="email" value={email} onChange={setEmail} />
          <Field
            label="目前密碼（變更 Email 或密碼時必填）"
            type="password"
            required={false}
            value={current}
            onChange={setCurrent}
          />
          <Field
            label="新密碼（選填）"
            type="password"
            required={false}
            value={password}
            onChange={setPassword}
          />
          <Submit
            busy={action.busy}
            disabled={name === user.name && email === user.email && !password}
          >
            儲存
          </Submit>
        </form>
        <Feedback {...action} />
      </Card>
    </>
  );
}

export function LineBinding({ api, courseId }: { api: Api; courseId?: number }) {
  const state = useLoad(
    (signal) =>
      api.json<{ linked: boolean; course_id: number | null; configured: boolean; demo: boolean; login_configured:boolean; rich_menu_configured:boolean }>(
        "/line/binding",
        "GET",
        undefined,
        signal,
      ),
    [api],
  );
  const courses = useLoad(
    (signal) => api.list<Course>("/courses", undefined, "after", signal),
    [api],
  );
  const [course, setCourse] = useState(courseId ? String(courseId) : ""),
    [code, setCode] = useState<{
      message: string;
      url: string | null;
      expires_at: number;
    }>();
  const action = useAction();
  const [qr, setQr] = useState("");
  useEffect(() => {
    let live = true;
    setQr("");
    if (code?.url)
      void QRCode.toDataURL(code.url, { width: 220, margin: 2 })
        .then((url) => {
          if (live) setQr(url);
        })
        .catch(() => {});
    return () => {
      live = false;
    };
  }, [code]);
  return (
    <>
      {!courseId && <Title title="LINE 助教" subtitle="與 App 共用課程問答與每日額度" />}
      <Card title="帳號綁定">
        <Feedback
          error={state.error || courses.error}
          busy={state.loading || courses.loading}
        />
        <p>{state.data?.linked ? "已綁定 LINE 帳號" : "尚未綁定"}</p>
        {state.data && !state.data.configured && <p className="muted">LINE 助教已內建，服務憑證尚未設定。網頁課程問答仍可使用。</p>}
        {state.data?.demo && <p className="muted">請註冊自己的學生帳號後綁定 LINE。</p>}
        <p className="muted">LINE Login：{state.data?.login_configured?"已設定":"API 尚未配置"} · 圖文選單：{state.data?.rich_menu_configured?"已設定":"API 尚未配置"}</p>
        <button className="secondary" disabled={action.busy||!state.data?.login_configured||state.data.demo||isNative} onClick={()=>{if(window.confirm("以 LINE Login 連結帳號，並允許更新既有綁定？"))void action.run(async()=>{const result=await api.json<{url:string}>("/line/login/start","POST",{course_id:course?Number(course):null,replace_existing:true});const url=new URL(result.url);if(url.origin!=="https://access.line.me")throw new Error("無效的 LINE 授權網址");window.location.assign(url.toString());})}}>使用 LINE Login 綁定</button>
        <label className="field">
          <span>指定課程（選填）</span>
          <select value={course} disabled={!!courseId} onChange={(e) => setCourse(e.target.value)}>
            <option value="">稍後選擇</option>
            {courses.data?.items.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        <button
          className="primary"
          disabled={action.busy || !state.data?.configured || state.data.demo}
          onClick={() =>
            void action.run(async () =>
              setCode(
                await api.json(
                  "/line/bind-code",
                  "POST",
                  course ? { course_id: Number(course) } : {},
                ),
              ),
            )
          }
        >
          產生一次性綁定碼
        </button>
        {code && (
          <div className="stack">
            <strong>{code.message}</strong>
            <p>
              有效至{" "}
              {new Date(code.expires_at * 1000).toLocaleTimeString("zh-TW")}
            </p>
            {qr && (
              <img className="binding-qr" src={qr} alt="LINE 綁定 QR Code" />
            )}
            {code.url && (
              <a href={code.url} target="_blank" rel="noreferrer">
                開啟 LINE 進行綁定
              </a>
            )}
            <button
              className="secondary"
              onClick={() =>
                void action.run(
                  async () => navigator.clipboard.writeText(code.message),
                  "已複製",
                )
              }
            >
              複製綁定訊息
            </button>
          </div>
        )}
        <div className="row">
          <button className="secondary" onClick={state.reload}>
            更新綁定狀態
          </button>
          {state.data?.linked && (
            <button
              className="secondary"
              disabled={action.busy}
              onClick={() =>
                void action.run(async () => {
                  await api.json("/line/binding", "DELETE");
                  setCode(undefined);
                  state.reload();
                }, "已解除綁定")
              }
            >
              解除綁定
            </button>
          )}
        </div>
        <Feedback {...action} />
      </Card>
    </>
  );
}

type Report = {
  id: number;
  category: string;
  severity: string;
  description: string;
  status: string;
  note: string;
  images?: number[];
};
const severities = ["low", "medium", "high", "critical"];
const statuses = ["open", "processing", "resolved", "closed"];
function ReportCard({
  api,
  item,
  admin,
  reload,
}: {
  api: Api;
  item: Report;
  admin: boolean;
  reload: () => void;
}) {
  const [open, setOpen] = useState(false),
    [status, setStatus] = useState(item.status),
    [note, setNote] = useState(item.note || "");
  const action = useAction();
  return (
    <Card title={item.category}>
      <p>{item.description}</p>
      <p className="muted">
        {item.severity} · {label(item.status)}
      </p>
      <button className="secondary" onClick={() => setOpen((v) => !v)}>
        {open ? "收合" : "查看詳細"}
      </button>
      {open && <ReportDetail api={api} id={item.id} />}
      {admin && (
        <>
          <label className="field">
            <span>處理狀態</span>
            <select value={status} onChange={(e) => setStatus(e.target.value)}>
              {statuses.map((s) => (
                <option key={s} value={s}>
                  {label(s)}
                </option>
              ))}
            </select>
          </label>
          <Field
            label="處理備註"
            value={note}
            onChange={setNote}
            required={false}
          />
          <button
            className="primary"
            disabled={action.busy}
            onClick={() =>
              void action.run(async () => {
                await api.json("/reports/" + item.id, "PATCH", {
                  status,
                  note,
                });
                reload();
              }, "已更新回報")
            }
          >
            更新回報
          </button>
        </>
      )}
      <Feedback {...action} />
    </Card>
  );
}
function ReportDetail({ api, id }: { api: Api; id: number }) {
  const detail = useLoad(
    (signal) => api.json<Report>("/reports/" + id, "GET", undefined, signal),
    [api, id],
  );
  return (
    <>
      <Feedback error={detail.error} busy={detail.loading} />
      {detail.data?.note && <p>{detail.data.note}</p>}
      {detail.data?.images?.map((image) => (
        <PrivateImage
          key={image}
          api={api}
          path={"/reports/" + id + "/images/" + image}
          alt="回報附件"
        />
      ))}
    </>
  );
}
export function Reports({ api, user }: { api: Api; user: User }) {
  const admin = user.role === "admin";
  const [category, setCategory] = useState(""),
    [severity, setSeverity] = useState("medium"),
    [description, setDescription] = useState(""),
    [files, setFiles] = useState<File[]>([]),
    [status, setStatus] = useState(""),
    [filter, setFilter] = useState(""),
    [refresh, setRefresh] = useState(0);
  const action = useAction();
  return (
    <>
      <Title title={admin ? "問題回報管理" : "問題回報"} />
      {!admin && (
        <Card title="新增回報">
          <form
            className="stack"
            onSubmit={(e) =>
              formAction(
                e,
                () =>
                  void action.run(async () => {
                    if (
                      files.length > 3 ||
                      files.some((f) => f.size > 10 * 1048576)
                    )
                      throw new Error("最多三張圖片，每張 10 MiB");
                    const form = new FormData();
                    form.append("category", category);
                    form.append("severity", severity);
                    form.append("description", description);
                    files.forEach((f) => form.append("files", f));
                    await api.form("/reports", "POST", form);
                    setCategory("");
                    setDescription("");
                    setFiles([]);
                    setRefresh((v) => v + 1);
                  }, "回報已送出"),
              )
            }
          >
            <Field label="類別" value={category} onChange={setCategory} />
            <label className="field">
              <span>影響程度</span>
              <select
                value={severity}
                onChange={(e) => setSeverity(e.target.value)}
              >
                {severities.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>問題描述</span>
              <textarea
                required
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                maxLength={5000}
              />
            </label>
            <label className="field">
              <span>截圖（最多三張）</span>
              <input
                key={refresh}
                type="file"
                multiple
                accept="image/jpeg,image/png,image/webp"
                onChange={(e) => setFiles(Array.from(e.target.files || []))}
              />
            </label>
            <Submit busy={action.busy}>送出回報</Submit>
          </form>
          <Feedback {...action} />
        </Card>
      )}
      {admin && (
        <Card title="篩選回報">
          <label className="field">
            <span>處理狀態</span>
            <select value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">全部</option>
              {statuses.map((s) => (
                <option key={s} value={s}>
                  {label(s)}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>影響程度</span>
            <select value={filter} onChange={(e) => setFilter(e.target.value)}>
              <option value="">全部</option>
              {severities.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </label>
        </Card>
      )}
      <Pager<Report>
        key={refresh + status + filter}
        api={api}
        path={
          "/reports?" +
          new URLSearchParams({
            ...(status ? { status } : {}),
            ...(filter ? { severity: filter } : {}),
          })
        }
        parameter="before"
        render={(items) => (
          <div className="stack">
            {items.map((item) => (
              <ReportCard
                key={item.id}
                api={api}
                item={item}
                admin={admin}
                reload={() => setRefresh((v) => v + 1)}
              />
            ))}
          </div>
        )}
      />
    </>
  );
}
export function Announcement({ api }: { api: Api }) {
  const [title, setTitle] = useState(""),
    [body, setBody] = useState("");
  const action = useAction();
  return (
    <Card title="發布全站公告">
      <form
        className="stack"
        onSubmit={(e) =>
          formAction(
            e,
            () =>
              void action.run(async () => {
                await api.json("/admin/announcements", "POST", { title, body });
                setTitle("");
                setBody("");
              }, "公告已發布"),
          )
        }
      >
        <Field label="公告標題" value={title} onChange={setTitle} />
        <label className="field">
          <span>公告內容</span>
          <textarea
            value={body}
            required
            onChange={(e) => setBody(e.target.value)}
          />
        </label>
        <Submit busy={action.busy}>發布公告</Submit>
      </form>
      <Feedback {...action} />
    </Card>
  );
}
