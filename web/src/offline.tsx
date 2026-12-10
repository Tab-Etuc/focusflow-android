import { useEffect, useState } from "react";
import { Api, Session, stamp } from "./api";
import { Card, Title, Feedback, Empty, useAction, useLoad } from "./ui";
import {
  checkOffline,
  deleteOffline,
  downloadOffline,
  listOffline,
  loadNote,
  saveNote,
  offlineMedia,
  offlineValid,
  type OfflineLesson,
} from "./local";

export function Notes({ api, session }: { api: Api; session: Session }) {
  const [text, setText] = useState(""),
    [loaded, setLoaded] = useState(false);
  const action = useAction();
  const resource = useLoad(
    () => loadNote(api.base, session.user.id),
    [api.base, session.user.id],
  );
  useEffect(() => {
    if (resource.data !== undefined) {
      setText(resource.data);
      setLoaded(true);
    }
  }, [resource.data]);
  return (
    <>
      <Title
        title="離線筆記"
        subtitle="僅儲存於這個裝置，使用帳號隔離的加密儲存"
      />
      <Card title="我的筆記">
        <Feedback error={resource.error} busy={resource.loading} />
        <label className="field">
          <span>筆記內容</span>
          <textarea
            value={text}
            disabled={!loaded}
            rows={12}
            maxLength={20000}
            onChange={(e) => setText(e.target.value)}
          />
        </label>
        <div className="row spread">
          <small>{text.length} / 20000 字</small>
          <button
            className="primary"
            disabled={action.busy || !loaded}
            onClick={() =>
              void action.run(
                async () => saveNote(api.base, session.user.id, text),
                "筆記已儲存",
              )
            }
          >
            儲存筆記
          </button>
        </div>
        <Feedback {...action} />
      </Card>
    </>
  );
}
export function OfflineDownload({
  api,
  session,
  course,
  video,
}: {
  api: Api;
  session: Session;
  course: number;
  video: number;
}) {
  const policy = useLoad(
    (signal) =>
      api.json<{ enabled: boolean }>(
        "/courses/" + course + "/offline-policy",
        "GET",
        undefined,
        signal,
      ),
    [api, course],
  );
  const [progress, setProgress] = useState(0);
  const action = useAction();
  const [controller, setController] = useState<AbortController>();
  useEffect(() => () => controller?.abort(), [controller]);
  if (!policy.data?.enabled) return null;
  return (
    <div className="stack">
      <button
        className="secondary"
        disabled={action.busy}
        onClick={() =>
          void action.run(async () => {
            const abort = new AbortController();
            setController(abort);
            setProgress(0);
            try {
              await downloadOffline(
                api,
                session,
                course,
                video,
                setProgress,
                abort.signal,
              );
            } finally {
              setController(undefined);
            }
          }, "已加密下載至離線教材")
        }
      >
        下載離線教材
      </button>
      {action.busy && (
        <>
          <progress max={100} value={progress} />
          <button className="link" onClick={() => controller?.abort()}>
            取消下載
          </button>
        </>
      )}
      <Feedback {...action} />
    </div>
  );
}
function OfflinePlayer({
  api,
  session,
  item,
  onClose,
}: {
  api: Api;
  session: Session;
  item: OfflineLesson;
  onClose: () => void;
}) {
  const [url, setUrl] = useState(""),
    [error, setError] = useState(""),
    [time, setTime] = useState(0);
  const [video, setVideo] = useState<HTMLVideoElement | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    let objectUrl = "",
      closed = false;
    function stop(message: string) {
      if (closed) return;
      controller.abort();
      setError(message);
      setUrl("");
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    }
    offlineMedia(api, session, item, controller.signal)
      .then((value) => {
        if (closed || controller.signal.aborted) {
          URL.revokeObjectURL(value);
          return;
        }
        objectUrl = value;
        setUrl(value);
      })
      .catch((e) => {
        if (!closed && !controller.signal.aborted) stop(e.message);
      });
    const expiry = setInterval(() => {
      void offlineValid(api.base, session, item)
        .then((ok) => {
          if (!ok) stop("離線授權已失效");
        })
        .catch(() => stop("無法驗證授權"));
    }, 1000);
    const online = () => {
      void checkOffline(api, session, item).catch((e) => stop(e.message));
    };
    window.addEventListener("online", online);
    return () => {
      closed = true;
      controller.abort();
      clearInterval(expiry);
      window.removeEventListener("online", online);
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [api, session, item]);
  return (
    <>
      <Title title={item.title} subtitle="離線教材" back={onClose} />
      <Card>
        <Feedback error={error} busy={!url && !error} />
        {url && (
          <video
            className="media"
            ref={setVideo}
            src={url}
            controls
            playsInline
            onTimeUpdate={(e) => {
              if (Date.now() >= item.expires_at * 1000) {
                e.currentTarget.pause();
                setUrl("");
                setError("離線授權已到期");
              } else setTime(e.currentTarget.currentTime);
            }}
          />
        )}
        <small>
          授權有效至{" "}
          {new Date(item.expires_at * 1000).toLocaleTimeString("zh-TW")}
        </small>
      </Card>
      {url && (
        <Card title="同步逐字稿">
          <div className="transcript">
            {item.transcript.map((t) => (
              <button
                key={t.id}
                className={
                  time * 1000 >= t.start_ms && time * 1000 < t.end_ms
                    ? "active"
                    : ""
                }
                onClick={() => {
                  if (video) video.currentTime = t.start_ms / 1000;
                }}
              >
                <strong>{stamp(t.start_ms)}</strong>
                <span>{t.text}</span>
              </button>
            ))}
          </div>
        </Card>
      )}
    </>
  );
}
export function OfflineLibrary({
  api,
  session,
}: {
  api: Api;
  session: Session;
}) {
  const resource = useLoad(
    () => listOffline(api.base, session),
    [api.base, session],
  );
  const [selected, setSelected] = useState<OfflineLesson>();
  const action = useAction();
  if (selected)
    return (
      <OfflinePlayer
        api={api}
        session={session}
        item={selected}
        onClose={() => {
          setSelected(undefined);
          resource.reload();
        }}
      />
    );
  return (
    <>
      <Title
        title="離線教材"
        subtitle="教師開放後可下載影片及逐字稿，授權最長一小時"
      />
      <Card>
        <Feedback error={resource.error} busy={resource.loading} />
        {!resource.data?.length && <Empty>目前沒有有效的離線教材</Empty>}
        {resource.data?.map((item) => (
          <div key={item.id} className="data-row stack">
            <strong>{item.title}</strong>
            <small>
              {item.course_name} · {(item.size / 1048576).toFixed(1)} MiB ·{" "}
              {new Date(item.expires_at * 1000).toLocaleTimeString("zh-TW")}{" "}
              到期
            </small>
            <div className="row">
              <button className="primary" onClick={() => setSelected(item)}>
                離線播放
              </button>
              <button
                className="secondary"
                disabled={action.busy}
                onClick={() =>
                  void action.run(async () => {
                    await deleteOffline(item);
                    resource.reload();
                  }, "教材已移除")
                }
              >
                刪除下載
              </button>
            </div>
          </div>
        ))}
        <Feedback {...action} />
        <button className="link" onClick={resource.reload}>
          重新整理
        </button>
      </Card>
    </>
  );
}
