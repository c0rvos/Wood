from pathlib import Path
from typing import Annotated, Self
from uuid import UUID

from pydantic import Field, SecretStr, StringConstraints, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Origin = Annotated[str, StringConstraints(pattern=r"^https?://[a-zA-Z0-9.-]+(:[0-9]+)?$")]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="WOOD_", hide_input_in_errors=True
    )

    api_token: SecretStr = Field(min_length=32)
    public_origin: str | None = Field(default=None,pattern=r"^https://[a-z0-9.-]+(?::\d+)?$")
    groq_api_key: SecretStr | None = None
    groq_model: str | None = None
    gemini_api_key: SecretStr | None = None
    openrouter_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    mistral_api_key: SecretStr | None = None
    huggingface_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    deepseek_api_key: SecretStr | None = None
    xai_api_key: SecretStr | None = None
    cerebras_api_key: SecretStr | None = None
    nvidia_api_key: SecretStr | None = None
    sambanova_api_key: SecretStr | None = None
    together_api_key: SecretStr | None = None
    fireworks_api_key: SecretStr | None = None
    cohere_api_key: SecretStr | None = None
    zai_api_key: SecretStr | None = None
    cloudflare_api_key: SecretStr | None = None
    cloudflare_account_id: str | None = Field(default=None, pattern=r"^[a-fA-F0-9]{32}$")
    custom_api_key: SecretStr | None = None
    custom_base_url: str | None = Field(default=None, pattern=r"^https://[A-Za-z0-9.-]+(?::\d+)?(?:/[\w./-]*)?$")
    free_models: set[str] = Field(default_factory=set)
    manual_billable_models: set[str] = Field(default_factory=set)
    sqlite_path: Path = Path(".wood/wood.sqlite3")
    supabase_url: str | None = Field(default=None, pattern=r"^https://[a-z0-9-]+\.supabase\.co$")
    supabase_publishable_key: SecretStr | None = None
    supabase_owner_id: UUID | None = None
    allowed_origins: list[Origin] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    @model_validator(mode="after")
    def validate_cloud(self) -> Self:
        values = (self.supabase_url, self.supabase_publishable_key, self.supabase_owner_id)
        if any(v is not None for v in values):
            if not all(values) or not self.supabase_publishable_key.get_secret_value().startswith("sb_publishable_"):
                raise ValueError("Set Supabase URL, publishable key and owner UUID together")
        return self
