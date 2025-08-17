"""Audio download service for podcast episodes."""

import os
import requests
from pathlib import Path
from typing import Optional, Dict, Any, Callable
from urllib.parse import urlparse
import hashlib

from pod2pub.config.settings import settings
from pod2pub.utils.logger import get_logger

logger = get_logger(__name__)


class DownloadProgress:
    """Represents download progress information."""
    
    def __init__(self, total_size: int = 0):
        self.total_size = total_size
        self.downloaded_size = 0
        self.percentage = 0.0
        self.speed = 0.0  # bytes per second
    
    def update(self, downloaded: int, speed: float = 0.0):
        """Update progress information."""
        self.downloaded_size = downloaded
        self.speed = speed
        if self.total_size > 0:
            self.percentage = (downloaded / self.total_size) * 100
    
    def __str__(self) -> str:
        if self.total_size > 0:
            return f"{self.percentage:.1f}% ({self._format_size(self.downloaded_size)}/{self._format_size(self.total_size)})"
        else:
            return f"{self._format_size(self.downloaded_size)} downloaded"
    
    def _format_size(self, size: int) -> str:
        """Format file size in human readable format."""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"


class AudioDownloader:
    """Downloads audio files from podcast episodes."""
    
    def __init__(self, download_dir: Optional[Path] = None):
        self.download_dir = download_dir or Path(settings.data_dir) / "downloads"
        self.download_dir.mkdir(parents=True, exist_ok=True)
        
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Pod2Pub/0.1.0 (Podcast Transcription App)'
        })
    
    def download_episode(self, 
                        audio_url: str, 
                        episode_title: str,
                        progress_callback: Optional[Callable[[DownloadProgress], None]] = None) -> Path:
        """Download an episode audio file.
        
        Args:
            audio_url: URL of the audio file
            episode_title: Title of the episode (used for filename)
            progress_callback: Optional callback for progress updates
            
        Returns:
            Path to the downloaded file
            
        Raises:
            Exception: If download fails
        """
        try:
            # Generate safe filename
            filename = self._generate_filename(audio_url, episode_title)
            file_path = self.download_dir / filename
            
            # Check if file already exists
            if file_path.exists():
                logger.info(f"File already exists: {file_path}")
                return file_path
            
            logger.info(f"Downloading audio: {audio_url}")
            logger.info(f"Saving to: {file_path}")
            
            # Start download with streaming
            response = self.session.get(audio_url, stream=True, timeout=30)
            response.raise_for_status()
            
            # Get file size if available
            total_size = int(response.headers.get('content-length', 0))
            progress = DownloadProgress(total_size)
            
            # Download with progress tracking
            downloaded_size = 0
            chunk_size = 8192  # 8KB chunks
            
            with open(file_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=chunk_size):
                    if chunk:
                        f.write(chunk)
                        downloaded_size += len(chunk)
                        
                        # Update progress
                        progress.update(downloaded_size)
                        
                        # Call progress callback if provided
                        if progress_callback:
                            progress_callback(progress)
            
            logger.info(f"Download completed: {file_path} ({progress})")
            return file_path
            
        except requests.RequestException as e:
            error_msg = f"Failed to download audio: {e}"
            logger.error(error_msg)
            raise Exception(error_msg)
        except Exception as e:
            error_msg = f"Download error: {e}"
            logger.error(error_msg)
            # Clean up partial file
            if 'file_path' in locals() and file_path.exists():
                file_path.unlink()
            raise Exception(error_msg)
    
    def _generate_filename(self, audio_url: str, episode_title: str) -> str:
        """Generate a safe filename for the episode."""
        # Clean episode title for filename
        safe_title = self._sanitize_filename(episode_title)
        
        # Get file extension from URL
        parsed_url = urlparse(audio_url)
        path = parsed_url.path
        extension = Path(path).suffix
        
        # Default to .mp3 if no extension found
        if not extension:
            extension = '.mp3'
        
        # Limit filename length
        max_length = 100
        if len(safe_title) > max_length:
            safe_title = safe_title[:max_length]
        
        # Add URL hash to avoid conflicts
        url_hash = hashlib.md5(audio_url.encode()).hexdigest()[:8]
        
        return f"{safe_title}_{url_hash}{extension}"
    
    def _sanitize_filename(self, filename: str) -> str:
        """Sanitize filename by removing invalid characters."""
        # Replace invalid characters
        invalid_chars = '<>:"/\\|?*'
        for char in invalid_chars:
            filename = filename.replace(char, '_')
        
        # Remove multiple underscores and trim
        filename = '_'.join(filter(None, filename.split('_')))
        
        # Remove leading/trailing dots and spaces
        filename = filename.strip('. ')
        
        return filename or 'episode'
    
    def get_download_info(self, audio_url: str) -> Dict[str, Any]:
        """Get information about a downloadable audio file.
        
        Args:
            audio_url: URL of the audio file
            
        Returns:
            Dictionary with file information
        """
        try:
            # Send HEAD request to get file info
            response = self.session.head(audio_url, timeout=10)
            response.raise_for_status()
            
            headers = response.headers
            
            return {
                'url': audio_url,
                'content_type': headers.get('content-type', 'unknown'),
                'content_length': int(headers.get('content-length', 0)),
                'file_size': self._format_size(int(headers.get('content-length', 0))),
                'accepts_ranges': headers.get('accept-ranges') == 'bytes',
                'last_modified': headers.get('last-modified'),
                'server': headers.get('server')
            }
            
        except Exception as e:
            logger.error(f"Failed to get download info: {e}")
            return {
                'url': audio_url,
                'error': str(e)
            }
    
    def _format_size(self, size: int) -> str:
        """Format file size in human readable format."""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"
    
    def cleanup_downloads(self, keep_recent: int = 10) -> None:
        """Clean up old downloaded files.
        
        Args:
            keep_recent: Number of recent files to keep
        """
        try:
            # Get all audio files sorted by modification time
            audio_files = []
            for ext in ['.mp3', '.wav', '.m4a', '.aac', '.ogg']:
                audio_files.extend(self.download_dir.glob(f'*{ext}'))
            
            # Sort by modification time (newest first)
            audio_files.sort(key=lambda x: x.stat().st_mtime, reverse=True)
            
            # Remove old files
            files_to_remove = audio_files[keep_recent:]
            for file_path in files_to_remove:
                try:
                    file_path.unlink()
                    logger.info(f"Removed old download: {file_path.name}")
                except Exception as e:
                    logger.error(f"Failed to remove {file_path}: {e}")
            
            if files_to_remove:
                logger.info(f"Cleaned up {len(files_to_remove)} old downloads")
            
        except Exception as e:
            logger.error(f"Cleanup failed: {e}")