#!/usr/bin/env python3
"""
Pod2Pub Configuration Settings
Centralized configuration management for the application
"""

import os
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field


@dataclass
class Settings:
    """Application settings configuration"""
    
    # Application info
    app_name: str = "Pod2Pub"
    app_version: str = "0.1.0"
    
    # Directories
    app_dir: Path = field(default_factory=lambda: Path.home() / ".pod2pub")
    download_dir: Path = field(default_factory=lambda: Path.home() / "Downloads" / "Pod2Pub")
    data_dir: Path = field(default_factory=lambda: Path.home() / ".pod2pub" / "data")
    logs_dir: Path = field(default_factory=lambda: Path.home() / ".pod2pub" / "logs")
    
    # Database
    database_path: Path = field(default_factory=lambda: Path.home() / ".pod2pub" / "data" / "pod2pub.db")
    
    # Download settings
    max_concurrent_downloads: int = 3
    download_timeout: int = 300  # 5 minutes
    retry_attempts: int = 3
    
    # Transcription settings
    transcription_model: str = "parakeet-mlx"
    max_concurrent_transcriptions: int = 1
    chunk_duration: int = 30  # seconds
    
    # Audio processing
    supported_audio_formats: tuple = (".mp3", ".wav", ".m4a", ".ogg", ".flac")
    audio_sample_rate: int = 16000
    
    # Export settings
    export_formats: tuple = ("markdown", "pdf", "epub")
    
    # UI settings
    ui_host: str = "127.0.0.1"
    ui_port: int = 8080
    ui_reload: bool = False
    ui_show_browser: bool = True
    
    # Logging
    log_level: str = "INFO"
    log_format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    max_log_files: int = 5
    max_log_size_mb: int = 10
    
    def __post_init__(self):
        """Initialize settings after creation"""
        # Ensure directories exist
        self.create_directories()
        
        # Load environment overrides
        self.load_environment_overrides()
    
    def create_directories(self):
        """Create necessary directories if they don't exist"""
        directories = [
            self.app_dir,
            self.download_dir,
            self.data_dir,
            self.logs_dir
        ]
        
        for directory in directories:
            directory.mkdir(parents=True, exist_ok=True)
    
    def load_environment_overrides(self):
        """Load settings from environment variables"""
        # Download directory
        if env_download_dir := os.getenv("POD2PUB_DOWNLOAD_DIR"):
            self.download_dir = Path(env_download_dir)
        
        # Database path
        if env_db_path := os.getenv("POD2PUB_DATABASE_PATH"):
            self.database_path = Path(env_db_path)
        
        # Concurrent downloads
        if env_max_downloads := os.getenv("POD2PUB_MAX_DOWNLOADS"):
            try:
                self.max_concurrent_downloads = int(env_max_downloads)
            except ValueError:
                pass
        
        # UI settings
        if env_ui_host := os.getenv("POD2PUB_UI_HOST"):
            self.ui_host = env_ui_host
        
        if env_ui_port := os.getenv("POD2PUB_UI_PORT"):
            try:
                self.ui_port = int(env_ui_port)
            except ValueError:
                pass
        
        # Log level
        if env_log_level := os.getenv("POD2PUB_LOG_LEVEL"):
            self.log_level = env_log_level.upper()
    
    @property
    def database_url(self) -> str:
        """Get SQLite database URL"""
        return f"sqlite:///{self.database_path}"
    
    def get_log_file_path(self, name: str = "pod2pub") -> Path:
        """Get log file path for a specific logger"""
        return self.logs_dir / f"{name}.log"
    
    def get_download_path(self, podcast_name: str) -> Path:
        """Get download path for a specific podcast"""
        # Sanitize podcast name for filesystem
        safe_name = "".join(c for c in podcast_name if c.isalnum() or c in (' ', '-', '_')).rstrip()
        safe_name = safe_name.replace(' ', '_')
        
        podcast_dir = self.download_dir / safe_name
        podcast_dir.mkdir(parents=True, exist_ok=True)
        return podcast_dir
    
    def get_export_path(self, filename: str, format_type: str) -> Path:
        """Get export path for a specific file and format"""
        export_dir = self.download_dir / "exports" / format_type
        export_dir.mkdir(parents=True, exist_ok=True)
        return export_dir / filename
    
    def to_dict(self) -> dict:
        """Convert settings to dictionary"""
        return {
            "app_name": self.app_name,
            "app_version": self.app_version,
            "download_dir": str(self.download_dir),
            "max_concurrent_downloads": self.max_concurrent_downloads,
            "transcription_model": self.transcription_model,
            "ui_host": self.ui_host,
            "ui_port": self.ui_port,
            "log_level": self.log_level
        }
    
    def update_from_dict(self, config_dict: dict):
        """Update settings from dictionary"""
        for key, value in config_dict.items():
            if hasattr(self, key):
                if key.endswith('_dir') or key.endswith('_path'):
                    setattr(self, key, Path(value))
                else:
                    setattr(self, key, value)


# Global settings instance
_settings: Optional[Settings] = None


def get_settings() -> Settings:
    """Get global settings instance"""
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def update_settings(**kwargs) -> Settings:
    """Update global settings"""
    settings = get_settings()
    settings.update_from_dict(kwargs)
    return settings