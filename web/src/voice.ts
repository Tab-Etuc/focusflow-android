import { useEffect, useRef, useState } from "react";
import { Api, errorText } from "./api";

export type Speaker = "teacher" | "student";
type Line = { text: string; speaker: Speaker };
type Status = "idle" | "loading" | "playing" | "complete" | "blocked" | "error";

export function useNeuralSpeech(api: Api, lines: Line[], enabled: boolean) {
  const key = JSON.stringify(lines);
  const [status, setStatus] = useState<Status>("idle");
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const replayRef = useRef<(() => void) | null>(null);
  const cache = useRef(new Map<string, Blob>());

  useEffect(() => {
    setError("");
    replayRef.current = null;
    if (!enabled || key === "[]") {
      setStatus("idle");
      return;
    }
    const controller = new AbortController();
    const audio = new Audio();
    const urls: string[] = [];
    let index = 0;
    let playback = 0;
    const active = () => !controller.signal.aborted;
    const fail = (message: string, next: Status = "error") => {
      if (active()) {
        setError(message);
        setStatus(next);
      }
    };
    async function play(next: number) {
      if (!active()) return;
      const sequence = ++playback;
      index = next;
      audio.src = urls[next];
      setError("");
      setStatus("playing");
      try {
        await audio.play();
      } catch (e) {
        if (!active() || sequence !== playback) return;
        if (e instanceof DOMException && e.name === "NotAllowedError")
          fail("瀏覽器需要手動播放語音。", "blocked");
        else
          fail("語音播放失敗，請重試。");
      }
    }
    audio.onended = () => {
      if (!active()) return;
      if (index + 1 < urls.length) void play(index + 1);
      else setStatus("complete");
    };
    audio.onerror = () => fail("語音播放失敗，請重試。");
    setStatus("loading");
    const items: Line[] = JSON.parse(key);
    void Promise.all(items.map(async (line) => {
      const id = JSON.stringify(line);
      const previous = cache.current.get(id);
      if (previous) return previous;
      const blob = await api.speech(line, controller.signal);
      if (active()) {
        cache.current.set(id, blob);
        if (cache.current.size > 32) {
          const oldest = cache.current.keys().next().value;
          if (oldest !== undefined) cache.current.delete(oldest);
        }
      }
      return blob;
    })).then((blobs) => {
      if (!active()) return;
      for (const blob of blobs) urls.push(URL.createObjectURL(blob));
      replayRef.current = () => void play(0);
      void play(0);
    }).catch(e => fail(errorText(e)));
    return () => {
      controller.abort();
      playback++;
      audio.onended = null;
      audio.onerror = null;
      audio.pause();
      audio.removeAttribute("src");
      audio.load();
      urls.forEach(url => URL.revokeObjectURL(url));
      replayRef.current = null;
    };
  }, [api, key, enabled, retry]);

  return {
    status,
    error,
    replay: () => replayRef.current ? replayRef.current() : setRetry(n => n + 1),
  };
}
