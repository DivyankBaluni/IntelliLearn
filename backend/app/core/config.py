"""Application configuration and startup validation."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_ENV_FILE = _REPO_ROOT / ".env"

_JWT_PLACEHOLDER = "CHANGE_ME_ONLY_WHEN_AUTH_MODE_IS_JWT"  # noqa: S105
_LLM_PLACEHOLDER = "CHANGE_ME"
_LLM_ENC_PLACEHOLDER = "CHANGE_ME_GENERATE_FERNET_KEY"  # noqa: S105


class ConfigurationError(ValueError):
    """Raised when runtime configuration violates safety invariants."""


class Settings(BaseSettings):
    """Typed application settings loaded from `.env` and process environment."""

    model_config = SettingsConfigDict(
        env_file=str(_DEFAULT_ENV_FILE) if _DEFAULT_ENV_FILE.exists() else None,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Runtime
    environment: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)

    # Auth
    auth_mode: Literal["single_user", "jwt"] = "jwt"
    single_user_email: str = "student@intellilearn.local"
    single_user_name: str = "Student"
    allow_registration: bool = True
    email_verification_required: bool = True
    email_verification_ttl_hours: int = Field(default=24, ge=1, le=168)
    password_reset_ttl_minutes: int = Field(default=30, ge=5, le=1440)
    jwt_secret_key: SecretStr = SecretStr(_JWT_PLACEHOLDER)
    jwt_access_ttl_minutes: int = Field(default=15, ge=1, le=1440)
    jwt_refresh_ttl_days: int = Field(default=7, ge=1, le=90)
    cookie_secure: bool = False

    # Email delivery (optional SMTP; dev/test uses safe local outbox)
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_user: str | None = None
    smtp_password: SecretStr = SecretStr("")
    smtp_from_email: str = "noreply@intellilearn.local"
    frontend_base_url: str = "http://127.0.0.1:8000"

    # Database
    database_url: str = "postgresql+psycopg://intellilearn:CHANGE_ME@localhost:5432/intellilearn"
    test_database_url: str = (
        "postgresql+psycopg://intellilearn:CHANGE_ME@localhost:5432/intellilearn_test"
    )

    # File and index storage
    data_dir: Path = Path("./data")
    max_upload_mb: int = Field(default=25, ge=1, le=500)
    max_pdf_pages: int = Field(default=500, ge=1, le=5000)
    pdf_extraction_timeout_seconds: int = Field(default=120, ge=5, le=600)

    # HTTP / CORS
    cors_origins: str = "http://localhost:5500,http://127.0.0.1:5500"
    allowed_hosts: str = ""
    serve_frontend: bool = True
    rate_limit_llm_per_minute: int = Field(default=20, ge=1, le=1000)

    # LLM provider
    llm_provider: Literal["fake", "groq", "gemini", "openai", "anthropic"] = "fake"
    llm_model: str = _LLM_PLACEHOLDER
    llm_api_key: SecretStr = SecretStr(_LLM_PLACEHOLDER)
    llm_key_encryption_secret: SecretStr = SecretStr(_LLM_ENC_PLACEHOLDER)
    llm_timeout_seconds: int = Field(default=60, ge=1, le=300)
    llm_max_retries: int = Field(default=2, ge=0, le=10)
    llm_max_output_tokens: int = Field(default=1500, ge=64, le=16000)
    llm_temperature_qa: float = Field(default=0.2, ge=0.0, le=2.0)
    llm_temperature_quiz: float = Field(default=0.4, ge=0.0, le=2.0)

    # Embeddings / RAG
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dim: int = Field(default=384, ge=1)
    embedding_device: Literal["cpu", "cuda"] = "cpu"
    embedding_batch_size: int = Field(default=32, ge=1, le=512)
    chunk_target_words: int = Field(default=180, ge=20, le=1000)
    chunk_max_words: int = Field(default=220, ge=20, le=1500)
    chunk_overlap_words: int = Field(default=30, ge=0, le=500)
    retrieval_candidates: int = Field(default=24, ge=1, le=200)
    retrieval_top_k: int = Field(default=6, ge=1, le=50)
    retrieval_min_score: float = Field(default=0.30, ge=0.0, le=1.0)
    rag_context_max_words: int = Field(default=1800, ge=100, le=20000)
    chat_history_turns: int = Field(default=4, ge=0, le=50)
    rag_condense_query: bool = False

    # Learning analytics / ML
    mastery_weak_threshold: float = Field(default=0.60, ge=0.0, le=1.0)
    mastery_strong_threshold: float = Field(default=0.80, ge=0.0, le=1.0)
    mastery_half_life_days: float = Field(default=14.0, gt=0.0)
    mastery_prior_alpha: float = Field(default=1.0, gt=0.0)
    mastery_prior_beta: float = Field(default=1.0, gt=0.0)
    mastery_min_attempts_confident: int = Field(default=5, ge=1)
    ml_min_train_rows: int = Field(default=300, ge=10)
    ml_random_seed: int = 42
    ml_promotion_min_logloss_gain: float = Field(default=0.01, ge=0.0)

    @property
    def cors_origins_list(self) -> list[str]:
        """Return parsed, non-empty CORS origin strings."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def allowed_hosts_list(self) -> list[str]:
        """Return parsed, non-empty additional trusted Host header values."""
        return [host.strip() for host in self.allowed_hosts.split(",") if host.strip()]

    @property
    def llm_configured(self) -> bool:
        """Return True only when a real provider has non-placeholder key and model set."""
        if self.llm_provider == "fake":
            return False
        key = self.llm_api_key.get_secret_value().strip()
        model = self.llm_model.strip()
        return bool(key and key != _LLM_PLACEHOLDER and model and model != _LLM_PLACEHOLDER)

    @property
    def resolved_data_dir(self) -> Path:
        """Return an absolute Path for DATA_DIR (relative paths anchored at repo root)."""
        if self.data_dir.is_absolute():
            return self.data_dir
        return (_REPO_ROOT / self.data_dir).resolve()

    def ensure_data_dirs(self) -> None:
        """Create required runtime subdirectories under DATA_DIR."""
        base = self.resolved_data_dir
        for sub in ("uploads", "indexes", "models", "reports", "eval", "tmp"):
            (base / sub).mkdir(parents=True, exist_ok=True)

    def validate_runtime(self) -> None:
        """Fail closed on unsafe configuration combinations."""
        if self.mastery_weak_threshold >= self.mastery_strong_threshold:
            raise ConfigurationError(
                "MASTERY_WEAK_THRESHOLD must be strictly less than MASTERY_STRONG_THRESHOLD."
            )
        if self.chunk_overlap_words >= self.chunk_max_words:
            raise ConfigurationError("CHUNK_OVERLAP_WORDS must be less than CHUNK_MAX_WORDS.")

        if self.environment != "production":
            return

        if self.auth_mode == "single_user":
            raise ConfigurationError("Refusing to start: AUTH_MODE=single_user in production.")
        if self.llm_provider == "fake":
            raise ConfigurationError("Refusing to start: LLM_PROVIDER=fake in production.")
        jwt_val = self.jwt_secret_key.get_secret_value()
        if len(jwt_val) < 32 or jwt_val == _JWT_PLACEHOLDER:
            raise ConfigurationError(
                "Refusing to start: JWT_SECRET_KEY must be >= 32 chars and non-placeholder."
            )
        if any(origin == "*" for origin in self.cors_origins_list):
            raise ConfigurationError("Refusing to start: wildcard '*' in CORS_ORIGINS.")
        if any(host == "*" for host in self.allowed_hosts_list):
            raise ConfigurationError("Refusing to start: wildcard '*' in ALLOWED_HOSTS.")
        if not self.cookie_secure:
            raise ConfigurationError("Refusing to start: COOKIE_SECURE=false in production.")
        if self.api_host not in {"127.0.0.1", "localhost", "::1"}:
            raise ConfigurationError(
                "Refusing to start: non-loopback API_HOST in production without TLS proxy."
            )
        enc_val = self.llm_key_encryption_secret.get_secret_value().strip()
        if not enc_val or enc_val == _LLM_ENC_PLACEHOLDER:
            raise ConfigurationError(
                "Refusing to start: LLM_KEY_ENCRYPTION_SECRET must be a valid Fernet key "
                "in production."
            )
        if enc_val == jwt_val:
            raise ConfigurationError(
                "Refusing to start: LLM_KEY_ENCRYPTION_SECRET must not reuse JWT_SECRET_KEY."
            )
        from cryptography.fernet import Fernet

        try:
            Fernet(enc_val.encode("utf-8"))
        except (ValueError, TypeError) as exc:
            raise ConfigurationError(
                "Refusing to start: LLM_KEY_ENCRYPTION_SECRET is not a valid Fernet key."
            ) from exc


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
