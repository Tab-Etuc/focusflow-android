import { useEffect, useState } from "react";
import { Api, Course, Video, Script, label } from "./api";
import { MultimodalIndex } from "./feature_parity";
import {
  Card,
  Feedback,
  Field,
  Submit,
  Pager,
  Empty,
  useAction,
  useLoad,
  formAction,
} from "./ui";

export function CourseOptions({
  api,
  course,
  back,
}: {
  api: Api;
  course: Course;
  back: () => void;
}) {
  const root = "/courses/" + course.id;
  const policy = useLoad(
    (signal) =>
      api.json<{ enabled: boolean }>(
        root + "/offline-policy",
        "GET",
        undefined,
        signal,
      ),
    [api, root],
  );
  const action = useAction();
  const [confirmed, setConfirmed] = useState(false);
  return (
    <Card title="教材授權與維護">
      <Feedback error={policy.error} busy={policy.loading} />
      {policy.data && (
        <label className="check">
          <input
            type="checkbox"
            checked={policy.data.enabled}
            disabled={action.busy}
            onChange={(e) => {
              const enabled = e.target.checked;
              void action.run(async () => {
                await api.json(root + "/offline-policy", "PUT", { enabled });
                policy.reload();
              }, "離線授權已更新");
            }}
          />
          允許學生下載加密離線教材（最長一小時）
        </label>
      )}
      <button
        className="secondary"
        disabled={action.busy}
        onClick={() =>
          void action.run(async () => {
            await api.json(root + "/faq", "DELETE");
          }, "問答快取已清除")
        }
      >
        清除課程 FAQ 快取
      </button>
      <label className="check">
        <input
          type="checkbox"
          checked={confirmed}
          onChange={(e) => setConfirmed(e.target.checked)}
        />
        確認永久刪除此課程及相關紀錄
      </label>
      <button
        className="secondary danger-text"
        disabled={!confirmed || action.busy}
        onClick={() =>
          void action.run(async () => {
            await api.json(root, "DELETE");
            back();
          })
        }
      >
        刪除課程
      </button>
      <Feedback {...action} />
    </Card>
  );
}
type Invite = {
  line: number;
  status: string;
  reason?: string;
  activation_code?: string;
};
export function RosterImport({
  api,
  root,
  reload,
}: {
  api: Api;
  root: string;
  reload: () => void;
}) {
  const [file, setFile] = useState<File>(),
    [items, setItems] = useState<Invite[]>([]);
  const action = useAction();
  return (
    <Card title="批次匯入修課名單">
      <p className="muted">
        CSV 欄位：name,email,student_id；最多 200
        筆。新帳號使用一次性邀請碼啟用。
      </p>
      <label className="field">
        <span>CSV 名單</span>
        <input
          type="file"
          accept=".csv,text/csv"
          onChange={(e) => setFile(e.target.files?.[0])}
        />
      </label>
      <button
        className="primary"
        disabled={!file || action.busy}
        onClick={() =>
          void action.run(async () => {
            if (!file || file.size > 128 * 1024)
              throw new Error("CSV 大小限制 128 KiB");
            const form = new FormData();
            form.append("file", file);
            const result = await api.form<{ items: Invite[] }>(
              root + "/enrollments/import",
              "POST",
              form,
            );
            setItems(result.items);
            reload();
          }, "名單匯入完成")
        }
      >
        匯入名單
      </button>
      <Feedback {...action} />
      {items.map((row) => (
        <div className="data-row" key={row.line}>
          <strong>
            第 {row.line} 列 · {row.status}
          </strong>
          <p>{row.reason || ""}</p>
          {row.activation_code && (
            <p>
              邀請碼：<code>{row.activation_code}</code>
            </p>
          )}
        </div>
      ))}
    </Card>
  );
}
export function ReissueInvite({
  api,
  root,
  id,
}: {
  api: Api;
  root: string;
  id: number;
}) {
  const [code, setCode] = useState("");
  const action = useAction();
  return (
    <div className="stack">
      <button
        className="secondary"
        disabled={action.busy}
        onClick={() =>
          void action.run(async () => {
            const result = await api.json<{ activation_code: string }>(
              root + "/enrollments/" + id + "/invite",
              "POST",
            );
            setCode(result.activation_code);
          })
        }
      >
        重發邀請碼
      </button>
      {code && <code>{code}</code>}
      <Feedback {...action} />
    </div>
  );
}
type BatchRow = {
  id: number;
  item_count: number;
  queued: number;
  processing: number;
  completed: number;
  failed: number;
};
type BatchDetail = {
  id: number;
  status: string;
  items: {
    id: number;
    title: string;
    status: string;
    error?: string;
    video_id?: number;
  }[];
};
export function BatchHistory({
  api,
  root,
  revision,
}: {
  api: Api;
  root: string;
  revision: number;
}) {
  const [selected, setSelected] = useState<number>();
  return (
    <Card title="影片批次歷史">
      <Pager<BatchRow>
        key={revision}
        api={api}
        path={root + "/video-batches"}
        parameter="before"
        render={(rows) => (
          <div className="stack">
            {rows.map((row) => (
              <button
                key={row.id}
                className="list-button"
                onClick={() => setSelected(row.id)}
              >
                <strong>批次 #{row.id}</strong>
                <p>
                  總計 {row.item_count} · 完成 {row.completed || 0} · 處理中{" "}
                  {(row.processing || 0) + (row.queued || 0)} · 失敗{" "}
                  {row.failed || 0}
                </p>
              </button>
            ))}
          </div>
        )}
      />
      {selected && (
        <BatchStatus key={selected} api={api} root={root} id={selected} />
      )}
    </Card>
  );
}
function BatchStatus({
  api,
  root,
  id,
}: {
  api: Api;
  root: string;
  id: number;
}) {
  const result = useLoad(
    (signal) =>
      api.json<BatchDetail>(
        root + "/video-batches/" + id,
        "GET",
        undefined,
        signal,
      ),
    [api, root, id],
  );
  const active = result.data?.items.some((x) =>
    ["queued", "processing"].includes(x.status),
  );
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(result.reload, 5000);
    return () => clearInterval(timer);
  }, [active, result.reload]);
  return (
    <div className="stack">
      <Feedback error={result.error} busy={result.loading} />
      {result.data?.items.map((row) => (
        <div className="data-row" key={row.id}>
          <strong>{row.title}</strong>
          <p>
            {label(row.status)} · {row.error || ""}
          </p>
        </div>
      ))}
      <button className="link" onClick={result.reload}>
        更新批次
      </button>
    </div>
  );
}
export function BatchUpload({
  api,
  root,
  reload,
}: {
  api: Api;
  root: string;
  reload: () => void;
}) {
  const [files, setFiles] = useState<File[]>([]),
    [urls, setUrls] = useState(""),
    [consent, setConsent] = useState(false),
    [publishYoutube, setPublishYoutube] = useState(false),
    [youtubeDisclosed, setYoutubeDisclosed] = useState(false),
    [result, setResult] = useState<string[]>([]),
    [progress, setProgress] = useState("");
  const action = useAction();
  return (
    <Card title="批次加入教材">
      <label className="field">
        <span>本機影片（可多選）</span>
        <input
          type="file"
          accept="video/*"
          multiple
          onChange={(e) => setFiles(Array.from(e.target.files || []))}
        />
      </label>
      <label className="field">
        <span>YouTube 網址（每行一筆）</span>
        <textarea value={urls} onChange={(e) => setUrls(e.target.value)} />
      </label>
      <label className="check">
        <input
          type="checkbox"
          checked={consent}
          onChange={(e) => setConsent(e.target.checked)}
        />
        已取得所有教材使用授權
      </label>
      {files.length > 0 && <>
        <label className="check"><input type="checkbox" checked={publishYoutube} onChange={(e) => setPublishYoutube(e.target.checked)} />本機影片處理完成後自動上傳至 YouTube（不公開）</label>
        {publishYoutube && <label className="check"><input type="checkbox" checked={youtubeDisclosed} onChange={(e) => setYoutubeDisclosed(e.target.checked)} />影片含 AI 生成內容</label>}
      </>}
      <button
        className="primary"
        disabled={!consent || action.busy}
        onClick={() =>
          void action.run(async () => {
            const links = urls
              .split("\n")
              .map((x) => x.trim())
              .filter(Boolean);
            if (
              files.length + links.length < 1 ||
              files.length + links.length > 10
            )
              throw new Error("每批限 1 至 10 支影片");
            const items: Record<string, unknown>[] = [],
              failures: string[] = [];
            for (const f of files) {
              try {
                const upload_id = await api.upload(root, f, (n) =>
                  setProgress(f.name + " " + n + "%"),
                );
                items.push({
                  title: f.name.slice(0, 200),
                  upload_id,
                  authorized: true,
                  publish_youtube: publishYoutube,
                  youtube_ai_disclosed: publishYoutube && youtubeDisclosed,
                });
              } catch (e) {
                failures.push(
                  f.name + "：" + (e instanceof Error ? e.message : String(e)),
                );
              }
            }
            for (const [i, url] of links.entries())
              items.push({
                title: "YouTube 教材 " + (i + 1),
                youtube_url: url,
                authorized: true,
              });
            if (items.length) {
              const batch = await api.json<{
                items: { title: string; status: string; error?: string }[];
              }>(root + "/video-batches", "POST", { items });
              failures.push(
                ...batch.items.map(
                  (row) =>
                    row.title +
                    "：" +
                    label(row.status) +
                    (row.error ? " · " + row.error : ""),
                ),
              );
              reload();
            }
            setResult(failures);
            setProgress("");
          }, "批次處理請求已送出")
        }
      >
        建立影片批次
      </button>
      {action.busy && <p>{progress}</p>}
      {result.map((x, i) => (
        <p key={i}>{x}</p>
      ))}
      <Feedback {...action} />
    </Card>
  );
}
export function AttachVideo({
  api,
  root,
  reload,
}: {
  api: Api;
  root: string;
  reload: () => void;
}) {
  const [id, setId] = useState("");
  const action = useAction();
  return (
    <Card title="掛載既有影片">
      <Field label="既有影片 ID" type="number" value={id} onChange={setId} />
      <button
        className="secondary"
        disabled={action.busy || !/^\d+$/.test(id) || Number(id) <= 0}
        onClick={() =>
          void action.run(async () => {
            await api.json(root + "/videos/" + id + "/attach", "POST");
            reload();
          }, "影片已掛載")
        }
      >
        掛載影片
      </button>
      <Feedback {...action} />
    </Card>
  );
}
export function VideoOptions({
  api,
  root,
  video,
  reload,
}: {
  api: Api;
  root: string;
  video: Video;
  reload: () => void;
}) {
  const path = root + "/videos/" + video.id;
  const [open, setOpen] = useState(false),
    [caption, setCaption] = useState(""),
    [duration, setDuration] = useState(
      String(Math.ceil((video.duration_ms || 0) / 1000) || ""),
    ),
    [confirm, setConfirm] = useState(""),
    [consent, setConsent] = useState(false),
    [disclose, setDisclose] = useState(false);
  const action = useAction();
  const youtube = useLoad(
    (signal) =>
      open && video.source_kind === "local" && video.status === "completed"
        ? api.json<{ status: string; error?: string; configured: boolean; youtube_id?: string }>(
            path + "/youtube",
            "GET",
            undefined,
            signal,
          )
        : Promise.resolve(undefined),
    [api, path, open, video.status, video.source_kind],
  );
  return (
    <>
      <button className="link" onClick={() => setOpen((v) => !v)}>
        {open ? "收合影片管理" : "更多影片管理 · ID " + video.id}
      </button>
      {open && (
        <div className="stack">
          <form
            className="stack"
            onSubmit={(e) =>
              formAction(
                e,
                () =>
                  void action.run(async () => {
                    await api.json(path + "/captions", "PUT", {
                      content: caption,
                      duration_ms: Math.round(Number(duration) * 1000),
                    });
                    reload();
                  }, "字幕已送出重新處理"),
              )
            }
          >
            <Field
              label="影片長度（秒）"
              type="number"
              value={duration}
              onChange={setDuration}
            />
            <label className="field">
              <span>VTT / SRT 字幕</span>
              <textarea
                value={caption}
                onChange={(e) => setCaption(e.target.value)}
              />
            </label>
            <Submit
              busy={action.busy}
              disabled={!caption || Number(duration) <= 0}
            >
              更新字幕
            </Submit>
          </form>
          {video.source_kind === "local" && video.status === "completed" && (
            <>
              <p>
                YouTube 狀態：{youtube.data?.status || "讀取中"}{" "}
                {youtube.data?.error || ""}
              </p>
              <Feedback error={youtube.error} />
              {youtube.data && !youtube.data.configured && <p className="muted">YouTube 授權尚未設定；本機影片仍可正常播放。</p>}
              {youtube.data?.status === "queued" && <p>已取得上傳同意，等待背景工作處理。</p>}
              {youtube.data?.youtube_id && /^[A-Za-z0-9_-]{11}$/.test(youtube.data.youtube_id) && <a href={"https://youtu.be/" + youtube.data.youtube_id} target="_blank" rel="noreferrer">在 YouTube 預覽</a>}
              <label className="check">
                <input
                  type="checkbox"
                  checked={consent}
                  onChange={(e) => setConsent(e.target.checked)}
                />
                同意上傳至 YouTube（不公開）
              </label>
              <label className="check">
                <input
                  type="checkbox"
                  checked={disclose}
                  onChange={(e) => setDisclose(e.target.checked)}
                />
                影片含 AI 生成內容
              </label>
              <button
                className="secondary"
                disabled={
                  !consent ||
                  action.busy ||
                  !youtube.data?.configured ||
                  !["not_uploaded", "upload_failed"].includes(
                    youtube.data?.status || "",
                  )
                }
                onClick={() =>
                  void action.run(async () => {
                    const result = await api.json<{status: string; error?: string}>(path + "/youtube", "POST", {
                      consent: true,
                      ai_disclosed: disclose,
                    });
                    youtube.reload();
                    if (result.status !== "uploaded") throw new Error(result.error || "YouTube 上傳尚未完成");
                  }, "已上傳 YouTube")
                }
              >
                上傳 YouTube
              </button>
            </>
          )}
          {video.source_kind === "local" && video.status === "completed" && <MultimodalIndex api={api} path={path}/>}
          <label className="field">
            <span>移除教材</span>
            <select
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
            >
              <option value="">選擇操作</option>
              <option value="detach">僅解除本課程掛載</option>
              <option value="delete">永久刪除影片及相關資料</option>
            </select>
          </label>
          <button
            className="secondary danger-text"
            disabled={!confirm || action.busy}
            onClick={() =>
              void action.run(async () => {
                await api.json(
                  path + (confirm === "detach" ? "/attach" : ""),
                  "DELETE",
                );
                reload();
              }, "教材已移除")
            }
          >
            確認移除
          </button>
          <Feedback {...action} />
        </div>
      )}
    </>
  );
}
export function ManualShort({
  api,
  root,
  script,
  reload,
}: {
  api: Api;
  root: string;
  script: Script;
  reload: () => void;
}) {
  const [file, setFile] = useState<File>(),
    [title, setTitle] = useState(script.topic),
    [disclose, setDisclose] = useState(false),
    [consent, setConsent] = useState(false),
    [progress, setProgress] = useState(0);
  const action = useAction();
  return (
    <details>
      <summary>手動上傳短影音成品</summary>
      <div className="stack">
        <Field label="成品標題" value={title} onChange={setTitle} />
        <label className="field">
          <span>MP4 檔案</span>
          <input
            type="file"
            accept="video/mp4"
            onChange={(e) => setFile(e.target.files?.[0])}
          />
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={disclose}
            onChange={(e) => setDisclose(e.target.checked)}
          />
          確認手動成品已揭露 AI 輔助製作
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={consent}
            onChange={(e) => setConsent(e.target.checked)}
          />
          同意上傳及發布教學影片
        </label>
        <button
          className="secondary"
          disabled={!file || !title || !disclose || !consent || action.busy}
          onClick={() =>
            void action.run(async () => {
              const upload_id = await api.upload(root, file!, setProgress);
              await api.json(
                root + "/short-scripts/" + script.id + "/assets",
                "POST",
                {
                  version: script.current_version,
                  title,
                  upload_id,
                  ai_disclosed: true,
                  consent: true,
                },
              );
              reload();
            }, "成品已建立")
          }
        >
          建立成品
        </button>
        {action.busy && <progress max={100} value={progress} />}
        <Feedback {...action} />
      </div>
    </details>
  );
}
