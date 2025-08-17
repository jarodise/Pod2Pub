"""Application configuration settings."""

import os
from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Application settings with environment variable support."""
    
    # Application settings
    app_name: str = "Pod2Pub"
    app_version: str = "0.1.0"
    debug: bool = False
    
    # Data directory
    data_dir: Path = Field(default_factory=lambda: Path.home() / ".pod2pub" / "data")
    
    # Database settings
    database_url: str = Field(default="sqlite:///pod2pub.db")
    
    # Audio settings
    max_audio_duration: int = 7200  # 2 hours in seconds
    audio_format: str = "mp3"
    
    # Transcription settings
    parakeet_model: str = "mlx-community/parakeet-tdt-0.6b-v2"
    batch_size: int = 16
    
    # Export settings
    export_formats: list[str] = ["markdown", "pdf", "epub"]
    
    class Config:
        env_prefix = "POD2PUB_"
        env_file = ".env"
        case_sensitive = False

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Ensure data directory exists
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
        # Update database URL to use data directory if using SQLite
        if self.database_url.startswith("sqlite://"):
            db_path = self.data_dir / "pod2pub.db"
            self.database_url = f"sqlite:///{db_path}"


# Global settings instance
settings = Settings()