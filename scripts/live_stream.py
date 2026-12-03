"""Exercise a true upstream stream and disconnect recovery over a real TCP socket."""
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

import httpx


def main():
    root=Path(__file__).resolve().parents[1]
    with TemporaryDirectory(prefix="focusflow-stream-") as temporary:
        password=secrets.token_hex(16)
        env={**os.environ,"FOCUSFLOW_DATA_DIR":str(Path(temporary)/"focusflow-ui-stream"),
             "FOCUSFLOW_UI_PASSWORD":password}
        subprocess.run([sys.executable,"-m","scripts.seed_android_smoke"],
                       cwd=root,env=env,check=True,timeout=60)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1",0))
            port=probe.getsockname()[1]
        process=subprocess.Popen([sys.executable,"-m","uvicorn","backend.main:app",
                                  "--host","127.0.0.1","--port",str(port)],
                                 cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}",timeout=180) as client:
                for _ in range(100):
                    if process.poll() is not None:
                        raise RuntimeError("Live API exited")
                    try:
                        if client.get("/health",timeout=1).status_code==200:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(.1)
                else:
                    raise RuntimeError("Live API unavailable")
                response=client.post("/auth/login",json={"email":"student@example.test","password":password,"role":"student"})
                response.raise_for_status()
                headers={"Authorization":"Bearer "+response.json()["access_token"]}
                course=client.get("/courses",headers=headers).json()["items"][0]["id"]
                prefix=f"/courses/{course}/conversations"
                conv=client.post(prefix,headers=headers).json()["id"]
                endpoint=prefix+f"/{conv}/messages"
                body={"question":"詳細說明 LEFT JOIN 與 NULL 的關係。","request_id":"live-stream-001"}
                previews=[]
                started=time.monotonic()
                with client.stream("POST",endpoint+"/stream",headers=headers,json=body) as response:
                    response.raise_for_status()
                    for line in response.iter_lines():
                        event=json.loads(line)
                        if event["type"]=="preview":
                            previews.append((round((time.monotonic()-started)*1000),event["answer"]))
                        elif event["type"]=="final":
                            final=event["message"]
                            break
                        elif event["type"]=="error":
                            raise RuntimeError(event["code"])
                    else:
                        raise RuntimeError("Missing final event")
                elapsed=round((time.monotonic()-started)*1000)
                assert previews, "Provider did not produce a visible pre-final delta"
                assert final["status"]=="answered" and final["citations"] and "NULL" in final["answer"],final
                assert previews[0][0]<elapsed
                next_body={"question":"那沒有配對資料時，右表欄位會如何？","request_id":"live-stream-002"}
                with client.stream("POST",endpoint+"/stream",headers=headers,json=next_body) as response:
                    response.raise_for_status()
                    first=json.loads(next(response.iter_lines()))
                    assert first["type"]=="progress"
                    disconnected_id=first["id"]
                for _ in range(100):
                    history=client.get(endpoint,headers=headers)
                    history.raise_for_status()
                    recovered=next((m for m in history.json()["items"] if m["id"]==disconnected_id),None)
                    if recovered and recovered["status"]!="pending":
                        break
                    time.sleep(.1)
                else:
                    raise RuntimeError("Disconnected message never completed")
                assert recovered["status"]=="answered" and recovered["citations"],recovered
                duplicate=client.post(endpoint,headers=headers,json=next_body)
                duplicate.raise_for_status()
                assert duplicate.json()==recovered
                print(json.dumps({"preview_events":len(previews),"first_preview_ms":previews[0][0],
                                  "final_ms":elapsed,"disconnect_recovered":True,
                                  "citation_id":final["citations"][0]["id"]},ensure_ascii=False))
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__=="__main__":
    main()
