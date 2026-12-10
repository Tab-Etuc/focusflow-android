"""Compose a 30-second presentation from reviewed, genuine Android captures."""
import argparse
import json
from pathlib import Path

from backend.short_render import Beat, render


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--output", type=Path, default=Path("data/releases/focusflow-demo-30s.mp4"))
    args = parser.parse_args()
    source = args.manifest.resolve()
    scenes = json.loads(source.read_text(encoding="utf-8"))
    beats = [Beat(item["title"], item["narration"],
                  (source.parent / item["clip"]).resolve(strict=True) if item.get("clip") else None,
                  float(item["seconds"])) for item in scenes]
    if abs(sum(beat.seconds for beat in beats) - 30) > 1e-6:
        raise ValueError("Demo must be exactly 30 seconds")
    duration = render(beats, args.output, size=(1920,1080), title="FocusFlow")
    assert duration == 30_000
    print(f"{args.output} ({duration} ms)")


if __name__ == "__main__":
    main()
