from dataclasses import dataclass, field
import os
from pathlib import Path

from dotenv import dotenv_values


def external_env():
    """Read optional private service settings; process env has precedence."""
    local = dotenv_values(".env")
    path = os.getenv("FOCUSFLOW_INTEGRATIONS_CONFIG") or Path.home() / ".config/focusflow/integrations.env"
    private = dotenv_values(path) if Path(path).is_file() else {}
    return {**local, **private, **os.environ}


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    session_hours: int = 168
    daily_questions: int = 5
    monthly_user_questions: int = 150
    monthly_total_questions: int = 3000
    llm_url: str = ""
    llm_model: str = ""
    llm_key: str = field(default="", repr=False)
    embedding_url: str = ""
    embedding_model: str = ""
    embedding_key: str = field(default="", repr=False)
    lab_daily_generations: int = 30
    lab_total_generations: int = 600

    @classmethod
    def from_env(cls):
        local = dotenv_values(".env")
        provider = dotenv_values(os.environ["FOCUSFLOW_AI_CONFIG"]) if os.getenv("FOCUSFLOW_AI_CONFIG") else {}
        def value(key, default=""):
            provider_value = None
            if key.startswith(("LLM_", "EMBEDDING_")):
                provider_value = provider.get("AI_" + key) or provider.get(key)
            return os.getenv(key) or local.get(key) or provider_value or default

        return cls(
            data_dir=Path(value("FOCUSFLOW_DATA_DIR", "./data")),
            session_hours=int(value("FOCUSFLOW_SESSION_HOURS", "168")),
            daily_questions=int(value("FOCUSFLOW_DAILY_QUESTIONS", "5")),
            monthly_user_questions=int(value("FOCUSFLOW_MONTHLY_USER_QUESTIONS", "150")),
            monthly_total_questions=int(value("FOCUSFLOW_MONTHLY_TOTAL_QUESTIONS", "3000")),
            llm_url=value("LLM_BASE_URL"),
            llm_model=value("LLM_MODEL"),
            llm_key=value("LLM_API_KEY"),
            embedding_url=value("EMBEDDING_BASE_URL"),
            embedding_model=value("EMBEDDING_MODEL"),
            embedding_key=value("EMBEDDING_API_KEY"),
            lab_daily_generations=int(value("FOCUSFLOW_LAB_DAILY_GENERATIONS", "30")),
            lab_total_generations=int(value("FOCUSFLOW_LAB_TOTAL_GENERATIONS", "600")),
        )
