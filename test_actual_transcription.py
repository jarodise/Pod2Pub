#!/usr/bin/env python3
"""Test actual transcription with existing audio files."""

import sys
from pathlib import Path

# Add the project root to Python path
sys.path.insert(0, str(Path(__file__).parent))

from pod2pub.services.transcription_engine import TranscriptionEngine
from pod2pub.utils.logger import get_logger

logger = get_logger(__name__)

def test_transcription():
    """Test transcription with existing audio file."""
    
    # Find an existing audio file
    audio_dir = Path.home() / ".pod2pub" / "data" / "downloads"
    audio_files = list(audio_dir.glob("*.mp3"))
    
    if not audio_files:
        print("No audio files found to test with")
        return
    
    audio_file = audio_files[0]  # Use the first one
    print(f"Testing transcription with: {audio_file.name}")
    print(f"File size: {audio_file.stat().st_size / 1024 / 1024:.2f} MB")
    
    try:
        # Initialize transcription engine
        print("\nInitializing transcription engine...")
        engine = TranscriptionEngine()
        print("Engine initialized successfully")
        
        # Try transcription
        print(f"\nTranscribing {audio_file.name}...")
        result = engine.transcribe_file(audio_file)
        
        print(f"\nTranscription successful!")
        print(f"Word count: {result.word_count}")
        print(f"Text preview: {result.text[:200]}...")
        print(f"Number of sentences: {len(result.sentences)}")
        
        return result
        
    except Exception as e:
        print(f"\nTranscription failed: {e}")
        import traceback
        traceback.print_exc()
        return None

if __name__ == "__main__":
    test_transcription()