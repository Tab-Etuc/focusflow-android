import { useEffect, useRef, useState } from "react";
import { Api, ApiError, errorText, isNative } from "./api";
import { enterPip } from "./device";
import { Feedback } from "./ui";
import { YouTubeMedia } from "./youtube_media";

export interface Seek {
  seconds: number;
  revision: number;
}
export function Media({
  api,
  path,
  youtube,
  fallbackLocal = false,
  seek,
  onTime,
  onProgress,
  vertical = false,
}: {
  api: Api;
  path: string;
  youtube?: string | null;
  fallbackLocal?: boolean;
  seek?: Seek;
  onTime?: (seconds: number) => void;
  onProgress?: (start: number, end: number) => void;
  vertical?: boolean;
}) {
  const video = useRef<HTMLVideoElement>(null),
    [src, setSrc] = useState(""),
    [error, setError] = useState("");
  const [failedYoutube,setFailedYoutube]=useState<string>();
  const fallbackPosition=useRef<number|undefined>(undefined);
  const lastPosition=useRef(seek?.seconds??0);
  const activeYoutube=youtube && youtube!==failedYoutube && /^[A-Za-z0-9_-]{11}$/.test(youtube) ? youtube : null;
  const [loading, setLoading] = useState(!activeYoutube);
  const pendingPosition = useRef<{ seconds: number; resume: boolean } | null>(null);
  const played = useRef<{ start: number; last: number; wall: number } | null>(
    null,
  );
  const callback = useRef(onProgress);
  callback.current = onProgress;
  useEffect(() => {
    if (activeYoutube) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let currentUrl = "";
    let retryCount = 0;
    pendingPosition.current = fallbackPosition.current==null ? null : {seconds:fallbackPosition.current,resume:false};
    const refresh = async () => {
      try {
        const grant = await api.media(path, controller.signal);
        if (controller.signal.aborted) return;
        const element = video.current;
        if (grant.url !== currentUrl) {
          // A renewed grant must resume the current position, not the last
          // transcript/citation jump. Keep any newer seek requested during loading.
          if (currentUrl && element && !pendingPosition.current) {
            pendingPosition.current = {
              seconds: element.currentTime,
              resume: !element.paused,
            };
          }
          currentUrl = grant.url;
          setSrc(grant.url);
        }
        retryCount = 0;
        setLoading(false);
        setError("");
        timer = setTimeout(
          refresh,
          Math.max(10000, grant.expires_at * 1000 - Date.now() - 60000),
        );
      } catch (err) {
        if (!controller.signal.aborted) {
          const transient = !(err instanceof ApiError) || err.status === 408 || err.status === 429 || err.status >= 500;
          // A temporary network/server failure must not permanently stop
          // grant renewal. Authorization failures still require user action.
          if (transient && retryCount < 5) {
            const delay = 1000 * 2 ** retryCount++;
            timer = setTimeout(refresh, delay);
          } else {
            setError(errorText(err));
            setLoading(false);
          }
        }
      }
    };
    setSrc("");
    setLoading(true);
    void refresh();
    return () => {
      controller.abort();
      clearTimeout(timer);
      flush();
    };
  }, [api, path, activeYoutube]);
  useEffect(() => {
    if(activeYoutube&&seek){lastPosition.current=seek.seconds;return;}
    const element = video.current;
    if (!element || !seek) return;
    const seconds=fallbackPosition.current??seek.seconds;
    fallbackPosition.current=undefined;
    if (element.readyState && !pendingPosition.current) {
      element.currentTime = seconds;
    } else {
      pendingPosition.current = {
        seconds,
        resume: pendingPosition.current?.resume ?? !element.paused,
      };
    }
  }, [seek, path, activeYoutube]);
  function restorePosition() {
    const element = video.current;
    const pending = pendingPosition.current;
    if (!element || !pending) return;
    pendingPosition.current = null;
    fallbackPosition.current=undefined;
    element.currentTime = Math.min(pending.seconds, element.duration || pending.seconds);
    if (pending.resume) void element.play().catch(() => {});
  }
  function flush() {
    const sample = played.current;
    played.current = null;
    if (sample && sample.last - sample.start > 0.3)
      callback.current?.(
        Math.round(sample.start * 1000),
        Math.round(sample.last * 1000),
      );
  }
  function update() {
    const element = video.current;
    if (!element) return;
    const t = element.currentTime,
      now = performance.now();
    onTime?.(t);
    if (element.paused || element.seeking) {
      flush();
      return;
    }
    const sample = played.current;
    if (
      !sample ||
      t < sample.last ||
      t - sample.last >
        Math.max(1.5, ((now - sample.wall) / 1000) * element.playbackRate + 0.4)
    ) {
      flush();
      played.current = { start: t, last: t, wall: now };
      return;
    }
    sample.last = t;
    sample.wall = now;
    if (t - sample.start >= 5) {
      flush();
      played.current = { start: t, last: t, wall: now };
    }
  }
  if (activeYoutube)
    return <YouTubeMedia key={activeYoutube} id={activeYoutube} seek={seek} onTime={seconds=>{lastPosition.current=seconds;onTime?.(seconds)}} onProgress={onProgress} vertical={vertical}
      onUnavailable={fallbackLocal?()=>{fallbackPosition.current=lastPosition.current;setFailedYoutube(activeYoutube)}:undefined}/>;
  return (
    <>
      <Feedback busy={loading} error={error} />
      <video
        ref={video}
        className={"media " + (vertical ? "vertical" : "")}
        src={src || undefined}
        controls
        playsInline
        preload="metadata"
        onLoadedMetadata={restorePosition}
        onTimeUpdate={update}
        onPause={flush}
        onSeeking={flush}
        onEnded={flush}
        onError={() => {
          if (src) setError("影片目前無法播放，請重新開啟。");
        }}
      />
      {src && !vertical && (isNative || document.pictureInPictureEnabled) && (
        <button
          className="link"
          onClick={() => {
            if (video.current)
              void enterPip(video.current).catch((e) => setError(errorText(e)));
          }}
        >
          子母畫面
        </button>
      )}
    </>
  );
}
