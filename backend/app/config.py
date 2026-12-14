import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # the backend/ directory


@dataclass
class Settings:
    database_url: str = os.getenv("DATABASE_URL", f"sqlite:///{ROOT.parent / 'data' / 'smartdoc.db'}")
    upload_dir: Path = Path(os.getenv("UPLOAD_DIR", str(ROOT.parent / "data" / "uploads")))
    static_dir: Path = Path(os.getenv("STATIC_DIR", str(ROOT.parent / "frontend" / "dist")))
    max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "25"))
    ocr_min_chars: int = int(os.getenv("OCR_MIN_CHARS", "40"))
    max_ocr_pages: int = int(os.getenv("MAX_OCR_PAGES", "15"))
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    anthropic_model: str = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    llm_provider: str = os.getenv("LLM_PROVIDER", "")  # anthropic | openai | heuristic | "" (auto)

    def provider(self) -> str:
        if self.llm_provider:
            return self.llm_provider
        if self.anthropic_api_key:
            return "anthropic"
        if self.openai_api_key:
            return "openai"
        return "heuristic"


settings = Settings()
settings.upload_dir.mkdir(parents=True, exist_ok=True)
