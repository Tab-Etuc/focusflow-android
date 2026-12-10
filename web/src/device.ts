import { registerPlugin } from "@capacitor/core";
import { isNative } from "./api";

export const bridge = registerPlugin<{
  seal(options: { purpose: string; value: string }): Promise<{ value: string }>;
  unseal(options: {
    purpose: string;
    value: string;
  }): Promise<{ value: string }>;
  clock(): Promise<{ boot: number; elapsed: number }>;
  recognize(): Promise<{ text: string }>;
  pictureInPicture(): Promise<void>;
  pipState(): Promise<{ active: boolean }>;
}>("FocusFlowVault");
interface SpeechEngine {
  lang: string;
  maxAlternatives: number;
  onresult:
    | ((event: {
        results: ArrayLike<ArrayLike<{ transcript: string }>>;
      }) => void)
    | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  abort(): void;
}
const Speech =
  (
    window as unknown as {
      SpeechRecognition?: new () => SpeechEngine;
      webkitSpeechRecognition?: new () => SpeechEngine;
    }
  ).SpeechRecognition ||
  (window as unknown as { webkitSpeechRecognition?: new () => SpeechEngine })
    .webkitSpeechRecognition;
export const voiceAvailable = isNative || !!Speech;
export async function recognizeVoice() {
  if (isNative) return (await bridge.recognize()).text;
  if (!Speech) throw new Error("此瀏覽器不支援語音辨識");
  return new Promise<string>((resolve, reject) => {
    const engine = new Speech();
    engine.lang = "zh-TW";
    engine.maxAlternatives = 1;
    const timer = setTimeout(() => {
      engine.abort();
      reject(new Error("語音辨識逾時"));
    }, 30000);
    engine.onresult = (e) => {
      clearTimeout(timer);
      resolve(e.results[0][0].transcript);
    };
    engine.onerror = () => {
      clearTimeout(timer);
      reject(new Error("語音辨識失敗，請檢查麥克風權限"));
    };
    engine.onend = () => {
      clearTimeout(timer);
      reject(new Error("沒有辨識到語音"));
    };
    try {
      engine.start();
    } catch (e) {
      clearTimeout(timer);
      reject(e);
    }
  });
}
export async function enterPip(video: HTMLVideoElement) {
  if (isNative) {
    video.classList.add("pip-video");
    document.body.classList.add("pip-mode");
    try {
      await bridge.pictureInPicture();
    } catch (e) {
      document.body.classList.remove("pip-mode");
      video.classList.remove("pip-video");
      throw e;
    }
    const timer = setInterval(
      () =>
        void bridge
          .pipState()
          .then((s) => {
            if (!s.active) {
              clearInterval(timer);
              document.body.classList.remove("pip-mode");
              video.classList.remove("pip-video");
            }
          })
          .catch(() => {
            clearInterval(timer);
            document.body.classList.remove("pip-mode");
            video.classList.remove("pip-video");
          }),
      500,
    );
  } else {
    if (!document.pictureInPictureEnabled)
      throw new Error("此瀏覽器不支援子母畫面");
    await video.requestPictureInPicture();
  }
}
