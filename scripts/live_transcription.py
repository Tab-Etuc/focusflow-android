"""Real local TTS fixture -> FFmpeg video -> Whisper -> live Embedding -> Q&A.
Requires libespeak-ng and the selected faster-whisper model. No external TTS.
"""
import ctypes as C
import ctypes.util
from dataclasses import replace
import json
from pathlib import Path
import os
import subprocess
from tempfile import TemporaryDirectory
import time
import uuid
import wave

from fastapi.testclient import TestClient
import imageio_ffmpeg

from backend.config import Settings
from backend.main import create_app
from backend.worker import Transcriber, process_one


def synthesize(path, text="A left join keeps every row from the left table. Missing matches on the right are filled with null values.", voice="en-us"):
    lib = C.CDLL(ctypes.util.find_library("espeak-ng") or "libespeak-ng.so.1")
    rate = lib.espeak_Initialize(2, 0, None, 0)  # synchronous PCM retrieval
    if rate <= 0:
        raise RuntimeError("eSpeak initialization failed")
    pcm = bytearray()
    callback_type = C.CFUNCTYPE(C.c_int, C.POINTER(C.c_short), C.c_int, C.c_void_p)

    @callback_type
    def capture(samples, count, events):
        if samples and count > 0:
            pcm.extend(C.string_at(samples, count * 2))
        return 0

    lib.espeak_SetSynthCallback.argtypes = [callback_type]
    lib.espeak_SetSynthCallback(capture)
    lib.espeak_SetVoiceByName.argtypes = [C.c_char_p]
    lib.espeak_Synth.argtypes = [C.c_void_p, C.c_size_t, C.c_uint, C.c_int, C.c_uint, C.c_uint, C.c_void_p, C.c_void_p]
    try:
        if lib.espeak_SetVoiceByName(voice.encode("ascii")) != 0:
            raise RuntimeError("Speech fixture voice unavailable")
        encoded = C.create_string_buffer(text.encode("utf-8"))
        if lib.espeak_Synth(encoded, len(encoded), 0, 1, 0, 1, None, None) != 0:
            raise RuntimeError("Speech generation failed")
        lib.espeak_Synchronize()
    finally:
        lib.espeak_Terminate()
    if len(pcm) < rate*2:
        raise RuntimeError("No fixture audio")
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(pcm)


def main():
    with TemporaryDirectory(prefix="focusflow-stt-") as tmp:
        directory = Path(tmp)
        audio = directory/"speech.wav"
        synthesize(audio)
        path = directory/"lesson.mp4"
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-v", "error",
                        "-f", "lavfi", "-i", "color=c=blue:s=320x180:r=24",
                        "-i", str(audio), "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-y", str(path)], check=True, timeout=30)
        settings = replace(Settings.from_env(), data_dir=directory/"data")
        os.environ["FOCUSFLOW_WHISPER_LANGUAGE"] = "en"
        with TestClient(create_app(settings)) as client:
            def account(role):
                email=uuid.uuid4().hex+"@example.test"
                response=client.post("/auth/register",json={"email":email,"name":role,"password":uuid.uuid4().hex})
                response.raise_for_status()
                with client.app.state.db.transaction() as conn:
                    conn.execute("UPDATE users SET role=? WHERE id=?",(role,response.json()["user"]["id"]))
                return email,{"Authorization":"Bearer "+response.json()["access_token"]}

            _, teacher=account("teacher")
            email, student=account("student")
            course=client.post("/courses",headers=teacher,json={"name":"Synthetic speech SQL","status":"published"}).json()["id"]
            root=f"/courses/{course}"
            client.post(root+"/enrollments",headers=teacher,json={"email":email}).raise_for_status()
            data=path.read_bytes()
            upload=client.post(root+"/uploads",headers=teacher,json={"filename":"lesson.mp4","size":len(data)}).json()["id"]
            client.put(root+f"/uploads/{upload}/chunks?offset=0",headers=teacher,content=data).raise_for_status()
            video=client.post(root+"/video-batches",headers=teacher,json={"items":[{"title":"SQL","upload_id":upload,"authorized":True}]}).json()["items"][0]["video_id"]
            start=time.monotonic()
            assert process_one(client.app.state.db,settings,client.app.state.ai,Transcriber())
            elapsed=round(time.monotonic()-start,2)
            result=client.get(root+f"/videos/{video}",headers=teacher).json()
            if result["status"]!="completed":
                raise RuntimeError(json.dumps(result,ensure_ascii=False))
            rows=client.get(root+f"/videos/{video}/transcript",headers=student).json()["items"]
            transcript=" ".join(row["text"] for row in rows)
            assert "left table" in transcript.lower(),transcript
            assert all(0<=r["start_ms"]<r["end_ms"]<=result["duration_ms"] for r in rows),rows
            conv=client.post(root+"/conversations",headers=student).json()["id"]
            response=client.post(root+f"/conversations/{conv}/messages",headers=student,json={"question":"LEFT JOIN 保留哪張表？"})
            response.raise_for_status()
            answer=response.json()
            assert answer["status"]=="answered" and any(word in answer["answer"].lower() for word in ("左表","左邊","左側","left table")),answer
            assert all(item["video_id"]==video for item in answer["citations"])
            topic=client.get(root+"/short-topics",headers=teacher).json()["items"][0]["topic"]
            start=time.monotonic()
            script=client.post(root+"/short-scripts",headers=teacher,json={"topic":topic})
            script.raise_for_status()
            version=script.json()["versions"][0]
            approved=client.post(root+f"/short-scripts/{script.json()['id']}/review",headers=teacher,json={"version":1,"action":"approve"})
            approved.raise_for_status()
            assert approved.json()["status"]=="approved"
            print(json.dumps({"duration_ms":result["duration_ms"],"stt_and_index_s":elapsed,"transcript":transcript,
                              "answer":answer["answer"],"citations":answer["citations"],"script":version["content"],
                              "script_and_approval_ms":round((time.monotonic()-start)*1000)},ensure_ascii=False))

if __name__=="__main__":
    main()
