"""Record actual FocusFlow Android operation and compose a 30-second demo."""
from pathlib import Path
import argparse
import os
import subprocess
import sys

from backend.short_render import Beat, ffmpeg, render, tutorial_beats
from scripts.render_tutorial_sample import SCRIPT

SCENES = (
    ("home", "讓學習更有效率", "FocusFlow，讓每一堂課，都成為自己的學習助手。"),
    ("course", "課程影片與逐字稿", "觀看課程影片，同步掌握逐字稿與學習重點。"),
    ("qa", "AI 即時解惑", "遇到問題，直接提問，依照教材找到答案和來源。"),
    ("quiz", "練習與即時回饋", "透過練習題和解析，確認自己真正理解了。"),
    ("shorts", "AI 自動教學短片", "老師一鍵生成中文教學短片，讓複習隨時開始。"),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recordings", type=Path, help="Reuse verified recordings from a previous run")
    parser.add_argument("--stills", action="store_true", help="Capture real before/after Android frames for hosts without hardware video acceleration")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    release = root / "data/releases"
    release.mkdir(parents=True, exist_ok=True)
    tutorial = release / "focusflow-tutorial.mp4"
    if not tutorial.is_file():
        render(tutorial_beats(SCRIPT), tutorial, title=SCRIPT["title"])
    clips = (args.recordings or release / ("demo-stills" if args.stills else "demo-recordings")).resolve()
    if not args.recordings:
        env = {**os.environ, "FOCUSFLOW_DEMO_MEDIA": str(tutorial),
               "FOCUSFLOW_DEMO_OUTPUT": str(clips),
               "FOCUSFLOW_DEMO_STILLS": "1" if args.stills else "0",
               "FOCUSFLOW_UI_LIVE_QUIZ": "0",
               "FOCUSFLOW_UI_TEST": "tw.focusflow.android.LiveUiTest#recordFocusFlowDemo"}
        subprocess.run([sys.executable, "-m", "scripts.run_android_smoke"], cwd=root, env=env, check=True, timeout=1200)
    import av
    from PIL import Image
    for name, _, _ in SCENES:
        target = clips / f"{name}.mp4"
        if args.stills:
            before, after = (clips / f"{name}-{stage}.png" for stage in ("before", "after"))
            for screenshot in (before, after):
                with Image.open(screenshot) as frame:
                    frame.verify()
            ffmpeg("-loop", "1", "-framerate", 30, "-i", before, "-loop", "1", "-framerate", 30, "-i", after,
                   "-filter_complex", "[0:v]scale=540:1200,setsar=1,trim=duration=3,setpts=PTS-STARTPTS[a];[1:v]scale=540:1200,setsar=1,trim=duration=3,setpts=PTS-STARTPTS[b];[a][b]concat=n=2:v=1:a=0[v]",
                   "-map", "[v]", "-t", 6, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", target)
        with av.open(str(target)) as media:
            if not media.streams.video or media.duration is None or media.duration < 4_000_000:
                raise RuntimeError(f"Recording invalid: {name}; use --stills on a software emulator")
    beats = [Beat(title, text, clips / f"{name}.mp4", 6) for name, title, text in SCENES]
    output = release / "focusflow-demo-30s.mp4"
    duration = render(beats, output, size=(1920,1080), title="FocusFlow")
    assert duration == 30_000
    print(f"{output} ({duration} ms)")


if __name__ == "__main__":
    main()
