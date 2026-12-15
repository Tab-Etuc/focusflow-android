"""Public install landing page; only a configured APK is served."""
from io import BytesIO
import os
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response

router=APIRouter(include_in_schema=False)
DEMO_VIDEO = Path(__file__).resolve().parent / "assets" / "focusflow-demo.mp4"


@router.get("/demo")
def demo_page():
    return HTMLResponse("""<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FocusFlow — Demo</title>
<style>html,body{margin:0;width:100%;height:100%;background:#000;overflow:hidden}
video{display:block;width:100%;height:100%;object-fit:contain}</style>
</head><body><video controls playsinline preload="auto" src="/demo/video.mp4"
aria-label="FocusFlow 30 秒介紹影片"></video></body></html>""",
        headers={"Cache-Control": "no-cache",
                 "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; media-src 'self'; frame-ancestors 'none'"})


@router.api_route("/demo/video.mp4", methods=["GET", "HEAD"])
def demo_video():
    if not DEMO_VIDEO.is_file():
        raise HTTPException(404, {"code": "demo_video_not_available"})
    return FileResponse(DEMO_VIDEO, media_type="video/mp4",
                        headers={"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"})


def public_base():
    value=os.getenv("FOCUSFLOW_PUBLIC_BASE_URL","").rstrip("/")
    url=urlsplit(value)
    if url.scheme!="https" or not url.hostname or url.username or url.password or url.query or url.fragment or url.path:
        raise HTTPException(404,{"code":"public_download_not_configured"})
    return value


def apk_path():
    value=os.getenv("FOCUSFLOW_RELEASE_APK","")
    path=Path(value)
    if not value or path.suffix!=".apk" or not path.is_file():
        raise HTTPException(404,{"code":"release_not_available"})
    return path


@router.get("/")
def landing():
    public_base()
    apk_path()
    return HTMLResponse("""<!doctype html><html lang="zh-Hant"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FocusFlow — 課程 AI 助教</title>
<style>body{background:#eef5f2;color:#19312b;font:16px system-ui,sans-serif;margin:0}
main{max-width:520px;margin:8vh auto;padding:28px;background:#fff;border-radius:16px}
h1{font-size:2rem;margin:0 0 12px}p{line-height:1.6}
a{display:block;background:#176b63;color:white;text-decoration:none;padding:15px;border-radius:10px;text-align:center}
img{display:block;width:min(240px,80%);margin:24px auto}small{color:#52685f}</style>
<main><h1>FocusFlow</h1><p>課程影片 AI 助教。觀看課程、對話提問、來源跳轉與學習測驗。</p>
<a href="/app/">開啟網頁版</a>
<a href="/download.apk" style="margin-top:10px">下載 Android APK</a><img src="/install-qr.svg" alt="掃描安裝頁 QR Code">
<p>Android 8.0 以上。下載後開啟 APK，依系統提示允許此次安裝。登入後由教師指派課程。</p>
<small>請僅安裝由此頁提供的正式簽章版本。</small></main></html>""",
        headers={"Cache-Control":"no-cache","Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; frame-ancestors 'none'"})


@router.get("/download.apk")
def download():
    public_base()
    return FileResponse(apk_path(),filename="focusflow.apk",media_type="application/vnd.android.package-archive",
                        headers={"Cache-Control":"no-cache","X-Content-Type-Options":"nosniff"})


@router.get("/download-shared.apk")
def previous_download_link():
    return RedirectResponse("/download.apk", status_code=308)


@router.get("/install-qr.svg")
def qr():
    import segno
    apk_path()
    target=public_base()+"/"
    output=BytesIO()
    segno.make(target,error="m").save(output,kind="svg",scale=5,border=4,light="#ffffff",dark="#17332b")
    return Response(output.getvalue(),media_type="image/svg+xml",headers={"Cache-Control":"no-cache"})
