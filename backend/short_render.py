"""Shared, deterministic MP4 renderer for educational shorts and app demos."""
from __future__ import annotations

import asyncio
import math
import os
import re
import subprocess
import tempfile
import wave
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FPS = 30
RATE = 24000
MAX_SECONDS = 90
PALETTE = ("#087E83", "#6456C5", "#C47732", "#176CA7")
SCREEN_BOX = (120, 92, 1680, 900)


class RenderError(RuntimeError):
    pass


@dataclass(frozen=True)
class Beat:
    title: str
    narration: str
    clip: Path | None = None
    seconds: float | None = None


@lru_cache(maxsize=64)
def font(size: int):
    candidates = [
        (os.getenv("FOCUSFLOW_VIDEO_FONT", ""), 0),
        (str(Path.home() / ".local/share/fonts/NotoSansCJKtc-Regular.otf"), 0),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 3),
        ("/usr/share/fonts/opentype/noto/NotoSansCJKtc-Regular.otf", 0),
        ("C:/Windows/Fonts/msjh.ttc", 0),
    ]
    for path, index in candidates:
        if path and Path(path).is_file():
            return ImageFont.truetype(path, size, index=index)
    raise RenderError("video_font_unavailable")


def lines(text, face, width):
    result = []
    for paragraph in text.splitlines() or [""]:
        line = ""
        tokens = re.findall(r"[A-Za-z0-9_]+(?:[ -][A-Za-z0-9_]+)*|[^A-Za-z0-9_]", paragraph)
        for token in tokens:
            if face.getlength(token) > width:
                token = token.strip()
                parts = list(token)
            else:
                parts = [token]
            for part in parts:
                if line and face.getlength(line + part) > width:
                    result.append(line.rstrip())
                    line = part.lstrip()
                else:
                    line += part
        if line:
            result.append(line)
    return result


def draw_text(draw, xy, text, width, size, color, *, max_lines=None):
    while size >= 22:
        face = font(size)
        wrapped = lines(text, face, width)
        if max_lines is None or len(wrapped) <= max_lines:
            break
        size -= 2
    else:
        raise RenderError("video_text_too_long")
    y = xy[1]
    for line in wrapped:
        draw.text((xy[0], y), line, font=face, fill=color)
        y += int(size * 1.38)
    return y


def split_narration(text, limit=48):
    # Retain every character and split at Chinese sentence/phrase boundaries.
    pieces = re.split(r"(?<=[。！？；，、])", text.strip())
    chunks, current = [], ""
    for piece in pieces:
        if not piece:
            continue
        if len(current + piece) > limit and current:
            chunks.append(current)
            current = ""
        while len(piece) > limit:
            chunks.append(piece[:limit])
            piece = piece[limit:]
        current += piece
    if current:
        chunks.append(current)
    return chunks


def tutorial_beats(script):
    beats = [Beat(script["title"], chunk) for chunk in split_narration(script["hook"])]
    for index, scene in enumerate(script["scenes"], 1):
        for chunk in split_narration(scene["narration"]):
            beats.append(Beat(f"觀念 {index:02d}", chunk))
    if len(beats) > 18 or sum(len(b.narration) for b in beats) > 420:
        raise RenderError("video_script_too_long")
    return beats


def ffmpeg(*args, timeout=90):
    import imageio_ffmpeg
    try:
        subprocess.run(
            [imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel", "error",
             "-filter_threads", "2", "-filter_complex_threads", "2", "-y", *map(str, args)],
            check=True, timeout=timeout, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
    except (OSError, subprocess.SubprocessError):
        raise RenderError("video_encoding_failed") from None


async def synthesize(beats, folder):
    import edge_tts
    gate = asyncio.Semaphore(3)

    async def one(index, beat):
        path = folder / f"voice-{index}.mp3"
        async with gate:
            for attempt in range(2):
                try:
                    await asyncio.wait_for(
                        edge_tts.Communicate(
                            beat.narration,
                            os.getenv("FOCUSFLOW_TTS_VOICE", "zh-TW-HsiaoChenNeural"),
                            rate="+8%",
                        ).save(str(path)), timeout=30,
                    )
                    if path.stat().st_size > 1000:
                        return path
                except Exception:
                    if attempt == 1:
                        break
            raise RenderError("video_tts_failed")

    return await asyncio.gather(*(one(i, beat) for i, beat in enumerate(beats)))


def read_pcm(path):
    with wave.open(str(path), "rb") as stream:
        return np.frombuffer(stream.readframes(stream.getnframes()), dtype="<i2").astype(np.float32) / 32768


def write_pcm(path, samples):
    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(RATE)
        stream.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())


