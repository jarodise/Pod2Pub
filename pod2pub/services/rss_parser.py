"""RSS feed parsing service."""

import feedparser
import requests
from typing import Dict, List, Optional, Any
from urllib.parse import urljoin, urlparse

from pod2pub.utils.logger import get_logger

logger = get_logger(__name__)


class Episode:
    """Represents a podcast episode."""
    
    def __init__(self, data: Dict[str, Any]):
        self.title = data.get('title', 'Unknown Title')
        self.description = data.get('description', '')
        self.audio_url = self._extract_audio_url(data)
        self.published = data.get('published', '')
        self.duration = data.get('duration', '')
        self.episode_number = data.get('episode_number')
        self.season_number = data.get('season_number')
        
    def _extract_audio_url(self, data: Dict[str, Any]) -> Optional[str]:
        """Extract audio URL from episode data."""
        # Check enclosures first
        if 'enclosures' in data and data['enclosures']:
            for enclosure in data['enclosures']:
                if enclosure.get('type', '').startswith('audio/'):
                    return enclosure.get('href')
        
        # Check links
        if 'links' in data:
            for link in data['links']:
                if link.get('type', '').startswith('audio/'):
                    return link.get('href')
        
        # Fallback to first enclosure
        if 'enclosures' in data and data['enclosures']:
            return data['enclosures'][0].get('href')
            
        return None
    
    def __str__(self) -> str:
        return f"Episode: {self.title}"


class RSSParser:
    """RSS feed parser for podcast feeds."""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Pod2Pub/0.1.0 (Podcast Transcription App)'
        })
    
    def parse_feed(self, url: str) -> Dict[str, Any]:
        """Parse RSS feed and return structured data.
        
        Args:
            url: RSS feed URL
            
        Returns:
            Dictionary containing feed metadata and episodes
            
        Raises:
            Exception: If feed parsing fails
        """
        try:
            logger.info(f"Parsing RSS feed: {url}")
            
            # Fetch and parse feed
            response = self.session.get(url, timeout=30)
            response.raise_for_status()
            
            feed = feedparser.parse(response.content)
            
            if feed.bozo and feed.bozo_exception:
                logger.warning(f"Feed parsing warning: {feed.bozo_exception}")
            
            # Extract feed metadata
            feed_info = {
                'title': feed.feed.get('title', 'Unknown Podcast'),
                'description': feed.feed.get('description', ''),
                'link': feed.feed.get('link', ''),
                'language': feed.feed.get('language', 'en'),
                'author': feed.feed.get('author', ''),
                'image_url': self._extract_image_url(feed.feed),
                'total_episodes': len(feed.entries)
            }
            
            # Parse episodes
            episodes = []
            for entry in feed.entries:
                episode_data = {
                    'title': entry.get('title', 'Untitled Episode'),
                    'description': entry.get('summary', ''),
                    'published': entry.get('published', ''),
                    'duration': self._extract_duration(entry),
                    'enclosures': getattr(entry, 'enclosures', []),
                    'links': getattr(entry, 'links', []),
                    'episode_number': self._extract_episode_number(entry),
                    'season_number': self._extract_season_number(entry)
                }
                
                episode = Episode(episode_data)
                if episode.audio_url:  # Only include episodes with audio
                    episodes.append(episode)
                else:
                    logger.warning(f"No audio URL found for episode: {episode.title}")
            
            result = {
                'feed_info': feed_info,
                'episodes': episodes
            }
            
            logger.info(f"Successfully parsed feed: {feed_info['title']} ({len(episodes)} episodes)")
            return result
            
        except requests.RequestException as e:
            error_msg = f"Failed to fetch RSS feed: {e}"
            logger.error(error_msg)
            raise Exception(error_msg)
        except Exception as e:
            error_msg = f"Failed to parse RSS feed: {e}"
            logger.error(error_msg)
            raise Exception(error_msg)
    
    def _extract_image_url(self, feed_data: Dict[str, Any]) -> Optional[str]:
        """Extract podcast image URL from feed data."""
        # Try different image fields
        if 'image' in feed_data:
            if isinstance(feed_data['image'], dict):
                return feed_data['image'].get('href')
            elif isinstance(feed_data['image'], str):
                return feed_data['image']
        
        # Try iTunes image
        if 'itunes_image' in feed_data:
            if isinstance(feed_data['itunes_image'], dict):
                return feed_data['itunes_image'].get('href')
        
        return None
    
    def _extract_duration(self, entry: Dict[str, Any]) -> Optional[str]:
        """Extract episode duration from entry data."""
        # Try iTunes duration first
        if hasattr(entry, 'itunes_duration'):
            return entry.itunes_duration
        
        # Try other duration fields
        for field in ['duration', 'time']:
            if hasattr(entry, field):
                return getattr(entry, field)
        
        return None
    
    def _extract_episode_number(self, entry: Dict[str, Any]) -> Optional[int]:
        """Extract episode number from entry data."""
        if hasattr(entry, 'itunes_episode'):
            try:
                return int(entry.itunes_episode)
            except (ValueError, TypeError):
                pass
        return None
    
    def _extract_season_number(self, entry: Dict[str, Any]) -> Optional[int]:
        """Extract season number from entry data."""
        if hasattr(entry, 'itunes_season'):
            try:
                return int(entry.itunes_season)
            except (ValueError, TypeError):
                pass
        return None