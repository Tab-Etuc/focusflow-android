import argparse
import logging
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import wave

import numpy as np

from backend.ai import AI, ProviderError
from backend.config import Settings
from backend.db import Database
from backend.processing import Span, ProcessingError, claim_job, fail_job, finish_job, heartbeat, parse_captions, recover_stale
from backend.videos import MAX_FILE, cleanup_media, storage_path


class Transcriber:
    def __init__(self):
        self.model = None

    def duration(self,path, require_video=True):
        import av
        try:
            with av.open(str(path)) as container:
                if require_video and not container.streams.video:
                    raise ProcessingError("video_stream_required")
                if not container.duration or container.duration<=0:
                    raise ProcessingError("invalid_video_duration")
                return round(container.duration/1000)
        except ProcessingError:
            raise
        except (OSError, ValueError, av.FFmpegError):
            raise ProcessingError("invalid_media") from None

    def __call__(self,path,workdir):
        import imageio_ffmpeg
        from faster_whisper import WhisperModel
        audio = workdir/"audio.wav"
        try:
            subprocess.run(
                [imageio_ffmpeg.get_ffmpeg_exe(),"-nostdin","-v","error","-i",str(path),"-map","0:a:0",
                 "-ar","16000","-ac","1","-c:a","pcm_s16le","-y",str(audio)],
                check=True,timeout=1800,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            )
        except (OSError,subprocess.SubprocessError):
            raise ProcessingError("audio_extraction_failed") from None
        if self.model is None:
            self.model = WhisperModel(os.getenv("FOCUSFLOW_WHISPER_MODEL","small"),
                                      device=os.getenv("FOCUSFLOW_WHISPER_DEVICE","cpu"),
                                      compute_type=os.getenv("FOCUSFLOW_WHISPER_COMPUTE","int8"))
        language = os.getenv("FOCUSFLOW_WHISPER_LANGUAGE","zh") or None
        # FFmpeg already produced PCM. Passing an ndarray bypasses PyAV's
        # changing audio-decoder API and bounds RAM for long recordings.
        spans = []
        with wave.open(str(audio), "rb") as stream:
            if (stream.getframerate(), stream.getnchannels(), stream.getsampwidth()) != (16000, 1, 2):
                raise ProcessingError("invalid_audio_format")
            block_frames = 15 * 60 * 16000
            while raw := stream.readframes(block_frames):
                offset = (stream.tell() - len(raw) // 2) * 1000 / 16000
                samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
                result, _ = self.model.transcribe(samples, language=language, beam_size=5, vad_filter=True, word_timestamps=True)
                spans.extend(Span(round(offset + segment.start * 1000),
                                  round(offset + segment.end * 1000), segment.text.strip())
                             for segment in result)
        return spans


def process_one(db, settings, ai, transcriber):
    job = claim_job(db)
    if not job:
        return False
    stop = threading.Event()

    def maintain():
        while not stop.wait(20):
            if not heartbeat(db,job):
                break

    thread = threading.Thread(target=maintain,daemon=True)
    thread.start()
    try:
        with db.connect() as conn:
            caption = conn.execute("SELECT * FROM video_captions WHERE video_id=?", (job["id"],)).fetchone()
        with tempfile.TemporaryDirectory(prefix="focusflow-",dir=settings.data_dir) as tmp:
            workdir = Path(tmp)
            path = storage_path(settings.data_dir, job["storage_id"])
            if not path.is_file():
                raise ProcessingError("source_file_missing")
            duration = transcriber.duration(path)
            spans = parse_captions(caption["content"]) if caption else transcriber(path, workdir)
            finish_job(db,job,spans,duration,ai)
    except (ProcessingError,ProviderError) as error:
        fail_job(db,job,str(error))
    except Exception as error:
        # Log only the exception class, never media contents or provider bodies.
        logging.getLogger(__name__).error("Video processing failed (%s)", type(error).__name__)
        fail_job(db,job,"processing_failed")
    finally:
        stop.set()
        thread.join(timeout=5)
    return True


def main():
    from backend.short_render_jobs import process_render
    parser = argparse.ArgumentParser()
    parser.add_argument("--once",action="store_true")
    args = parser.parse_args()
    settings = Settings.from_env()
    db = Database(settings.data_dir)
    ai = AI(settings)
    transcriber = Transcriber()
    try:
        while True:
            recover_stale(db)
            cleanup_media(db,settings.data_dir)
            rendered = process_render(db,settings)
            worked = process_one(db,settings,ai,transcriber) or rendered
            if args.once:
                break
            if not worked:
                time.sleep(2)
    finally:
        ai.close()


if __name__ == "__main__":
    main()
