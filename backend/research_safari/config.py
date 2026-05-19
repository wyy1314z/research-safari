from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROMPTS_DIR = PROJECT_ROOT / "prompts"
DATA_DIR = PROJECT_ROOT / "data"


def _load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


@dataclass
class Settings:
    app_name: str
    env: str
    log_level: str
    database_path: Path
    upload_dir: Path
    max_pdf_upload_mb: int
    openai_api_key: str | None
    openai_base_url: str
    model: str | None
    small_model: str | None
    embedding_model: str | None
    llm_provider: str
    llm_fallback_to_mock: bool
    default_username: str
    default_password: str
    literature_search_provider: str
    openalex_api_key: str | None
    openalex_email: str | None

    @property
    def has_openai_credentials(self) -> bool:
        return bool(self.openai_api_key and self.model)


def get_settings() -> Settings:
    _load_env_file(PROJECT_ROOT / "config" / ".env")
    _load_env_file(PROJECT_ROOT / ".env")

    db_default = DATA_DIR / "research_safari.sqlite3"
    db_path = Path(os.getenv("RESEARCH_SAFARI_SQLITE_PATH", str(db_default))).expanduser()
    if not db_path.is_absolute():
        db_path = PROJECT_ROOT / db_path
    upload_dir = Path(os.getenv("RESEARCH_SAFARI_UPLOAD_DIR", str(DATA_DIR / "uploads"))).expanduser()
    if not upload_dir.is_absolute():
        upload_dir = PROJECT_ROOT / upload_dir

    return Settings(
        app_name="Research Safari",
        env=os.getenv("RESEARCH_SAFARI_ENV", "local"),
        log_level=os.getenv("RESEARCH_SAFARI_LOG_LEVEL", "info"),
        database_path=db_path,
        upload_dir=upload_dir,
        max_pdf_upload_mb=int(os.getenv("RESEARCH_SAFARI_MAX_PDF_UPLOAD_MB", "50")),
        openai_api_key=os.getenv("OPENAI_API_KEY") or None,
        openai_base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        model=os.getenv("RESEARCH_SAFARI_MODEL") or None,
        small_model=os.getenv("RESEARCH_SAFARI_SMALL_MODEL") or None,
        embedding_model=os.getenv("RESEARCH_SAFARI_EMBEDDING_MODEL") or None,
        llm_provider=os.getenv("RESEARCH_SAFARI_LLM_PROVIDER", "auto"),
        llm_fallback_to_mock=_env_bool("RESEARCH_SAFARI_LLM_FALLBACK_TO_MOCK", default=True),
        default_username=os.getenv("RESEARCH_SAFARI_DEFAULT_USERNAME", "admin"),
        default_password=os.getenv("RESEARCH_SAFARI_DEFAULT_PASSWORD", "research-safari"),
        literature_search_provider=os.getenv("RESEARCH_SAFARI_LITERATURE_SEARCH_PROVIDER", "openalex"),
        openalex_api_key=os.getenv("RESEARCH_SAFARI_OPENALEX_API_KEY") or os.getenv("OPENALEX_API_KEY") or None,
        openalex_email=os.getenv("RESEARCH_SAFARI_OPENALEX_EMAIL") or None,
    )


def _env_bool(name: str, *, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


settings = get_settings()


def update_openai_runtime_config(*, api_key: str, base_url: str, model: str) -> None:
    settings.openai_api_key = api_key.strip()
    settings.openai_base_url = base_url.strip()
    settings.model = model.strip()
    os.environ["OPENAI_API_KEY"] = settings.openai_api_key
    os.environ["OPENAI_BASE_URL"] = settings.openai_base_url
    os.environ["RESEARCH_SAFARI_MODEL"] = settings.model or ""


def save_openai_config_to_env(*, api_key: str, base_url: str, model: str) -> Path:
    config_dir = PROJECT_ROOT / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    env_path = config_dir / ".env"
    values = _read_env_pairs(env_path)
    values["OPENAI_API_KEY"] = api_key.strip()
    values["OPENAI_BASE_URL"] = base_url.strip()
    values["RESEARCH_SAFARI_MODEL"] = model.strip()
    _write_env_pairs(env_path, values)
    update_openai_runtime_config(api_key=api_key, base_url=base_url, model=model)
    return env_path


def _read_env_pairs(path: Path) -> dict[str, str]:
    pairs: dict[str, str] = {}
    if not path.exists():
        return pairs
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        pairs[key.strip()] = value.strip().strip('"').strip("'")
    return pairs


def _write_env_pairs(path: Path, values: dict[str, str]) -> None:
    lines = [
        "# Research Safari local configuration",
        "# Generated/updated by the web setup panel.",
    ]
    for key in sorted(values):
        value = values[key].replace("\\", "\\\\").replace('"', '\\"')
        lines.append(f'{key}="{value}"')
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
