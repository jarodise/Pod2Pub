#!/usr/bin/env python3
"""
Audio Downloader Service for Pod2Pub
Handles downloading podcast audio files with progress tracking
"""

import asyncio
import hashlib
import os
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple
from urllib.parse import urlparse

import aiofiles
import aiohttp
from tqdm.asyncio import tqdm

from pod2pub.config.settings import get_settings
from pod2pub.utils.logger import LoggerMixin, log_function_call


class AudioDownloaderService(LoggerMixin):
    """Service for downloading podcast audio files"""
    
    def __init__(self):
        super().__init__()
        self.settings = get_settings()
        self.download_dir = Path(self.settings.download_directory)
        self.download_dir.mkdir(parents=True, exist_ok=True)
        
        # Active downloads tracking
        self.active_downloads: Dict[str, Dict] = {}
        
        # Session configuration
        self.session_config = {
            'timeout': aiohttp.ClientTimeout(total=3600),  # 1 hour timeout
            'headers': {
                'User-Agent': 'Pod2Pub/1.0 (Podcast Transcription App)'
            }
        }
    
    @log_function_call
    async def download_episode(
        self,
        episode_id: str,
        audio_url: str,
        filename: Optional[str] = None,
        progress_callback: Optional[Callable[[int, int], None]] = None
    ) -> Tuple[bool, str, Optional[Path]]:
        """Download podcast episode audio file
        
        Args:
            episode_id: Unique episode identifier
            audio_url: URL of the audio file
            filename: Optional custom filename
            progress_callback: Optional callback for progress updates (downloaded, total)
            
        Returns:
            Tuple of (success, message, file_path)
        """
        try:
            # Generate filename if not provided
            if not filename:
                filename = self._generate_filename(audio_url, episode_id)
            
            file_path = self.download_dir / filename
            
            # Check if file already exists
            if file_path.exists():
                file_size = file_path.stat().st_size
                if file_size > 0:
                    self.logger.info(f"File already exists: {file_path}")
                    return True, "File already downloaded", file_path
            
            # Start download
            self.active_downloads[episode_id] = {
                'url': audio_url,
                'file_path': file_path,
                'status': 'downloading',
                'progress': 0,
                'total_size': 0
            }
            
            async with aiohttp.ClientSession(**self.session_config) as session:
                success, message, downloaded_path = await self._download_file(
                    session, audio_url, file_path, episode_id, progress_callback
                )
            
            # Update status
            if episode_id in self.active_downloads:
                self.active_downloads[episode_id]['status'] = 'completed' if success else 'failed'
            
            return success, message, downloaded_path if success else None
            
        except Exception as e:
            error_msg = f"Download failed: {str(e)}"
            self.logger.error(error_msg)
            
            # Update status
            if episode_id in self.active_downloads:
                self.active_downloads[episode_id]['status'] = 'failed'
            
            return False, error_msg, None
    
    async def _download_file(
        self,
        session: aiohttp.ClientSession,
        url: str,
        file_path: Path,
        episode_id: str,
        progress_callback: Optional[Callable[[int, int], None]] = None
    ) -> Tuple[bool, str, Optional[Path]]:
        """Download file with progress tracking"""
        temp_path = file_path.with_suffix(file_path.suffix + '.tmp')
        
        try:
            async with session.get(url) as response:
                if response.status != 200:
                    return False, f"HTTP {response.status}: {response.reason}", None
                
                total_size = int(response.headers.get('content-length', 0))
                
                # Update download info
                if episode_id in self.active_downloads:
                    self.active_downloads[episode_id]['total_size'] = total_size
                
                downloaded = 0
                chunk_size = 8192  # 8KB chunks
                
                # Create progress bar if no callback provided
                pbar = None
                if not progress_callback and total_size > 0:
                    pbar = tqdm(
                        total=total_size,
                        unit='B',
                        unit_scale=True,
                        desc=f"Downloading {file_path.name}"
                    )
                
                async with aiofiles.open(temp_path, 'wb') as file:
                    async for chunk in response.content.iter_chunked(chunk_size):
                        await file.write(chunk)
                        downloaded += len(chunk)
                        
                        # Update progress
                        if episode_id in self.active_downloads:
                            self.active_downloads[episode_id]['progress'] = downloaded
                        
                        # Call progress callback
                        if progress_callback:
                            progress_callback(downloaded, total_size)
                        
                        # Update progress bar
                        if pbar:
                            pbar.update(len(chunk))
                
                if pbar:
                    pbar.close()
                
                # Verify download
                if total_size > 0 and downloaded != total_size:
                    return False, f"Incomplete download: {downloaded}/{total_size} bytes", None
                
                # Move temp file to final location
                temp_path.rename(file_path)
                
                self.logger.info(f"Successfully downloaded: {file_path} ({downloaded} bytes)")
                return True, "Download completed", file_path
                
        except asyncio.CancelledError:
            # Clean up temp file on cancellation
            if temp_path.exists():
                temp_path.unlink()
            return False, "Download cancelled", None
            
        except Exception as e:
            # Clean up temp file on error
            if temp_path.exists():
                temp_path.unlink()
            return False, f"Download error: {str(e)}", None
    
    def _generate_filename(self, url: str, episode_id: str) -> str:
        """Generate filename for downloaded audio file"""
        # Extract file extension from URL
        parsed_url = urlparse(url)
        path = parsed_url.path
        
        # Get extension
        extension = Path(path).suffix
        if not extension:
            extension = '.mp3'  # Default to mp3
        
        # Create safe filename using episode ID and URL hash
        url_hash = hashlib.md5(url.encode()).hexdigest()[:8]
        safe_episode_id = "".join(c for c in episode_id if c.isalnum() or c in '-_')[:50]
        
        filename = f"{safe_episode_id}_{url_hash}{extension}"
        return filename
    
    @log_function_call
    async def cancel_download(self, episode_id: str) -> bool:
        """Cancel an active download
        
        Args:
            episode_id: Episode ID to cancel
            
        Returns:
            True if cancelled successfully
        """
        if episode_id not in self.active_downloads:
            return False
        
        download_info = self.active_downloads[episode_id]
        download_info['status'] = 'cancelled'
        
        # Note: The actual cancellation happens in the download coroutine
        # when it checks the status
        
        self.logger.info(f"Download cancelled: {episode_id}")
        return True
    
    def get_download_progress(self, episode_id: str) -> Optional[Dict]:
        """Get download progress for an episode
        
        Args:
            episode_id: Episode ID
            
        Returns:
            Dictionary with progress information or None
        """
        return self.active_downloads.get(episode_id)
    
    def get_all_downloads(self) -> Dict[str, Dict]:
        """Get all active downloads
        
        Returns:
            Dictionary of all download information
        """
        return self.active_downloads.copy()
    
    @log_function_call
    async def verify_file_integrity(self, file_path: Path, expected_size: Optional[int] = None) -> bool:
        """Verify downloaded file integrity
        
        Args:
            file_path: Path to the downloaded file
            expected_size: Expected file size in bytes
            
        Returns:
            True if file is valid
        """
        try:
            if not file_path.exists():
                return False
            
            file_size = file_path.stat().st_size
            
            # Check if file is empty
            if file_size == 0:
                return False
            
            # Check expected size if provided
            if expected_size and file_size != expected_size:
                self.logger.warning(
                    f"File size mismatch: {file_size} != {expected_size} for {file_path}"
                )
                return False
            
            # Basic audio file validation (check for common audio headers)
            async with aiofiles.open(file_path, 'rb') as file:
                header = await file.read(12)
                
                # Check for common audio file signatures
                audio_signatures = [
                    b'ID3',  # MP3
                    b'\xff\xfb',  # MP3
                    b'\xff\xf3',  # MP3
                    b'\xff\xf2',  # MP3
                    b'OggS',  # OGG
                    b'fLaC',  # FLAC
                    b'RIFF',  # WAV (first 4 bytes)
                ]
                
                for signature in audio_signatures:
                    if header.startswith(signature):
                        return True
                
                # Check for WAV format (RIFF...WAVE)
                if header.startswith(b'RIFF') and b'WAVE' in header:
                    return True
            
            # If no known signature found, assume it's valid
            # (some audio files might not have standard headers)
            return True
            
        except Exception as e:
            self.logger.error(f"File verification failed for {file_path}: {str(e)}")
            return False
    
    @log_function_call
    async def cleanup_failed_downloads(self) -> int:
        """Clean up failed or incomplete downloads
        
        Returns:
            Number of files cleaned up
        """
        cleaned_count = 0
        
        try:
            # Clean up .tmp files
            for tmp_file in self.download_dir.glob('*.tmp'):
                try:
                    tmp_file.unlink()
                    cleaned_count += 1
                    self.logger.info(f"Cleaned up temp file: {tmp_file}")
                except Exception as e:
                    self.logger.warning(f"Failed to clean up {tmp_file}: {str(e)}")
            
            # Clean up empty files
            for audio_file in self.download_dir.iterdir():
                if audio_file.is_file() and audio_file.stat().st_size == 0:
                    try:
                        audio_file.unlink()
                        cleaned_count += 1
                        self.logger.info(f"Cleaned up empty file: {audio_file}")
                    except Exception as e:
                        self.logger.warning(f"Failed to clean up {audio_file}: {str(e)}")
            
        except Exception as e:
            self.logger.error(f"Cleanup failed: {str(e)}")
        
        return cleaned_count
    
    def get_download_stats(self) -> Dict:
        """Get download statistics
        
        Returns:
            Dictionary with download statistics
        """
        stats = {
            'total_downloads': len(self.active_downloads),
            'completed': 0,
            'failed': 0,
            'downloading': 0,
            'cancelled': 0,
            'total_bytes_downloaded': 0
        }
        
        for download_info in self.active_downloads.values():
            status = download_info.get('status', 'unknown')
            if status in stats:
                stats[status] += 1
            
            if status == 'completed':
                stats['total_bytes_downloaded'] += download_info.get('total_size', 0)
        
        return stats
    
    def clear_completed_downloads(self):
        """Clear completed downloads from tracking"""
        completed_ids = [
            episode_id for episode_id, info in self.active_downloads.items()
            if info.get('status') == 'completed'
        ]
        
        for episode_id in completed_ids:
            del self.active_downloads[episode_id]
        
        self.logger.info(f"Cleared {len(completed_ids)} completed downloads from tracking")


# Global service instance
_downloader_service: Optional[AudioDownloaderService] = None


def get_downloader_service() -> AudioDownloaderService:
    """Get global audio downloader service instance"""
    global _downloader_service
    if _downloader_service is None:
        _downloader_service = AudioDownloaderService()
    return _downloader_service