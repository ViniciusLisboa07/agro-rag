from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

RAIZ = Path(__file__).resolve().parents[2]


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AGRO_", env_file=RAIZ / ".env", extra="ignore")

    banco_url: str = "postgresql://agro:agro@localhost:5433/agro"
    openrouter_chave: SecretStr = SecretStr("")
    modelos: list[str] = [
        "z-ai/glm-5.3:free",
        "google/gemma-4-31b-it:free",
        "nvidia/nemotron-3.5-super-vl:free",
    ]

    @field_validator("modelos")
    @classmethod
    def somente_gratuitos(cls, modelos: list[str]) -> list[str]:
        pagos = [m for m in modelos if not m.endswith(":free")]
        if pagos or not modelos:
            raise ValueError(f"use só modelos com final ':free' (recebido: {pagos})")
        return modelos


config = Config()
