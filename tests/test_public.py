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
    assert client.get("/download-shared.apk").status_code==404
    monkeypatch.setenv("FOCUSFLOW_SHARED_APK",str(path))
    assert client.get("/download-shared.apk").content==path.read_bytes()
    assert "下載跨平台 Android APK" in client.get("/").text
    monkeypatch.delenv("FOCUSFLOW_RELEASE_APK")
    assert client.get("/").status_code==200
    assert client.get("/install-qr.svg").status_code==200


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
