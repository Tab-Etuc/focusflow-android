"""Reproducible offline Mandarin STT benchmark using locally generated synthetic speech."""
import argparse
import json
import os
import subprocess
import tempfile
import time
import unicodedata
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np

from backend.worker import Transcriber
from scripts.live_transcription import synthesize

SENTENCES = (
    "資料庫可以儲存結構化的資料。",
    "左外部連接會保留左邊資料表的所有資料列。",
    "索引可以加快查詢速度，但是也需要額外的儲存空間。",
)
# Equivalence for the characters in this fixed fixture, not a general conversion.
VARIANTS = str.maketrans("数库储结构资连会边表询额间", "數庫儲結構資連會邊表詢額間")


def normalize(value):
    return "".join(c for c in unicodedata.normalize("NFKC", value).translate(VARIANTS)
                   if c.isalnum()).casefold()


def edit_distance(reference, hypothesis):
    row = list(range(len(hypothesis)+1))
    for i, char in enumerate(reference, 1):
        next_row = [i]
        for j, other in enumerate(hypothesis, 1):
            next_row.append(min(next_row[-1]+1, row[j]+1, row[j-1]+(char != other)))
        row = next_row
    return row[-1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    os.environ["FOCUSFLOW_WHISPER_LANGUAGE"] = "zh"
    with tempfile.TemporaryDirectory(prefix="focusflow-zh-") as tmp:
        root = Path(tmp)
        audio = root/"speech.wav"
        boundaries = []
        frames = bytearray()
        rate = None
        for i, sentence in enumerate(SENTENCES):
            path = root/f"sentence-{i}.wav"
            synthesize(path, sentence, "cmn")
            with wave.open(str(path), "rb") as stream:
                if rate is None:
                    rate = stream.getframerate()
                assert stream.getframerate() == rate and stream.getnchannels() == 1 and stream.getsampwidth() == 2
                pcm = stream.readframes(stream.getnframes())
            samples = np.frombuffer(pcm, dtype="<i2").astype(np.int32)
            active = np.flatnonzero(np.abs(samples) > 200)
            assert active.size
            frames.extend(bytes(rate*2))
            start = len(frames)//2
            boundaries.append({"text":sentence,"start_ms":round((start+int(active[0]))*1000/rate),
                               "end_ms":round((start+int(active[-1])+1)*1000/rate)})
            frames.extend(pcm)
        frames.extend(bytes(rate*2))
        with wave.open(str(audio), "wb") as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(rate)
            stream.writeframes(frames)
        video = root/"lesson.mp4"
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-nostdin","-v","error","-f","lavfi","-i",
                        "color=c=blue:s=320x180:r=24","-i",str(audio),"-shortest","-c:v","libx264",
                        "-pix_fmt","yuv420p","-c:a","aac","-y",str(video)],check=True,timeout=30)
        transcriber = Transcriber()
        started = time.monotonic()
        spans = transcriber(video, root)
        elapsed = time.monotonic()-started
        duration = transcriber.duration(video)
        actual = [{"text":s.text,"start_ms":s.start_ms,"end_ms":s.end_ms} for s in spans]
        assert actual and all(0 <= s["start_ms"] < s["end_ms"] <= duration+100 for s in actual)
        reference = normalize("".join(SENTENCES))
        hypothesis = normalize("".join(s["text"] for s in actual))
        matched = []
        for target in boundaries:
            # Select the maximum-overlap hypothesis span; report its index to expose merged spans.
            overlap = [max(0,min(s["end_ms"],target["end_ms"])-max(s["start_ms"],target["start_ms"])) for s in actual]
            index = max(range(len(actual)),key=lambda i:overlap[i])
            match = actual[index] if overlap[index] else None
            matched.append({"reference":target["text"],"covered":match is not None,
                            "matched_span":index if match else None,
                            "start_error_ms":abs(match["start_ms"]-target["start_ms"]) if match else None,
                            "end_error_ms":abs(match["end_ms"]-target["end_ms"]) if match else None})
        errors = edit_distance(reference,hypothesis)
        evidence = {"fixture":"eSpeak NG cmn synthetic Mandarin; not natural speech",
                    "model":os.getenv("FOCUSFLOW_WHISPER_MODEL","small"),"word_timestamps":True,"duration_ms":duration,
                    "elapsed_s":round(elapsed,3),"rtf":round(elapsed/(duration/1000),3),
                    "reference_chars":len(reference),"edit_errors":errors,"cer":round(errors/len(reference),4),
                    "reference":boundaries,"transcript":actual,"timing":matched}
        result=json.dumps(evidence,ensure_ascii=False,indent=2)
        print(result)
        if args.output:
            args.output.write_text(result+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
