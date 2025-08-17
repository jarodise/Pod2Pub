#!/usr/bin/env python3
"""
Transcription Engine Service for Pod2Pub
Integrates with Parakeet MLX for audio transcription
"""

import asyncio
import json
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Callable, Tuple
from datetime import datetime, timedelta

import librosa
import soundfile as sf
import numpy as np

from pod2pub.config.settings import get_settings
from pod2pub.utils.logger import LoggerMixin, log_function_call


class TranscriptionSegment:
    """Represents a transcription segment with timing information"""
    
    def __init__(self, start: float, end: float, text: str, confidence: float = 1.0):
        self.start = start
        self.end = end
        self.text = text.strip()
        self.confidence = confidence
    
    @property
    def duration(self) -> float:
        return self.end - self.start
    
    def to_dict(self) -> Dict:
        return {
            'start': self.start,
            'end': self.end,
            'text': self.text,
            'confidence': self.confidence,
            'duration': self.duration
        }
    
    def __str__(self) -> str:
        return f"[{self.start:.2f}-{self.end:.2f}] {self.text}"


class TranscriptionResult:
    """Complete transcription result with metadata"""
    
    def __init__(self, segments: List[TranscriptionSegment], language: str = 'en'):
        self.segments = segments
        self.language = language
        self.created_at = datetime.now()
    
    @property
    def full_text(self) -> str:
        """Get complete transcription text"""
        return ' '.join(segment.text for segment in self.segments)
    
    @property
    def duration(self) -> float:
        """Get total duration of transcription"""
        if not self.segments:
            return 0.0
        return max(segment.end for segment in self.segments)
    
    @property
    def word_count(self) -> int:
        """Get total word count"""
        return len(self.full_text.split())
    
    @property
    def average_confidence(self) -> float:
        """Get average confidence score"""
        if not self.segments:
            return 0.0
        return sum(segment.confidence for segment in self.segments) / len(self.segments)
    
    def to_dict(self) -> Dict:
        return {
            'segments': [segment.to_dict() for segment in self.segments],
            'full_text': self.full_text,
            'language': self.language,
            'duration': self.duration,
            'word_count': self.word_count,
            'average_confidence': self.average_confidence,
            'created_at': self.created_at.isoformat()
        }
    
    def to_srt(self) -> str:
        """Export transcription as SRT subtitle format"""
        srt_content = []
        
        for i, segment in enumerate(self.segments, 1):
            start_time = self._seconds_to_srt_time(segment.start)
            end_time = self._seconds_to_srt_time(segment.end)
            
            srt_content.append(f"{i}")
            srt_content.append(f"{start_time} --> {end_time}")
            srt_content.append(segment.text)
            srt_content.append("")  # Empty line
        
        return "\n".join(srt_content)
    
    def to_vtt(self) -> str:
        """Export transcription as WebVTT format"""
        vtt_content = ["WEBVTT", ""]
        
        for segment in self.segments:
            start_time = self._seconds_to_vtt_time(segment.start)
            end_time = self._seconds_to_vtt_time(segment.end)
            
            vtt_content.append(f"{start_time} --> {end_time}")
            vtt_content.append(segment.text)
            vtt_content.append("")  # Empty line
        
        return "\n".join(vtt_content)
    
    def _seconds_to_srt_time(self, seconds: float) -> str:
        """Convert seconds to SRT time format (HH:MM:SS,mmm)"""
        td = timedelta(seconds=seconds)
        hours, remainder = divmod(td.total_seconds(), 3600)
        minutes, seconds = divmod(remainder, 60)
        milliseconds = int((seconds % 1) * 1000)
        
        return f"{int(hours):02d}:{int(minutes):02d}:{int(seconds):02d},{milliseconds:03d}"
    
    def _seconds_to_vtt_time(self, seconds: float) -> str:
        """Convert seconds to WebVTT time format (HH:MM:SS.mmm)"""
        td = timedelta(seconds=seconds)
        hours, remainder = divmod(td.total_seconds(), 3600)
        minutes, seconds = divmod(remainder, 60)
        milliseconds = int((seconds % 1) * 1000)
        
        return f"{int(hours):02d}:{int(minutes):02d}:{int(seconds):02d}.{milliseconds:03d}"


