"""Public install landing page; only a configured APK is served."""
from io import BytesIO
import os
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, Response

router=APIRouter(include_in_schema=False)


def public_base():
    value=os.getenv("FOCUSFLOW_PUBLIC_BASE_URL","").rstrip("/")
    url=urlsplit(value)
    if url.scheme!="https" or not url.hostname or url.username or url.password or url.query or url.fragment or url.path:
        raise HTTPException(404,{"code":"public_download_not_configured"})
    return value


def apk_path(shared=False):
    value=os.getenv("FOCUSFLOW_SHARED_APK" if shared else "FOCUSFLOW_RELEASE_APK","")
    path=Path(value)
    if not value or path.suffix!=".apk" or not path.is_file():
        raise HTTPException(404,{"code":"release_not_available"})
    return path


@router.get("/")
def landing():
    public_base()
    links = []
    for shared, label, href in ((True, "下載跨平台 Android APK", "/download-shared.apk"),
                                (False, "下載原生 Android APK", "/download.apk")):
        try:
            apk_path(shared)
        except HTTPException:
            continue
        links.append(f'<a href="{href}" style="margin-top:10px">{label}</a>')
    if not links:
        raise HTTPException(404, {"code": "release_not_available"})
    return HTMLResponse("""<!doctype html><html lang="zh-Hant"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FocusFlow — 課程 AI 助教</title>
<style>body{background:#eef5f2;color:#19312b;font:16px system-ui,sans-serif;margin:0}
main{max-width:520px;margin:8vh auto;padding:28px;background:#fff;border-radius:16px}
h1{font-size:2rem;margin:0 0 12px}p{line-height:1.6}
a{display:block;background:#176b63;color:white;text-decoration:none;padding:15px;border-radius:10px;text-align:center}
img{display:block;width:min(240px,80%);margin:24px auto}small{color:#52685f}</style>
<main><h1>FocusFlow</h1><p>課程影片 AI 助教。觀看課程、對話提問、來源跳轉與學習測驗。</p>
<a href="/app/">開啟網頁版</a>""" + "".join(links) + """<img src="/install-qr.svg" alt="掃描安裝頁 QR Code">
<p>Android 8.0 以上。下載後開啟 APK，依系統提示允許此次安裝。登入後由教師指派課程。</p>
<small>請僅安裝由此頁提供的正式簽章版本。</small></main></html>""",
        headers={"Cache-Control":"no-cache","Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; frame-ancestors 'none'"})


@router.get("/download.apk")
def download():
    public_base()
    return FileResponse(apk_path(),filename="focusflow.apk",media_type="application/vnd.android.package-archive",
                        headers={"Cache-Control":"no-cache","X-Content-Type-Options":"nosniff"})


@router.get("/download-shared.apk")
def download_shared():
    public_base()
    return FileResponse(apk_path(shared=True), filename="focusflow-shared.apk",
                        media_type="application/vnd.android.package-archive",
                        headers={"Cache-Control":"no-cache","X-Content-Type-Options":"nosniff"})


@router.get("/install-qr.svg")
def qr():
    import segno
    try:
        apk_path(shared=True)
    except HTTPException:
        apk_path()
    target=public_base()+"/"
    output=BytesIO()
    segno.make(target,error="m").save(output,kind="svg",scale=5,border=4,light="#ffffff",dark="#17332b")
    return Response(output.getvalue(),media_type="image/svg+xml",headers={"Cache-Control":"no-cache"})
