import numpy as np
import pytest

from backend.short_render import Beat, RenderError, font, render, tutorial_beats, write_pcm
from backend.short_render_jobs import process_render
from test_session import account, headers
from test_short_assets import approved


def test_render_video(tmp_path):
    av = pytest.importorskip("av")
    pytest.importorskip("imageio_ffmpeg")
    try:
        font(32)
    except RenderError:
        pytest.skip("Install Noto Sans CJK TC")
    def test_voice(beats, folder):
        paths = []
        for i, beat in enumerate(beats):
            path = folder / f"fake-{i}.wav"
            samples = np.sin(np.arange(12000) * 2 * np.pi * 440 / 24000) * .2
            write_pcm(path, samples)
            paths.append(path)
        return paths
    path = tmp_path / "sample.mp4"
    assert render([Beat("SQL", "LEFT JOIN 保留左表。", seconds=1.5)], path, voice_provider=test_voice) == 1500
    with av.open(str(path)) as video:
        assert video.streams.video[0].width == 1080
        assert video.streams.video[0].height == 1920
        assert video.streams.audio[0].codec_context.name == "aac"
        assert abs(video.duration / 1e6 - 1.5) < .15
        assert len(list(video.decode(video=0))) == 45

    screen_path = tmp_path / "screen.mp4"
    with pytest.raises(RenderError, match="invalid_video_plan"):
        render([Beat("SQL", "字幕", seconds=1.5)], screen_path,
               size=(1920, 1080), screen=True, voice_provider=test_voice)
    assert render([Beat("操作展示", "教材操作。", path, 1.5)], screen_path,
                  size=(1920, 1080), screen=True, voice_provider=test_voice) == 1500
    with av.open(str(screen_path)) as video:
        assert (video.streams.video[0].width, video.streams.video[0].height) == (1920, 1080)
        assert video.streams.audio[0].codec_context.name == "aac"
        assert len(list(video.decode(video=0))) == 45


def test_render_job_permission_retry_and_publish(client):
    teacher, student, course, root, script, _ = approved(client)
    url = root + f"/short-scripts/{script}/render"
    body = {"version": 1, "ai_disclosed": True, "consent": True}
    assert client.post(url, headers=headers(student), json=body).status_code == 403
    _, outsider = account(client, "teacher")
    assert client.post(url, headers=headers(outsider), json=body).status_code == 404
    assert client.post(url, headers=headers(teacher), json={**body, "consent": False}).status_code == 422
    job = client.post(url, headers=headers(teacher), json=body)
    assert job.status_code == 202
    assert client.post(url, headers=headers(teacher), json=body).json()["id"] == job.json()["id"]
    state = client.app.state
    def fail(*args, **kwargs):
        raise RenderError("video_tts_failed")
    assert process_render(state.db, state.settings, fail)
    assert client.get(root + "/short-renders", headers=headers(teacher)).json()["items"][0]["status"] == "failed"
    assert client.post(url, headers=headers(teacher), json=body).json()["status"] == "pending"

    def fake_renderer(beats, path, **kwargs):
        assert beats[0].narration
        path.write_bytes(b"generated-media")
    assert process_render(state.db, state.settings, fake_renderer)
    assert not process_render(state.db, state.settings, fake_renderer)
    result = client.get(root + "/short-renders", headers=headers(teacher)).json()["items"][0]
    assert result["status"] == "completed"
    assert client.post(url, headers=headers(teacher), json=body).json()["asset_id"] == result["asset_id"]
    asset = root + f"/short-assets/{result['asset_id']}"
    assert client.get(asset + "/media", headers=headers(student)).status_code == 404
    assert client.get(asset + "/media", headers=headers(teacher)).content == b"generated-media"
    published = client.post(asset + "/review", headers=headers(teacher), json={"version": 1, "decision": "approve"})
    assert published.json()["status"] == "published"
    assert client.get(asset + "/media", headers=headers(student)).content == b"generated-media"
    assert client.get("/shorts", headers=headers(student)).json()["items"][0]["id"] == result["asset_id"]


def test_changed_course_discards_render(client):
    teacher, _, course, root, script, _ = approved(client)
    body = {"version": 1, "ai_disclosed": True, "consent": True}
    client.post(root + f"/short-scripts/{script}/render", headers=headers(teacher), json=body).raise_for_status()
    state = client.app.state
    def render_stale(beats, path, **kwargs):
        path.write_bytes(b"stale")
        with state.db.transaction() as conn:
            conn.execute("UPDATE courses SET revision=revision+1 WHERE id=?", (course,))
    assert process_render(state.db, state.settings, render_stale)
    assert client.get(root + "/short-renders", headers=headers(teacher)).json()["items"][0]["error"] == "course_changed"
    assert client.get(root + "/short-assets", headers=headers(teacher)).json()["items"] == []


def test_long_script_is_rejected():
    with pytest.raises(RenderError, match="video_script_too_long"):
        tutorial_beats({"title":"SQL","hook":"教學", "scenes":[{"narration":"測試"*400}]})