def prepare_audio(beats, paths, folder):
    tracks, frames = [], []
    for index, (beat, mp3) in enumerate(zip(beats, paths, strict=True)):
        pcm = folder / f"voice-{index}.wav"
        ffmpeg("-i", mp3, "-ac", "1", "-ar", RATE, pcm)
        voice = read_pcm(pcm)
        if not len(voice) or np.max(np.abs(voice)) < .001:
            raise RenderError("video_empty_narration")
        requested = beat.seconds
        if requested is not None:
            target = max(.1, requested - .24)
            tempo = max(1., len(voice) / RATE / target)
            if tempo > 1.65:
                raise RenderError("video_narration_does_not_fit")
            if tempo > 1.01:
                ffmpeg("-i", mp3, "-af", f"atempo={tempo:.5f}", "-ac", "1", "-ar", RATE, pcm)
                voice = read_pcm(pcm)
        count = round(requested * FPS) if requested is not None else math.ceil((len(voice) / RATE + .45) * FPS)
        if len(voice) > count * RATE // FPS:
            raise RenderError("video_narration_does_not_fit")
        track = np.zeros(count * RATE // FPS, dtype=np.float32)
        start = min(int(.12 * RATE), len(track) - len(voice))
        track[start:start + len(voice)] = voice
        tracks.append(track)
        frames.append(count)
    if sum(frames) > MAX_SECONDS * FPS:
        raise RenderError("video_script_too_long")
    return np.concatenate(tracks), frames


def soundtrack(length):
    """Original synthesized ambient music; no third-party music asset."""
    track = np.zeros(length, dtype=np.float32)
    chords = ((48, 55, 60, 64), (45, 52, 57, 60), (41, 48, 53, 57), (43, 50, 55, 59))
    for index, start in enumerate(range(0, length, RATE * 2)):
        n = min(RATE * 3, length - start)
        t = np.arange(n, dtype=np.float32) / RATE
        envelope = np.minimum(1, t / .45) * np.minimum(1, (n / RATE - t) / .65)
        chord = chords[index % len(chords)]
        pad = sum(np.sin(2 * np.pi * 440 * 2 ** ((note - 69) / 12) * t) for note in chord)
        track[start:start + n] += .008 * pad * envelope
        for offset, note in enumerate(chord[1:]):
            pos = start + int(offset * .45 * RATE)
            size = min(RATE, length - pos)
            if size <= 0:
                continue
            x = np.arange(size, dtype=np.float32) / RATE
            freq = 440 * 2 ** ((note + 12 - 69) / 12)
            track[pos:pos + size] += .018 * np.sin(2 * np.pi * freq * x) * np.minimum(1, x / .025) * np.exp(-5 * x)
    fade = min(RATE, length // 2)
    if fade:
        track[:fade] *= np.linspace(0, 1, fade)
        track[-fade:] *= np.linspace(1, 0, fade)
    return track


@lru_cache(maxsize=2)
def background(width, height):
    # Soft paper-like gradient and restrained brand accents.
    x = np.linspace(0, 1, width, dtype=np.float32)[None, :]
    y = np.linspace(0, 1, height, dtype=np.float32)[:, None]
    shade = np.clip(.6 * x + .4 * y, 0, 1)
    rgb = np.stack([247 - 17 * shade, 250 - 7 * shade, 252 - 2 * shade], axis=-1).astype("uint8")
    return Image.fromarray(rgb, "RGB")


def card(beat, index, total, size, title, *, screen=False):
    width, height = size
    if screen:
        image = Image.new("RGB", size, "#102E29")
        draw = ImageDraw.Draw(image)
        x, y, w, h = SCREEN_BOX
        draw.text((x, 23), "FocusFlow", font=font(43), fill="#D4F3E3")
        draw.text((x + 255, 25), beat.title, font=font(38), fill="#FFFFFF")
        draw.text((width - x - 125, 30), f"{index + 1:02d} / {total:02d}", font=font(28), fill="#A8D6C0")
        draw.rounded_rectangle((x - 3, y - 3, x + w + 3, y + h + 3), 13, fill="#325849")
        if beat.clip.suffix.lower() in {".png", ".jpg", ".jpeg"}:
            with Image.open(beat.clip) as source:
                shot = source.convert("RGB")
                shot.thumbnail((w, h), Image.Resampling.LANCZOS)
                image.paste(shot, (x + (w - shot.width) // 2, y + (h - shot.height) // 2))
        draw_text(draw, (x, 1009), beat.narration, w, 36, "#FFFFFF", max_lines=1)
        return image
    wide = width > height
    image = background(width, height).copy()
    draw = ImageDraw.Draw(image)
    accent = PALETTE[index % len(PALETTE)]
    ink = "#102D3A"
    muted = "#4C6671"
    margin = 96 if wide else 80
    draw.rounded_rectangle((margin, margin, margin + 60, margin + 60), 18, fill=accent)
    draw.line((margin + 15, margin + 30, margin + 30, margin + 45, margin + 47, margin + 15), fill="white", width=6)
    draw.text((margin + 80, margin + 3), "FocusFlow", font=font(38), fill=ink)
    draw.text((margin, margin + 86), "AI 學習助手  /  " + ("DEMO" if wide else "課程精華"), font=font(27), fill=muted)
    draw.rounded_rectangle((margin, height - 84, width - margin, height - 69), 7, fill="#D7E4E8")
    draw.rounded_rectangle((margin, height - 84, margin + round((width - 2 * margin) * (index + 1) / total), height - 69), 7, fill=accent)
    draw.text((margin, height - 62), f"{index + 1:02d} / {total:02d}", font=font(25), fill=muted)
    if wide:
        draw_text(draw, (margin, 295), beat.title, 1000, 72, ink, max_lines=2)
        draw.rounded_rectangle((margin, 560, 1100, 850), 42, fill="#FFFFFF", outline="#D7E4E8", width=2)
        draw.rounded_rectangle((margin + 30, 590, margin + 42, 810), 6, fill=accent)
        draw_text(draw, (margin + 76, 610), beat.narration, 850, 44, ink, max_lines=3)
        if beat.clip is not None:
            # Phone frame surrounds genuine captured screen footage or stills.
            draw.rounded_rectangle((1280, 70, 1790, 1010), 62, fill="#102D3A")
            draw.rounded_rectangle((1298, 88, 1772, 992), 42, fill="#F1F6F6")
            if beat.clip.suffix.lower() in {".png", ".jpg", ".jpeg"}:
                with Image.open(beat.clip) as source:
                    shot=source.convert("RGB")
                    shot.thumbnail((448,876),Image.Resampling.LANCZOS)
                    image.paste(shot,(1311+(448-shot.width)//2,102+(876-shot.height)//2))
        else:
            # Branded opening, without a fabricated application screenshot.
            draw.rounded_rectangle((1250, 145, 1790, 935), 64, fill="#102D3A")
            draw.rounded_rectangle((1400, 220, 1640, 460), 64, fill="#087E83")
            draw.line((1460, 340, 1505, 390, 1585, 290), fill="white", width=18)
            draw.text((1335,505),"FocusFlow",font=font(56),fill="#FFFFFF")
            for idx,label in enumerate(("課程學習","AI 即時解惑","短影音複習")):
                y=620+idx*82
                draw.rounded_rectangle((1320,y,1720,y+65),30,fill="#214552")
                draw.text((1350,y+6),label,font=font(32),fill="#B9EBE5")
    else:
        draw_text(draw, (margin, 250), title, width - 2 * margin, 68, ink, max_lines=2)
        draw.rounded_rectangle((margin, 495, width - margin, 1150), 50, fill="#FFFFFF", outline="#D7E4E8", width=3)
        # Abstract motion-card illustration: only source-backed narration, never generated facts.
        draw.rounded_rectangle((margin + 48, 545, margin + 250, 610), 30, fill=accent)
        draw_text(draw, (margin + 75, 554), beat.title if index else "重點導讀", 160, 32, "#FFFFFF", max_lines=1)
        phrases = [part.strip() for part in re.split(r"[，。！？；：、]", beat.narration) if part.strip()]
        # Use exact source phrases as focal points, avoiding invented diagram labels.
        key = next((part for part in phrases if re.search(r"[A-Za-z]{2,}", part)), (phrases or [beat.narration])[0])
        other = next((part for part in phrases if part != key), "")
        draw.rounded_rectangle((margin + 48, 665, width - margin - 48, 1000), 36, fill="#EDF6F5")
        draw.rounded_rectangle((margin + 75, 698, margin + 90, 955), 7, fill=accent)
        draw_text(draw, (margin + 125, 718), key, width - 2 * margin - 185, 57, ink, max_lines=3)
        if other:
            draw_text(draw, (margin + 65, 1030), other, width - 2 * margin - 130, 30, muted, max_lines=2)
        draw.rounded_rectangle((margin, 1210, width - margin, 1690), 42, fill="#102D3A")
        draw.text((margin + 48, 1250), "重點字幕", font=font(32), fill="#8DDDD9")
        draw_text(draw, (margin + 48, 1330), beat.narration, width - 2 * margin - 96, 55, "#FFFFFF", max_lines=5)
        draw.text((margin, 1750), "AI 輔助製作 · 課程內容", font=font(29), fill=muted)
    return image


def render(beats, output: Path, *, size=(1080, 1920), title="課程精華", voice_provider=None, screen=False):
    """Render segmented narration with synchronized captions and optional real app clips."""
    if (not beats or size not in ((1080, 1920), (1920, 1080))
            or (screen and (size != (1920, 1080) or any(beat.clip is None for beat in beats)))):
        raise RenderError("invalid_video_plan")
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="focusflow-render-", dir=output.parent) as tmp:
        folder = Path(tmp)
        paths = (voice_provider or (lambda items, target: asyncio.run(synthesize(items, target))))(beats, folder)
        voice, frame_counts = prepare_audio(beats, paths, folder)
        peak = max(float(np.max(np.abs(voice))), .001)
        mixed = voice * min(1.5, .83 / peak) + soundtrack(len(voice))
        audio = folder / "audio.wav"
        write_pcm(audio, mixed)
        segments = []
        for i, (beat, frames) in enumerate(zip(beats, frame_counts, strict=True)):
            duration = frames / FPS
            png = folder / f"card-{i}.png"
            card(beat, i, len(beats), size, title, screen=screen).save(png)
            target = folder / f"scene-{i}.mp4"
            fade = f"fade=t=in:st=0:d=0.12:color=0xf7fafc,fade=t=out:st={max(0, duration-.12):.4f}:d=0.12:color=0xf7fafc"
            if beat.clip is not None and beat.clip.suffix.lower() not in {".png", ".jpg", ".jpeg"}:
                # Letterbox real footage; repeat the final frame when short.
                x, y, w, h = SCREEN_BOX if screen else (1311, 102, 448, 876)
                fill = "0x102e29" if screen else "0xf1f6f6"
                ffmpeg("-loop", "1", "-framerate", FPS, "-i", png, "-i", beat.clip,
                       "-filter_complex",
                       f"[1:v]fps={FPS},scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color={fill},setsar=1,tpad=stop_mode=clone:stop_duration={duration}[capture];[0:v][capture]overlay={x}:{y},{fade}[v]",
                       "-map", "[v]", "-an", "-frames:v", frames, "-c:v", "libx264", "-threads", "3",
                       "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", target)
            else:
                motion = f"zoompan=z='1+0.018*on/{frames}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={size[0]}x{size[1]}:fps={FPS},{fade}"
                ffmpeg("-loop", "1", "-framerate", FPS, "-i", png, "-vf", motion, "-an", "-frames:v", frames,
                       "-c:v", "libx264", "-threads", "3", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", target)
            segments.append(target)
        manifest = folder / "concat.txt"
        manifest.write_text("".join(f"file '{path.name}'\n" for path in segments), encoding="utf-8")
        completed = folder / "final.mp4"
        ffmpeg("-f", "concat", "-safe", "1", "-i", manifest, "-i", audio, "-map", "0:v", "-map", "1:a",
               "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", completed)
        import av
        with av.open(str(completed)) as media:
            expected = sum(frame_counts) / FPS
            if not media.streams.video or not media.streams.audio or abs(media.duration / 1e6 - expected) > .15:
                raise RenderError("video_validation_failed")
        completed.replace(output)
    return round(sum(frame_counts) / FPS * 1000)
