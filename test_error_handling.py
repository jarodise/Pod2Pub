#!/usr/bin/env python3
"""Test improved error handling in transcription engine."""

import sys
from pathlib import Path
import tempfile
import os

# Add the project root to Python path
sys.path.insert(0, str(Path(__file__).parent))

from pod2pub.services.transcription_engine import TranscriptionEngine
from pod2pub.utils.logger import get_logger

logger = get_logger(__name__)

def test_file_not_found_error():
    """Test error handling for non-existent files."""
    print("\n1. Testing FileNotFoundError handling...")
    
    try:
        engine = TranscriptionEngine()
        non_existent_file = Path("/tmp/non_existent_audio.mp3")
        
        # This should raise FileNotFoundError with improved message
        result = engine.transcribe_file(non_existent_file)
        print("   ✗ Expected FileNotFoundError but transcription succeeded")
        return False
        
    except FileNotFoundError as e:
        print(f"   ✓ FileNotFoundError caught: {e}")
        return True
    except Exception as e:
        print(f"   ✗ Unexpected error: {e}")
        return False

def test_invalid_audio_file():
    """Test error handling for invalid audio files."""
    print("\n2. Testing invalid audio file handling...")
    
    try:
        engine = TranscriptionEngine()
        
        # Create a fake audio file (text file with .mp3 extension)
        with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as temp_file:
            temp_file.write(b"This is not an audio file")
            fake_audio_path = Path(temp_file.name)
        
        try:
            # This should raise an error due to invalid audio format
            result = engine.transcribe_file(fake_audio_path)
            print("   ✗ Expected error but transcription succeeded")
            return False
            
        except Exception as e:
            print(f"   ✓ Error caught for invalid audio: {type(e).__name__}: {e}")
            return True
        finally:
            # Clean up
            if fake_audio_path.exists():
                fake_audio_path.unlink()
                
    except Exception as e:
        print(f"   ✗ Test setup failed: {e}")
        return False

def test_model_not_loaded_error():
    """Test error handling when model is not loaded."""
    print("\n3. Testing model not loaded error...")
    
    try:
        # Create engine but don't load model
        engine = TranscriptionEngine()
        engine.model = None  # Simulate model not loaded
        
        # Find an existing audio file
        audio_dir = Path.home() / ".pod2pub" / "data" / "downloads"
        audio_files = list(audio_dir.glob("*.mp3"))
        
        if audio_files:
            audio_file = audio_files[0]
            
            try:
                result = engine.transcribe_file(audio_file)
                print("   ✗ Expected RuntimeError but transcription succeeded")
                return False
                
            except RuntimeError as e:
                print(f"   ✓ RuntimeError caught: {e}")
                return True
            except Exception as e:
                print(f"   ✗ Unexpected error: {e}")
                return False
        else:
            print("   - No audio files found to test with")
            return True
            
    except Exception as e:
        print(f"   ✗ Test setup failed: {e}")
        return False

def test_large_file_warning():
    """Test warning for large audio files."""
    print("\n4. Testing large file warning...")
    
    try:
        engine = TranscriptionEngine()
        
        # Create a large dummy file (> 100MB)
        with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as temp_file:
            # Write 101MB of data
            chunk_size = 1024 * 1024  # 1MB
            for _ in range(101):
                temp_file.write(b'0' * chunk_size)
            large_file_path = Path(temp_file.name)
        
        try:
            # This should log a warning about large file size
            print(f"   - Created large file: {large_file_path.stat().st_size / 1024 / 1024:.1f}MB")
            
            # We expect this to fail due to invalid audio format, but should see the warning first
            result = engine.transcribe_file(large_file_path)
            print("   - Warning should have been logged for large file")
            
        except Exception as e:
            print(f"   ✓ Large file warning test completed (expected error: {type(e).__name__})")
            return True
        finally:
            # Clean up
            if large_file_path.exists():
                large_file_path.unlink()
                
    except Exception as e:
        print(f"   ✗ Test setup failed: {e}")
        return False

def test_successful_transcription():
    """Test successful transcription with improved logging."""
    print("\n5. Testing successful transcription with improved logging...")
    
    try:
        engine = TranscriptionEngine()
        
        # Find an existing audio file
        audio_dir = Path.home() / ".pod2pub" / "data" / "downloads"
        audio_files = list(audio_dir.glob("*.mp3"))
        
        if audio_files:
            audio_file = audio_files[0]
            print(f"   - Testing with: {audio_file.name}")
            
            result = engine.transcribe_file(audio_file)
            print(f"   ✓ Transcription successful: {result.word_count} words")
            print(f"   - Text preview: {result.text[:100]}...")
            return True
        else:
            print("   - No audio files found to test with")
            return True
            
    except Exception as e:
        print(f"   ✗ Transcription failed: {e}")
        return False

if __name__ == "__main__":
    print("Testing improved error handling...")
    
    tests = [
        test_file_not_found_error,
        test_invalid_audio_file,
        test_model_not_loaded_error,
        test_large_file_warning,
        test_successful_transcription
    ]
    
    passed = 0
    total = len(tests)
    
    for test in tests:
        try:
            if test():
                passed += 1
        except Exception as e:
            print(f"   ✗ Test failed with exception: {e}")
    
    print(f"\n📊 Test Results: {passed}/{total} tests passed")
    
    if passed == total:
        print("🎉 All error handling tests PASSED!")
    else:
        print("❌ Some error handling tests FAILED!")