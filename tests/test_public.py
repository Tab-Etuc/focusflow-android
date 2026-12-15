from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.limits import RequestLimits


def test_download_landing_and_qr(client,tmp_path,monkeypatch):
    assert client.get("/download.apk").status_code==404
    path=tmp_path/"release.apk"
    path.write_bytes(b"synthetic apk test")
    monkeypatch.setenv("FOCUSFLOW_PUBLIC_BASE_URL","https://example.test:8443")
    monkeypatch.setenv("FOCUSFLOW_RELEASE_APK",str(path))
    assert client.get("/").status_code==200
    response=client.get("/download.apk")
    assert response.content==path.read_bytes()
    assert response.headers["content-type"]=="application/vnd.android.package-archive"
    response=client.get("/install-qr.svg")
    assert response.status_code==200 and "<svg" in response.text
    assert client.get("/download.apk",headers={"Range":"bytes=0-8"}).status_code==206
    redirect=client.get("/download-shared.apk",follow_redirects=False)
    assert redirect.status_code==308 and redirect.headers["location"]=="/download.apk"
    assert client.get("/download-shared.apk").content==path.read_bytes()
    landing=client.get("/").text
    assert landing.count('href="/download.apk"')==1
    assert "下載 Android APK" in landing
    assert "download-shared" not in landing
    monkeypatch.delenv("FOCUSFLOW_RELEASE_APK")
    assert client.get("/").status_code==404
    assert client.get("/install-qr.svg").status_code==404


def test_public_demo_video(client):
    page = client.get("/demo")
    assert page.status_code == 200
    assert '<video controls playsinline' in page.text
    assert 'src="/demo/video.mp4"' in page.text
    assert "media-src 'self'" in page.headers["content-security-policy"]
    assert "<nav" not in page.text
    media = client.head("/demo/video.mp4")
    assert media.status_code == 200
    assert media.headers["content-type"] == "video/mp4"
    assert int(media.headers["content-length"]) > 1000
    partial = client.get("/demo/video.mp4", headers={"Range": "bytes=0-31"})
    assert partial.status_code == 206
    assert len(partial.content) == 32
    assert b"ftyp" in partial.content
    assert partial.headers["content-range"].startswith("bytes 0-31/")


def test_auth_rate_limit_and_content_size():
    app=FastAPI()
    app.add_middleware(RequestLimits,auth_per_minute=2,total_auth_per_minute=3)
    @app.post("/auth/register")
    def register():
        return {"ok":True}
    with TestClient(app) as client:
        assert client.post("/auth/register",content=b"x"*16385).status_code==413
        assert client.post("/auth/register").status_code==200
        assert client.post("/auth/register").status_code==429
