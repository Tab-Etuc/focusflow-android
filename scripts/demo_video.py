"""Automatically record the single FocusFlow web/APK interface and render a 30-second demo."""
from pathlib import Path
import argparse
import os
import subprocess
import sys

import av

from backend.short_render import Beat, ffmpeg, render

SCENES = (
    ("home", "讓學習更有效率", "FocusFlow，讓每一堂課，都成為自己的學習助手。"),
    ("course", "課程影片與逐字稿", "觀看課程影片，同步掌握逐字稿與學習重點。"),
    ("qa", "AI 即時解惑", "遇到問題，直接提問，依照教材找到答案和來源。"),
    ("quiz", "練習與即時回饋", "透過練習題和解析，確認自己真正理解了。"),
    ("shorts", "AI 自動教學短片", "老師一鍵生成中文教學短片，讓複習隨時開始。"),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recordings", type=Path, help="Reuse verified browser recordings")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    release = root / "data/releases"
    release.mkdir(parents=True, exist_ok=True)
    clips = (args.recordings or release / "demo-web").resolve()
    if not args.recordings:
        env = {**os.environ, "FOCUSFLOW_DEMO_OUTPUT": str(clips)}
        subprocess.run([sys.executable, "-m", "scripts.run_web_smoke"],
                       cwd=root, env=env, check=True, timeout=900)
    beats = []
    for name, title, narration in SCENES:
        recording = clips / f"{name}.webm"
        target = clips / f"{name}.mp4"
        with av.open(str(recording)) as media:
            if not media.streams.video or media.duration is None or media.duration < 1_000_000:
                raise RuntimeError(f"Recording too short: {name}")
            seconds = media.duration / 1e6
        # Show the verified result and retain the preceding real interaction.
        # Long waits are trimmed instead of occupying the presentation.
        start = max(0, seconds - 6)
        ffmpeg("-ss", f"{start:.3f}", "-i", recording, "-an", "-t", "6",
               "-vf", "fps=30,scale=414:808,setsar=1,tpad=stop_mode=clone:stop_duration=6",
               "-c:v", "libx264", "-threads", "2", "-pix_fmt", "yuv420p",
               "-preset", "veryfast", target)
        beats.append(Beat(title, narration, target, 6))
    output = release / "focusflow-demo-30s.mp4"
    duration = render(beats, output, size=(1920, 1080), title="FocusFlow")
    assert duration == 30_000
    print(f"{output} ({duration} ms)")


if __name__ == "__main__":
    main()