class TranscriptionEngine(LoggerMixin):
    """Transcription engine using Parakeet MLX"""
    
    def __init__(self):
        super().__init__()
        self.settings = get_settings()
        self.model = None
        self.model_loaded = False
        
        # Transcription settings
        self.chunk_length = self.settings.transcription_chunk_length
        self.overlap_length = self.settings.transcription_overlap_length
        self.target_sample_rate = 16000  # Standard for speech recognition
        
        # Active transcriptions
        self.active_transcriptions: Dict[str, Dict] = {}
    
    @log_function_call
    async def initialize_model(self) -> bool:
        """Initialize the Parakeet MLX model
        
        Returns:
            True if model loaded successfully
        """
        if self.model_loaded:
            return True
        
        try:
            # Import Parakeet MLX (lazy import to avoid startup issues)
            try:
                import parakeet_mlx
                self.logger.info("Parakeet MLX imported successfully")
            except ImportError as e:
                self.logger.error(f"Failed to import Parakeet MLX: {e}")
                return False
            
            # Load the model
            model_name = self.settings.transcription_model
            self.logger.info(f"Loading transcription model: {model_name}")
            
            # Note: This is a placeholder for actual Parakeet MLX model loading
            # The exact API may vary based on the actual implementation
            self.model = await asyncio.to_thread(
                self._load_parakeet_model, model_name
            )
            
            self.model_loaded = True
            self.logger.info("Transcription model loaded successfully")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to initialize transcription model: {e}")
            return False
    
    def _load_parakeet_model(self, model_name: str):
        """Load Parakeet MLX model (placeholder implementation)"""
        # This is a placeholder implementation
        # The actual implementation would depend on the Parakeet MLX API
        
        # For now, we'll simulate a model loading
        self.logger.info(f"Loading model: {model_name}")
        
        # In a real implementation, this would be something like:
        # from parakeet_mlx import load_model
        # return load_model(model_name)
        
        # Placeholder model object
        class MockModel:
            def transcribe(self, audio_data, **kwargs):
                # Mock transcription - in reality this would call Parakeet MLX
                return {
                    'text': 'This is a mock transcription result.',
                    'segments': [
                        {
                            'start': 0.0,
                            'end': 5.0,
                            'text': 'This is a mock transcription result.',
                            'confidence': 0.95
                        }
                    ]
                }
        
        return MockModel()
    
    @log_function_call
    async def transcribe_audio(
        self,
        audio_path: Path,
        job_id: str,
        progress_callback: Optional[Callable[[int, int], None]] = None
    ) -> Optional[TranscriptionResult]:
        """Transcribe audio file
        
        Args:
            audio_path: Path to audio file
            job_id: Unique job identifier
            progress_callback: Optional progress callback (current, total)
            
        Returns:
            TranscriptionResult or None if failed
        """
        try:
            # Initialize model if not loaded
            if not await self.initialize_model():
                return None
            
            # Track transcription job
            self.active_transcriptions[job_id] = {
                'status': 'processing',
                'progress': 0,
                'total_chunks': 0,
                'current_chunk': 0
            }
            
            # Load and preprocess audio
            self.logger.info(f"Loading audio file: {audio_path}")
            audio_data, sample_rate = await asyncio.to_thread(
                self._load_audio, audio_path
            )
            
            if audio_data is None:
                return None
            
            # Split audio into chunks for processing
            chunks = self._split_audio_into_chunks(audio_data, sample_rate)
            total_chunks = len(chunks)
            
            self.active_transcriptions[job_id]['total_chunks'] = total_chunks
            
            self.logger.info(f"Processing {total_chunks} audio chunks")
            
            # Transcribe each chunk
            all_segments = []
            
            for i, (chunk_audio, chunk_start_time) in enumerate(chunks):
                if job_id in self.active_transcriptions:
                    self.active_transcriptions[job_id]['current_chunk'] = i + 1
                    self.active_transcriptions[job_id]['progress'] = int((i / total_chunks) * 100)
                
                # Call progress callback
                if progress_callback:
                    progress_callback(i + 1, total_chunks)
                
                # Transcribe chunk
                chunk_result = await asyncio.to_thread(
                    self._transcribe_chunk, chunk_audio, chunk_start_time
                )
                
                if chunk_result:
                    all_segments.extend(chunk_result)
                
                self.logger.debug(f"Processed chunk {i + 1}/{total_chunks}")
            
            # Create final result
            result = TranscriptionResult(all_segments, language='en')
            
            # Update job status
            if job_id in self.active_transcriptions:
                self.active_transcriptions[job_id]['status'] = 'completed'
                self.active_transcriptions[job_id]['progress'] = 100
            
            self.logger.info(
                f"Transcription completed: {result.word_count} words, "
                f"{result.duration:.2f}s duration"
            )
            
            return result
            
        except Exception as e:
            self.logger.error(f"Transcription failed for {audio_path}: {e}")
            
            # Update job status
            if job_id in self.active_transcriptions:
                self.active_transcriptions[job_id]['status'] = 'failed'
            
            return None
    
    def _load_audio(self, audio_path: Path) -> Tuple[Optional[np.ndarray], int]:
        """Load and preprocess audio file"""
        try:
            # Load audio with librosa
            audio_data, sample_rate = librosa.load(
                str(audio_path),
                sr=self.target_sample_rate,
                mono=True
            )
            
            self.logger.info(
                f"Loaded audio: {len(audio_data)/sample_rate:.2f}s at {sample_rate}Hz"
            )
            
            return audio_data, sample_rate
            
        except Exception as e:
            self.logger.error(f"Failed to load audio {audio_path}: {e}")
            return None, 0
    
    def _split_audio_into_chunks(
        self, audio_data: np.ndarray, sample_rate: int
    ) -> List[Tuple[np.ndarray, float]]:
        """Split audio into overlapping chunks for processing"""
        chunks = []
        
        chunk_samples = int(self.chunk_length * sample_rate)
        overlap_samples = int(self.overlap_length * sample_rate)
        step_samples = chunk_samples - overlap_samples
        
        for start_sample in range(0, len(audio_data), step_samples):
            end_sample = min(start_sample + chunk_samples, len(audio_data))
            
            chunk_audio = audio_data[start_sample:end_sample]
            chunk_start_time = start_sample / sample_rate
            
            chunks.append((chunk_audio, chunk_start_time))
            
            # Break if we've reached the end
            if end_sample >= len(audio_data):
                break
        
        return chunks
    
    def _transcribe_chunk(
        self, chunk_audio: np.ndarray, start_time: float
    ) -> List[TranscriptionSegment]:
        """Transcribe a single audio chunk"""
        try:
            # Save chunk to temporary file for processing
            with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as temp_file:
                sf.write(temp_file.name, chunk_audio, self.target_sample_rate)
                temp_path = Path(temp_file.name)
            
            try:
                # Call Parakeet MLX transcription
                result = self.model.transcribe(
                    str(temp_path),
                    language='en',
                    task='transcribe'
                )
                
                # Parse result into segments
                segments = []
                
                if 'segments' in result:
                    for seg in result['segments']:
                        segment = TranscriptionSegment(
                            start=start_time + seg.get('start', 0.0),
                            end=start_time + seg.get('end', 0.0),
                            text=seg.get('text', ''),
                            confidence=seg.get('confidence', 1.0)
                        )
                        segments.append(segment)
                else:
                    # Fallback: create single segment for entire chunk
                    segment = TranscriptionSegment(
                        start=start_time,
                        end=start_time + len(chunk_audio) / self.target_sample_rate,
                        text=result.get('text', ''),
                        confidence=1.0
                    )
                    segments.append(segment)
                
                return segments
                
            finally:
                # Clean up temporary file
                temp_path.unlink(missing_ok=True)
                
        except Exception as e:
            self.logger.error(f"Failed to transcribe chunk: {e}")
            return []
    
    def get_transcription_progress(self, job_id: str) -> Optional[Dict]:
        """Get transcription progress for a job
        
        Args:
            job_id: Job identifier
            
        Returns:
            Progress information or None
        """
        return self.active_transcriptions.get(job_id)
    
    def get_all_transcriptions(self) -> Dict[str, Dict]:
        """Get all active transcriptions
        
        Returns:
            Dictionary of all transcription jobs
        """
        return self.active_transcriptions.copy()
    
    @log_function_call
    async def cancel_transcription(self, job_id: str) -> bool:
        """Cancel an active transcription
        
        Args:
            job_id: Job identifier
            
        Returns:
            True if cancelled successfully
        """
        if job_id not in self.active_transcriptions:
            return False
        
        self.active_transcriptions[job_id]['status'] = 'cancelled'
        self.logger.info(f"Transcription cancelled: {job_id}")
        return True
    
    def clear_completed_transcriptions(self):
        """Clear completed transcriptions from tracking"""
        completed_ids = [
            job_id for job_id, info in self.active_transcriptions.items()
            if info.get('status') in ['completed', 'failed', 'cancelled']
        ]
        
        for job_id in completed_ids:
            del self.active_transcriptions[job_id]
        
        self.logger.info(f"Cleared {len(completed_ids)} completed transcriptions")
    
    def get_transcription_stats(self) -> Dict:
        """Get transcription statistics
        
        Returns:
            Dictionary with transcription statistics
        """
        stats = {
            'total_jobs': len(self.active_transcriptions),
            'processing': 0,
            'completed': 0,
            'failed': 0,
            'cancelled': 0
        }
        
        for job_info in self.active_transcriptions.values():
            status = job_info.get('status', 'unknown')
            if status in stats:
                stats[status] += 1
        
        return stats


# Global service instance
_transcription_engine: Optional[TranscriptionEngine] = None


def get_transcription_engine() -> TranscriptionEngine:
    """Get global transcription engine instance"""
    global _transcription_engine
    if _transcription_engine is None:
        _transcription_engine = TranscriptionEngine()
    return _transcription_engine