#!/usr/bin/env python3
"""Test export functionality with actual transcriptions."""

import sys
from pathlib import Path
import tempfile

# Add the project root to Python path
sys.path.insert(0, str(Path(__file__).parent))

from pod2pub.models.database import db_manager, Episode as DBEpisode, Transcription
from pod2pub.utils.logger import get_logger

logger = get_logger(__name__)

def test_export_functionality():
    """Test export functionality with actual transcriptions."""
    
    try:
        print("Testing export functionality...")
        
        # Check for episodes with transcriptions
        print("\n1. Checking for episodes with transcriptions...")
        with db_manager.get_session() as session:
            episodes_with_transcriptions = session.query(DBEpisode).filter(
                DBEpisode.transcribed == True
            ).all()
            
            print(f"   - Found {len(episodes_with_transcriptions)} transcribed episodes")
            
            if not episodes_with_transcriptions:
                print("   ✗ No transcribed episodes found")
                return False
            
            # Get transcriptions for these episodes
            transcriptions = session.query(Transcription).filter(
                Transcription.episode_id.in_([ep.id for ep in episodes_with_transcriptions])
            ).all()
            
            print(f"   - Found {len(transcriptions)} transcriptions in database")
            
            if not transcriptions:
                print("   ✗ No transcriptions found in database")
                return False
            
            # Test the export logic (similar to _export_transcriptions method)
            print("\n2. Testing export logic...")
            
            # Create a temporary file for export
            with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as temp_file:
                export_path = temp_file.name
                
                print(f"   - Exporting to: {export_path}")
                
                # Simulate the export process
                episode_ids = [ep.id for ep in episodes_with_transcriptions[:3]]  # Test with first 3
                print(f"   - Exporting {len(episode_ids)} episodes")
                
                for i, episode_id in enumerate(episode_ids):
                    episode = session.query(DBEpisode).filter_by(id=episode_id).first()
                    transcription_data = db_manager.get_transcriptions(episode_id)
                    
                    if transcription_data:
                        print(f"   - Episode {i+1}: {episode.title[:50]}...")
                        print(f"     Transcription found: {len(transcription_data[0].full_text)} characters")
                        
                        # Write to file
                        temp_file.write(f"Episode: {episode.title}\n")
                        temp_file.write(f"Published: {episode.published_date}\n")
                        temp_file.write(f"Transcription:\n{transcription_data[0].full_text}\n")
                        temp_file.write("\n" + "="*80 + "\n\n")
                    else:
                        print(f"   - Episode {i+1}: No transcription data found")
                        return False
            
            # Verify the exported file
            print("\n3. Verifying exported file...")
            export_file = Path(export_path)
            
            if export_file.exists():
                content = export_file.read_text()
                print(f"   ✓ Export file created successfully")
                print(f"   - File size: {len(content)} characters")
                print(f"   - Content preview: {content[:200]}...")
                
                # Check if content contains actual transcription text (not dummy)
                if "Hey, it's Seth" in content or "akimbo" in content:
                    print("   ✓ Export contains actual transcription content")
                    
                    # Clean up
                    export_file.unlink()
                    return True
                else:
                    print("   ✗ Export appears to contain dummy or incorrect content")
                    print(f"   - Content sample: {content[:500]}")
                    export_file.unlink()
                    return False
            else:
                print("   ✗ Export file was not created")
                return False
        
    except Exception as e:
        print(f"\nExport test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_get_transcriptions_method():
    """Test the get_transcriptions method directly."""
    
    try:
        print("\n4. Testing get_transcriptions method directly...")
        
        with db_manager.get_session() as session:
            # Get an episode with transcription
            episode = session.query(DBEpisode).filter(
                DBEpisode.transcribed == True
            ).first()
            
            if episode:
                print(f"   - Testing with episode: {episode.title[:50]}...")
                
                # Test get_transcriptions method
                transcriptions = db_manager.get_transcriptions(episode.id)
                
                if transcriptions:
                    print(f"   ✓ get_transcriptions returned {len(transcriptions)} results")
                    
                    transcription = transcriptions[0]
                    print(f"   - Full text length: {len(transcription.full_text)} characters")
                    print(f"   - Word count: {transcription.word_count or 'N/A'}")
                    print(f"   - Model used: {transcription.model_used or 'N/A'}")
                    print(f"   - Text preview: {transcription.full_text[:100]}...")
                    
                    return True
                else:
                    print("   ✗ get_transcriptions returned no results")
                    return False
            else:
                print("   ✗ No transcribed episodes found")
                return False
                
    except Exception as e:
        print(f"\nget_transcriptions test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    export_success = test_export_functionality()
    method_success = test_get_transcriptions_method()
    
    if export_success and method_success:
        print("\n🎉 Export functionality test PASSED!")
    else:
        print("\n❌ Export functionality test FAILED!")
        if not export_success:
            print("   - Export logic failed")
        if not method_success:
            print("   - get_transcriptions method failed")