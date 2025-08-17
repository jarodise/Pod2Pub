"""Transcription service using Parakeet MLX."""

import os
from pathlib import Path
from typing import Optional, Dict, Any, List

from parakeet_mlx import from_pretrained
from huggingface_hub import snapshot_download

from pod2pub.config.settings import settings
from pod2pub.utils.logger import get_logger

logger = get_logger(__name__)


class TranscriptionResult:
    """Represents transcription result with timestamps."""
    
    def __init__(self, text: str, sentences: List[Any] = None):
        self.text = text
        self.sentences = sentences or []
        self.word_count = len(text.split()) if text else 0
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary format."""
        return {
            'text': self.text,
            'word_count': self.word_count,
            'sentences': [
                {
                    'text': sentence.text,
                    'start': sentence.start,
                    'end': sentence.end,
                    'duration': sentence.duration
                }
                for sentence in self.sentences
            ]
        }


class TranscriptionEngine:
    """Parakeet MLX-based transcription engine."""
    
    def __init__(self, model_name: Optional[str] = None):
        self.model_name = model_name or settings.parakeet_model
        self.model = None
        self._load_model()
    
    def _load_model(self) -> None:
        """Load the Parakeet MLX model."""
        try:
            logger.info(f"Loading Parakeet MLX model: {self.model_name}")
            
            # Get the local model path from HuggingFace cache
            model_path = snapshot_download(
                self.model_name, 
                local_files_only=True,
                cache_dir=None  # Use default cache
            )
            
            logger.info(f"Using model path: {model_path}")
            self.model = from_pretrained(model_path)
            logger.info("Model loaded successfully")
        except Exception as e:
            logger.error(f"Failed to load model: {e}")
            # Try to download the model if it's not cached
            try:
                logger.info("Attempting to download model...")
                model_path = snapshot_download(self.model_name)
                self.model = from_pretrained(model_path)
                logger.info("Model downloaded and loaded successfully")
            except Exception as download_error:
                logger.error(f"Failed to download model: {download_error}")
                raise
    
    def transcribe_file(self, audio_path: Path, **kwargs) -> TranscriptionResult:
        """Transcribe an audio file.
        
        Args:
            audio_path: Path to audio file
            **kwargs: Additional transcription options
            
        Returns:
            TranscriptionResult with text and timestamps
            
        Raises:
            RuntimeError: If model is not loaded
            FileNotFoundError: If audio file doesn't exist
            ValueError: If audio file is invalid or corrupted
            MemoryError: If audio file is too large for available memory
            Exception: For other transcription errors
        """
        if not self.model:
            error_msg = "Transcription model not loaded. Please restart the application."
            logger.error(error_msg)
            raise RuntimeError(error_msg)
        
        if not audio_path.exists():
            error_msg = f"Audio file not found: {audio_path}"
            logger.error(error_msg)
            raise FileNotFoundError(error_msg)
        
        # Check file size (warn if > 100MB)
        file_size_mb = audio_path.stat().st_size / (1024 * 1024)
        if file_size_mb > 100:
            logger.warning(f"Large audio file detected: {file_size_mb:.1f}MB. Transcription may take longer.")
        
        try:
            logger.info(f"Transcribing audio file: {audio_path} ({file_size_mb:.1f}MB)")
            
            # Set default transcription options
            transcribe_options = {
                'chunk_duration': kwargs.get('chunk_duration', 120),  # 2 minutes
                'overlap_duration': kwargs.get('overlap_duration', 15),  # 15 seconds
            }
            
            # Perform transcription
            result = self.model.transcribe(str(audio_path), **transcribe_options)
            
            # Validate result
            if not hasattr(result, 'text') or not result.text.strip():
                error_msg = f"Transcription produced empty result for {audio_path.name}"
                logger.error(error_msg)
                raise ValueError(error_msg)
            
            transcription_result = TranscriptionResult(
                text=result.text,
                sentences=result.sentences
            )
            
            logger.info(f"Transcription completed. Word count: {transcription_result.word_count}")
            return transcription_result
            
        except MemoryError as e:
            error_msg = f"Insufficient memory to transcribe {audio_path.name}. Try closing other applications or use a smaller audio file."
            logger.error(error_msg)
            raise MemoryError(error_msg) from e
        except ValueError as e:
            # Re-raise ValueError with original message
            raise
        except Exception as e:
            error_msg = f"Transcription failed for {audio_path.name}: {str(e)}"
            logger.error(error_msg)
            raise Exception(error_msg) from e
    
    def transcribe_with_streaming(self, audio_path: Path, **kwargs) -> TranscriptionResult:
        """Transcribe using streaming mode for better memory efficiency.
        
        Args:
            audio_path: Path to audio file
            **kwargs: Additional streaming options
            
        Returns:
            TranscriptionResult with text and timestamps
        """
        if not self.model:
            raise RuntimeError("Model not loaded")
        
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")
        
        try:
            from parakeet_mlx.audio import load_audio
            
            logger.info(f"Transcribing audio file with streaming: {audio_path}")
            
            # Load audio data
            audio_data = load_audio(str(audio_path), self.model.preprocessor_config.sample_rate)
            
            # Set streaming context
            context_size = kwargs.get('context_size', (256, 256))
            chunk_size = kwargs.get('chunk_size', self.model.preprocessor_config.sample_rate)  # 1 second
            
            # Create streaming context
            with self.model.transcribe_stream(context_size=context_size) as transcriber:
                # Process audio in chunks
                for i in range(0, len(audio_data), chunk_size):
                    chunk = audio_data[i:i+chunk_size]
                    transcriber.add_audio(chunk)
                
                # Get final result
                result = transcriber.result
                
                transcription_result = TranscriptionResult(
                    text=result.text,
                    sentences=getattr(result, 'sentences', [])
                )
                
                logger.info(f"Streaming transcription completed. Word count: {transcription_result.word_count}")
                return transcription_result
                
        except Exception as e:
            logger.error(f"Streaming transcription failed: {e}")
            raise
    
    def get_model_info(self) -> Dict[str, Any]:
        """Get information about the loaded model."""
        if not self.model:
            return {'status': 'not_loaded'}
        
        return {
            'status': 'loaded',
            'model_name': self.model_name,
            'sample_rate': getattr(self.model.preprocessor_config, 'sample_rate', 'unknown')
        }
    
    def set_local_attention(self, context_size: tuple = (256, 256)) -> None:
        """Enable local attention for memory efficiency.
        
        Args:
            context_size: Tuple of (left_context, right_context) frames
        """
        if not self.model:
            raise RuntimeError("Model not loaded")
        
        try:
            self.model.encoder.set_attention_model(
                "rel_pos_local_attn",  # Follows NeMo's naming convention
                context_size,
            )
            logger.info(f"Local attention enabled with context size: {context_size}")
        except Exception as e:
            logger.error(f"Failed to set local attention: {e}")
            raise