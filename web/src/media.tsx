import { useEffect, useRef, useState } from "react";
import { Api, ApiError, errorText, isNative } from "./api";
import { enterPip } from "./device";
import { Feedback } from "./ui";

export interface Seek {
  seconds: number;
  revision: number;
}
export function Media({
  api,
  path,
  youtube,
  seek,
  onTime,
  onProgress,
  vertical = false,
}: {
  api: Api;
  path: string;
  youtube?: string | null;
  seek?: Seek;
  onTime?: (seconds: number) => void;
  onProgress?: (start: number, end: number) => void;
  vertical?: boolean;
}) {
  const video = useRef<HTMLVideoElement>(null),
    [src, setSrc] = useState(""),
    [error, setError] = useState("");
  const [loading, setLoading] = useState(!youtube);
  const pendingPosition = useRef<{ seconds: number; resume: boolean } | null>(null);
  const played = useRef<{ start: number; last: number; wall: number } | null>(
    null,
  );
  const callback = useRef(onProgress);
  callback.current = onProgress;
  useEffect(() => {
    if (youtube) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let currentUrl = "";
    let retryCount = 0;
    pendingPosition.current = null;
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
    };
  }, [api, path, youtube]);
  useEffect(() => {
    const element = video.current;
    if (!element || !seek) return;
    if (element.readyState && !pendingPosition.current) {
      element.currentTime = seek.seconds;
    } else {
      pendingPosition.current = {
        seconds: seek.seconds,
        resume: pendingPosition.current?.resume ?? !element.paused,
      };
    }
  }, [seek, path]);
  function restorePosition() {
    const element = video.current;
    const pending = pendingPosition.current;
    if (!element || !pending) return;
    pendingPosition.current = null;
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
  if (youtube && /^[A-Za-z0-9_-]{11}$/.test(youtube))
    return (
      <iframe
        className={"media " + (vertical ? "vertical" : "")}
        title="YouTube 影片"
        src={
          "https://www.youtube-nocookie.com/embed/" +
          youtube +
          "?start=" +
          Math.floor(seek?.seconds || 0)
        }
        key={youtube + ":" + (seek?.revision || 0)}
        referrerPolicy="strict-origin-when-cross-origin"
        allow="fullscreen; encrypted-media; picture-in-picture"
        allowFullScreen
      />
    );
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
