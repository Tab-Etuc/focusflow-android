"""Record and render a 30-second learning journey through the real FocusFlow UI."""
from pathlib import Path
import argparse
import os
import subprocess
import sys

import av

from backend.short_render import Beat, ffmpeg, render

SCENES = (
    ("course", "01  課程影片 × 同步逐字稿", "影片與逐字稿同步，點擊即可跳轉。", 4),
    ("qa", "02  AI 助教 × 教材引用", "遇到疑問，AI 即時回答並定位原始教材。", 5),
    ("quiz", "03  教材測驗 × 即時回饋", "教材測驗，即時批改。", 3),
    ("shorts", "04  AI 教學短影音", "自動生成中文教學短片。", 3),
    ("classroom", "05  AI 互動教室", "AI 老師與同學一起解題，白板即時呈現結果。", 7),
    ("remediation", "06  自適應補救教學", "答錯立刻高亮關鍵觀念，再次作答直到理解。", 8),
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
    for name, title, narration, duration in SCENES:
        recording = clips / f"{name}.webm"
        target = clips / f"{name}.mp4"
        with av.open(str(recording)) as media:
            if not media.streams.video or media.duration is None or media.duration < 1_000_000:
                raise RuntimeError(f"Recording too short: {name}")
            seconds = media.duration / 1e6
        # Keep the verified outcome and the real interaction immediately before it.
        start = max(0, seconds - duration)
        ffmpeg("-ss", f"{start:.3f}", "-i", recording, "-an", "-t", str(duration),
               "-vf", f"fps=30,setsar=1,tpad=stop_mode=clone:stop_duration={duration}",
               "-c:v", "libx264", "-threads", "2", "-pix_fmt", "yuv420p",
               "-preset", "veryfast", target)
        beats.append(Beat(title, narration, target, duration))
    output = release / "focusflow-demo-30s.mp4"
    duration = render(beats, output, size=(1920, 1080), title="FocusFlow", screen=True)
    assert duration == 30_000
    print(f"{output} ({duration} ms)")


if __name__ == "__main__":
    main()
