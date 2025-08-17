#!/usr/bin/env python3
"""Test complete transcription pipeline including database storage."""

import sys
from pathlib import Path

# Add the project root to Python path
sys.path.insert(0, str(Path(__file__).parent))

from pod2pub.services.transcription_engine import TranscriptionEngine
from pod2pub.models.database import db_manager, Episode as DBEpisode, Transcription
from pod2pub.utils.logger import get_logger

logger = get_logger(__name__)

def test_complete_pipeline():
    """Test complete transcription pipeline with database storage."""
    
    # Find an existing audio file
    audio_dir = Path.home() / ".pod2pub" / "data" / "downloads"
    audio_files = list(audio_dir.glob("*.mp3"))
    
    if not audio_files:
        print("No audio files found to test with")
        return
    
    audio_file = audio_files[0]  # Use the first one
    print(f"Testing complete pipeline with: {audio_file.name}")
    print(f"File size: {audio_file.stat().st_size / 1024 / 1024:.2f} MB")
    
    try:
        # Initialize transcription engine
        print("\n1. Initializing transcription engine...")
        engine = TranscriptionEngine()
        print("   ✓ Engine initialized successfully")
        
        # Transcribe the audio
        print(f"\n2. Transcribing {audio_file.name}...")
        result = engine.transcribe_file(audio_file)
        print(f"   ✓ Transcription successful!")
        print(f"   - Word count: {result.word_count}")
        print(f"   - Text preview: {result.text[:100]}...")
        print(f"   - Number of sentences: {len(result.sentences)}")
        
        # Check if we have any episodes in database
        print("\n3. Checking database for episodes...")
        with db_manager.get_session() as session:
            episodes = session.query(DBEpisode).all()
            print(f"   - Found {len(episodes)} episodes in database")
            
            if episodes:
                # Use the first episode for testing
                test_episode = episodes[0]
                print(f"   - Using episode: {test_episode.title[:50]}...")
                
                # Store transcription in database
                print("\n4. Storing transcription in database...")
                transcription_data = result.to_dict()
                transcription_data['model_used'] = 'parakeet-mlx'
                
                transcription = db_manager.create_transcription(
                    test_episode.id, 
                    transcription_data
                )
                print(f"   ✓ Transcription stored with ID: {transcription.id}")
                
                # Verify storage
                print("\n5. Verifying transcription storage...")
                stored_transcription = session.query(Transcription).filter_by(
                    id=transcription.id
                ).first()
                
                if stored_transcription:
                    print(f"   ✓ Transcription verified in database")
                    print(f"   - Stored word count: {stored_transcription.word_count}")
                    print(f"   - Model used: {stored_transcription.model_used}")
                    print(f"   - Text preview: {stored_transcription.full_text[:100]}...")
                    
                    # Check episode status
                    updated_episode = session.query(DBEpisode).filter_by(
                        id=test_episode.id
                    ).first()
                    print(f"   - Episode transcribed status: {updated_episode.transcribed}")
                    
                    return True
                else:
                    print("   ✗ Transcription not found in database")
                    return False
            else:
                print("   - No episodes found in database to test with")
                print("   - Creating a test episode...")
                
                # Create a test podcast and episode
                podcast = db_manager.create_podcast({
                    'title': 'Test Podcast',
                    'description': 'Test podcast for transcription',
                    'rss_url': 'https://example.com/test.rss',
                    'author': 'Test Author'
                })
                
                episode = db_manager.create_episode(podcast.id, {
                    'title': f'Test Episode - {audio_file.stem}',
                    'description': 'Test episode for transcription',
                    'audio_url': f'file://{audio_file}',
                    'published_date': '2024-01-01'
                })
                
                print(f"   ✓ Created test episode with ID: {episode.id}")
                
                # Store transcription
                print("\n4. Storing transcription in database...")
                transcription_data = result.to_dict()
                transcription_data['model_used'] = 'parakeet-mlx'
                
                transcription = db_manager.create_transcription(
                    episode.id, 
                    transcription_data
                )
                print(f"   ✓ Transcription stored with ID: {transcription.id}")
                return True
        
    except Exception as e:
        print(f"\nPipeline test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_complete_pipeline()
    if success:
        print("\n🎉 Complete pipeline test PASSED!")
    else:
        print("\n❌ Complete pipeline test FAILED!")