from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="GRANITE_", env_file=BACKEND_ROOT / ".env", extra="ignore"
    )
    database_path: Path = BACKEND_ROOT / "data/granite.sqlite3"
    allowed_origins: list[str] = [
        "http://127.0.0.1:8766", "http://localhost:8766",
        "http://127.0.0.1:5173", "http://localhost:5173",
        "http://127.0.0.1:4173", "http://localhost:4173",
        "http://127.0.0.1:8000", "http://localhost:8000",
    ]
    allowed_hosts: list[str] = [
        "127.0.0.1", "localhost", "testserver", "*.trycloudflare.com",
    ]
    secure_cookies: bool = False

    # Groq configuration (legacy / direct)
    groq_api_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("GROQ_API_KEY", "GRANITE_GROQ_API_KEY"),
    )
    groq_model: str = Field(
        default="",
        validation_alias=AliasChoices("GROQ_MODEL", "GRANITE_GROQ_MODEL"),
    )
    groq_daily_limit: int = Field(
        default=50,
        ge=0,
        le=1000,
        validation_alias=AliasChoices("GROQ_DAILY_LIMIT", "GRANITE_GROQ_DAILY_LIMIT"),
    )

    # OpenRouter Gateway
    openrouter_api_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("OPENROUTER_API_KEY", "GRANITE_OPENROUTER_API_KEY"),
    )
    openrouter_base_url: str = Field(
        default="https://openrouter.ai/api/v1",
        validation_alias=AliasChoices("OPENROUTER_BASE_URL", "GRANITE_OPENROUTER_BASE_URL"),
    )
    openrouter_model: str = Field(
        default="nvidia/nemotron-3-ultra-550b-a55b:free",
        validation_alias=AliasChoices("OPENROUTER_MODEL", "GRANITE_OPENROUTER_MODEL"),
    )
    openrouter_site_url: str = Field(
        default="https://meetops.com",
        validation_alias=AliasChoices("OPENROUTER_SITE_URL", "GRANITE_OPENROUTER_SITE_URL"),
    )
    openrouter_app_name: str = Field(
        default="MeetOp",
        validation_alias=AliasChoices("OPENROUTER_APP_NAME", "GRANITE_OPENROUTER_APP_NAME"),
    )

    # NVIDIA Build Gateway
    nvidia_api_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("NVIDIA_API_KEY", "GRANITE_NVIDIA_API_KEY"),
    )
    nvidia_base_url: str = Field(
        default="https://integrate.api.nvidia.com/v1",
        validation_alias=AliasChoices("NVIDIA_BASE_URL", "GRANITE_NVIDIA_BASE_URL"),
    )
    nvidia_chat_model: str = Field(
        default="nvidia/nemotron-3-super-120b-a12b",
        validation_alias=AliasChoices("NVIDIA_CHAT_MODEL", "GRANITE_NVIDIA_CHAT_MODEL"),
    )
    nvidia_embed_model: str = Field(
        default="nvidia/nemotron-3-embed-1b",
        validation_alias=AliasChoices("NVIDIA_EMBED_MODEL", "GRANITE_NVIDIA_EMBED_MODEL"),
    )
    openrouter_embed_model: str = Field(
        default="nvidia/llama-nemotron-embed-vl-1b-v2:free",
        validation_alias=AliasChoices("OPENROUTER_EMBED_MODEL", "GRANITE_OPENROUTER_EMBED_MODEL"),
    )

    discovery_enabled: bool = True
    discovery_buyer_terms: list[str] = ["importer distributor", "wholesaler fabricator"]
    discovery_excluded_domains: list[str] = [
        "duckduckgo.com", "youtube.com", "facebook.com", "linkedin.com", "instagram.com",
        "pinterest.com", "wikipedia.org", "amazon.com", "alibaba.com", "indiamart.com",
        "tradeindia.com", "justdial.com", "exportersindia.com", "go4worldbusiness.com",
        "yellowpages.com", "indianyellowpages.com", "europages.com", "kompass.com",
    ]
    discovery_max_extract_hits: int = Field(
        default=5,
        validation_alias=AliasChoices("DISCOVERY_MAX_EXTRACT_HITS", "GRANITE_DISCOVERY_MAX_EXTRACT_HITS"),
    )

    session_hours: int = Field(default=8, ge=1, le=24)
    frontend_dist: Path = BACKEND_ROOT.parent / "frontend/dist"

    # SMTP Configuration (Office 365) - Loaded from .env
    smtp_host: str = Field(
        default="smtp.office365.com",
        validation_alias=AliasChoices("SMTP_HOST", "GRANITE_SMTP_HOST"),
    )
    smtp_port: int = Field(
        default=587,
        validation_alias=AliasChoices("SMTP_PORT", "GRANITE_SMTP_PORT"),
    )
    smtp_user: str = Field(
        default="Business@pradpteltd.com",
        validation_alias=AliasChoices("SMTP_USER", "GRANITE_SMTP_USER"),
    )
    smtp_password: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("SMTP_PASSWORD", "GRANITE_SMTP_PASSWORD"),
    )
    smtp_from_email: str = Field(
        default="Business@pradpteltd.com",
        validation_alias=AliasChoices("SMTP_FROM_EMAIL", "GRANITE_SMTP_FROM_EMAIL"),
    )
    smtp_from_name: str = Field(
        default="Prad Pte Ltd",
        validation_alias=AliasChoices("SMTP_FROM_NAME", "GRANITE_SMTP_FROM_NAME"),
    )
    smtp_use_tls: bool = Field(
        default=True,
        validation_alias=AliasChoices("SMTP_USE_TLS", "GRANITE_SMTP_USE_TLS"),
    )

    @property
    def db_path(self) -> Path:
        path = self.database_path
        return path if path.is_absolute() else BACKEND_ROOT / path

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.db_path}"

    @property
    def openrouter_enabled(self) -> bool:
        return bool(self.openrouter_api_key.get_secret_value() and self.openrouter_model)

    @property
    def nvidia_enabled(self) -> bool:
        return bool(self.nvidia_api_key.get_secret_value() and self.nvidia_chat_model)

    @property
    def groq_enabled(self) -> bool:
        return bool(
            (self.groq_api_key.get_secret_value() and self.groq_model)
            or self.openrouter_enabled
            or self.nvidia_enabled
        )

    @property
    def active_model(self) -> str:
        if self.openrouter_enabled:
            return self.openrouter_model
        if self.nvidia_enabled:
            return self.nvidia_chat_model
        if self.groq_api_key.get_secret_value() and self.groq_model:
            return self.groq_model
        return ""

    @property
    def active_llm_provider(self) -> str:
        if self.openrouter_enabled:
            return "openrouter"
        if self.nvidia_enabled:
            return "nvidia"
        if self.groq_api_key.get_secret_value() and self.groq_model:
            return "groq"
        return "none"

    @property
    def active_embedding_model(self) -> str:
        if self.nvidia_enabled:
            return self.nvidia_embed_model
        if self.openrouter_enabled:
            return self.openrouter_embed_model
        return "local-lexical"

    @property
    def active_embedding_provider(self) -> str:
        if self.nvidia_enabled:
            return "nvidia"
        if self.openrouter_enabled:
            return "openrouter"
        return "local"