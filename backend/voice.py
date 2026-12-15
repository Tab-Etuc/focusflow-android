"""Natural Taiwan Mandarin speech shared by interactive lessons and video rendering."""
import asyncio
import os
from functools import lru_cache
from threading import BoundedSemaphore, Lock
from time import monotonic
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from backend.qa import student_actor
from backend.session import require_role

router = APIRouter(prefix="/classroom", tags=["classroom voice"])
_slots = BoundedSemaphore(4)
_rate_lock = Lock()
_usage = {}
_RATE_WINDOW = 3600


class VoiceError(RuntimeError):
    pass


def voice_name(speaker):
    if speaker == "student":
        return os.getenv("FOCUSFLOW_TTS_STUDENT_VOICE", "zh-TW-HsiaoYuNeural")
    return os.getenv("FOCUSFLOW_TTS_VOICE", "zh-TW-HsiaoChenNeural")


async def synthesize_voice(text, voice, timeout=20):
    try:
        import edge_tts
    except ImportError:
        raise VoiceError("video_tts_failed") from None

    async def generate():
        result = bytearray()
        async for chunk in edge_tts.Communicate(text, voice, rate="+8%").stream():
            if chunk["type"] == "audio":
                result.extend(chunk["data"])
                if len(result) > 1024 * 1024:
                    raise VoiceError("voice_too_large")
        if len(result) <= 1000:
            raise VoiceError("voice_empty")
        return bytes(result)

    for _ in range(2):
        try:
            return await asyncio.wait_for(generate(), timeout=timeout)
        except Exception:
            continue
    raise VoiceError("video_tts_failed")


@lru_cache(maxsize=96)
def cached_voice(text, voice):
    if not _slots.acquire(blocking=False):
        raise HTTPException(429, {"code": "voice_busy"})
    try:
        return asyncio.run(synthesize_voice(text, voice))
    except VoiceError:
        raise HTTPException(503, {"code": "video_tts_failed"}) from None
    finally:
        _slots.release()


class Speech(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=280)
    speaker: Literal["teacher", "student"]


@router.post("/speech")
def speech(body: Speech, request: Request, user=Depends(require_role("student"))):
    with request.app.state.db.snapshot() as conn:
        student_actor(conn, user["id"])
    now = monotonic()
    with _rate_lock:
        for key in [key for key, (start, _) in _usage.items() if now - start >= _RATE_WINDOW]:
            del _usage[key]
        start, count = _usage.get(user["id"], (now, 0))
        if count >= 120 or len(_usage) >= 2048 and user["id"] not in _usage:
            raise HTTPException(429, {"code": "voice_quota_exceeded"})
        _usage[user["id"]] = (start, count + 1)
    audio = cached_voice(body.text, voice_name(body.speaker))
    return Response(audio, media_type="audio/mpeg", headers={"Cache-Control": "private, no-store"})
