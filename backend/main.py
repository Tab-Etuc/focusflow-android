import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from backend.auth import router as auth_router
from backend.config import Settings
from backend.db import Database
from backend.courses import router as courses_router
from backend.enrollment import router as enrollment_router
from backend.videos import router as videos_router
from backend.video_manage import router as video_manage_router
from backend.ai import AI
from backend.qa import router as qa_router
from backend.progress import router as progress_router
from backend.notifications import router as notifications_router
from backend.admin import router as admin_router
from backend.session import router as session_router
from backend.profile import router as profile_router
from backend.reports import router as reports_router
from backend.mail import Mailer
from backend.line import LineClient,router as line_router
from backend.short_scripts import router as short_scripts_router
from backend.short_assets import router as short_assets_router
from backend.short_render_jobs import router as short_render_router
from backend.youtube import YouTube
from backend.lecture_youtube import router as lecture_youtube_router
from backend.quiz import router as quiz_router
from backend.public import router as public_router
from backend.web_support import router as web_router
from backend.offline import router as offline_router
from backend.limits import RequestLimits
from backend.classroom import router as classroom_router
from backend.lab import router as lab_router
from backend.study import router as study_router
from backend.voice import router as voice_router
from backend.reverse_classroom import router as reverse_router
from backend.feature_parity import router as feature_router
from backend.short_lifecycle import router as short_lifecycle_router
from backend.line_login import LineLogin,router as line_login_router
from backend.short_studio import router as studio_router
from backend.media_consent import router as consent_router
from backend.multimodal import MultimodalProvider,router as multimodal_router


def create_app(settings: Settings | None = None):
    @asynccontextmanager
    async def lifespan(app):
        app.state.settings = settings or Settings.from_env()
        app.state.db = Database(app.state.settings.data_dir)
        app.state.mailer = Mailer.from_env()
        app.state.line = LineClient.from_env()
        app.state.line_login = LineLogin.from_env()
        app.state.multimodal = MultimodalProvider.from_env()
        app.state.youtube = YouTube.from_env()
        provider = AI(app.state.settings, usage_db=app.state.db)
        app.state.ai = provider
        app.state.answer_tasks = set()
        try:
            yield
        finally:
            if app.state.answer_tasks:
                await asyncio.gather(*app.state.answer_tasks, return_exceptions=True)
            provider.close()
            app.state.youtube.close()

    app = FastAPI(title="FocusFlow", lifespan=lifespan)
    app.add_middleware(RequestLimits)
    # Capacitor's packaged assets use this fixed local HTTPS origin; bearer-only API.
    app.add_middleware(CORSMiddleware, allow_origins=["https://localhost"], allow_methods=["GET","POST","PUT","PATCH","DELETE","OPTIONS"], allow_headers=["Authorization","Content-Type","Range","Accept"], expose_headers=["Content-Range","Accept-Ranges"])
    app.include_router(auth_router)
    app.include_router(session_router)
    app.include_router(profile_router)
    app.include_router(courses_router)
    app.include_router(enrollment_router)
    app.include_router(videos_router)
    app.include_router(video_manage_router)
    app.include_router(qa_router)
    app.include_router(progress_router)
    app.include_router(notifications_router)
    app.include_router(admin_router)
    app.include_router(reports_router)
    app.include_router(line_router)
    app.include_router(line_login_router)
    app.include_router(short_scripts_router)
    app.include_router(short_assets_router)
    app.include_router(short_render_router)
    app.include_router(lecture_youtube_router)
    app.include_router(quiz_router)
    app.include_router(public_router)
    app.include_router(web_router)
    app.include_router(offline_router)
    app.include_router(classroom_router)
    app.include_router(lab_router)
    app.include_router(study_router)
    app.include_router(voice_router)
    app.include_router(reverse_router)
    app.include_router(feature_router)
    app.include_router(short_lifecycle_router)
    app.include_router(studio_router)
    app.include_router(consent_router)
    app.include_router(multimodal_router)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, error):
        # Never reflect input passwords or private request fields.
        return JSONResponse(status_code=422, content={"detail": [
            {"loc": item["loc"], "msg": item["msg"]} for item in error.errors()
        ]})

    @app.get("/health")
    def health():
        return {"status": "ok", "ai_configured": app.state.ai.configured}

    return app


app = create_app()
