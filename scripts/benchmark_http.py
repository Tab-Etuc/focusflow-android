"""Real loopback HTTP load with a disposable synthetic SQLite dataset."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time

import httpx

from backend.db import Database
from backend.session import _digest


def percentile(values, q):
    return sorted(values)[math.ceil(len(values)*q)-1]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="focusflow-perf-") as temporary:
        directory=Path(temporary)/"db"
        db=Database(directory)
        now=int(time.time())
        token=secrets.token_urlsafe(32)
        with db.transaction() as conn:
            conn.executemany("INSERT INTO users(id,name,email,password,role,created_at) VALUES(?,?,?,?,?,?)",
                             [(1,"Fixture teacher","teacher@example.test","disabled-fixture","teacher",now),
                              (2,"Fixture student","student@example.test","disabled-fixture","student",now)])
            conn.execute("INSERT INTO sessions VALUES(?,?,?)",(_digest(token),2,now+3600))
            conn.executemany("INSERT INTO courses(id,owner_id,name,status,created_at,updated_at) VALUES(?,1,?,'published',?,?)",
                             [(i,f"Course {i}",now,now) for i in range(1,501)])
            conn.executemany("INSERT INTO enrollments VALUES(?,2,1,?,?)",[(i,now,now) for i in range(1,101)])
            conn.executemany("INSERT INTO videos(id,owner_id,title,source_kind,source_key,youtube_id,status,duration_ms,created_at,updated_at) VALUES(?,1,?,'youtube',?,?,'completed',60000,?,?)",
                             [(i,f"Fixture {i}",f"youtube:{i:011d}",f"{i:011d}",now,now) for i in range(1,101)])
            conn.executemany("INSERT INTO course_videos VALUES(?,?)",[(i,i) for i in range(1,101)])
            conn.executemany("INSERT INTO segments(video_id,start_ms,end_ms,text,terms,vector,model,dimension) VALUES(?,?,?,?,?,?,?,?)",
                             [(v,n*1000,(n+1)*1000,f"SQL fixture {n}","SQL fixture",bytes(16),"fixture",4) for v in range(1,101) for n in range(50)])
        env={k:v for k,v in os.environ.items() if not k.startswith(("FOCUSFLOW_","LLM_","EMBEDDING_","LINE_","SMTP_","YOUTUBE_"))}
        env.update(FOCUSFLOW_DATA_DIR=str(directory),PYTHONPATH=str(root))
        with socket.socket() as probe:
            probe.bind(("127.0.0.1",0));port=probe.getsockname()[1]
        server=subprocess.Popen([sys.executable,"-m","uvicorn","backend.main:app","--host","127.0.0.1","--port",str(port)],
                                cwd=temporary,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}",timeout=10,
                              limits=httpx.Limits(max_connections=20,max_keepalive_connections=20)) as client:
                for _ in range(100):
                    if server.poll() is not None: raise RuntimeError("API exited")
                    try:
                        if client.get("/health").status_code==200: break
                    except httpx.HTTPError: pass
                    time.sleep(.1)
                else: raise RuntimeError("API startup timeout")
                headers={"Authorization":"Bearer "+token}
                assert client.get("/courses/101",headers=headers).status_code==404
                assert client.get("/courses/1/videos/1/transcript").status_code==401
                routes=("/courses?limit=20","/dashboard","/courses/1/videos","/courses/1/progress","/courses/1/videos/1/transcript?limit=50")
                for route in routes: client.get(route,headers=headers).raise_for_status()
                def request(index):
                    route=routes[index%len(routes)]
                    start=time.perf_counter()
                    response=client.get(route,headers=headers)
                    response.raise_for_status()
                    return route,(time.perf_counter()-start)*1000
                started=time.perf_counter()
                with ThreadPoolExecutor(max_workers=20) as pool:
                    results=list(pool.map(request,range(500)))
                elapsed=time.perf_counter()-started
                memory={}
                for line in Path(f"/proc/{server.pid}/status").read_text().splitlines():
                    if line.startswith(("VmRSS:","VmHWM:")):
                        key,value=line.split(":",1);memory[key+"_MiB"]=round(int(value.split()[0])/1024,2)
                evidence={"dataset":{"courses":500,"enrollments":100,"videos":100,"segments":5000},
                          "requests":len(results),"concurrency":20,"error_count":0,
                          "rps":round(len(results)/elapsed,2),"rss":memory,
                          "routes":{route:{"p50_ms":round(percentile([ms for r,ms in results if r==route],.5),2),
                                           "p95_ms":round(percentile([ms for r,ms in results if r==route],.95),2)}
                                    for route in routes}}
                result=json.dumps(evidence,ensure_ascii=False,indent=2)
                print(result)
                if args.output: args.output.write_text(result+"\n")
        finally:
            server.terminate()
            try: server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill();server.wait()


if __name__=="__main__":
    main()
