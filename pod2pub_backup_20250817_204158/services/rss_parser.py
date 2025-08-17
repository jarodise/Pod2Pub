#!/usr/bin/env python3
"""
RSS Parser Service for Pod2Pub
Handles RSS feed parsing, validation, and episode extraction
"""

import asyncio
import re
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

import feedparser
import requests
from bs4 import BeautifulSoup

from pod2pub.config.settings import get_settings
from pod2pub.utils.logger import LoggerMixin, log_function_call


class RSSParserService(LoggerMixin):
    """Service for parsing RSS feeds and extracting podcast information"""
    
    def __init__(self):
        super().__init__()
        self.settings = get_settings()
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Pod2Pub/1.0 (Podcast Transcription App)'
        })
    
    @log_function_call
    async def validate_feed_url(self, url: str) -> Tuple[bool, str]:
        """Validate if URL is a valid RSS feed
        
        Args:
            url: RSS feed URL to validate
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            # Basic URL validation
            parsed = urlparse(url)
            if not parsed.scheme or not parsed.netloc:
                return False, "Invalid URL format"
            
            # Try to fetch and parse the feed
            response = await asyncio.to_thread(
                self.session.get, url, timeout=10
            )
            response.raise_for_status()
            
            # Parse with feedparser
            feed = feedparser.parse(response.content)
            
            if feed.bozo:
                return False, f"Invalid RSS format: {feed.bozo_exception}"
            
            if not feed.entries:
                return False, "No episodes found in feed"
            
            return True, "Valid RSS feed"
            
        except requests.RequestException as e:
            return False, f"Network error: {str(e)}"
        except Exception as e:
            return False, f"Parsing error: {str(e)}"
    
    @log_function_call
    async def parse_feed(self, url: str) -> Optional[Dict]:
        """Parse RSS feed and extract podcast information
        
        Args:
            url: RSS feed URL
            
        Returns:
            Dictionary with podcast information or None if failed
        """
        try:
            response = await asyncio.to_thread(
                self.session.get, url, timeout=15
            )
            response.raise_for_status()
            
            feed = feedparser.parse(response.content)
            
            if feed.bozo:
                self.logger.warning(f"Feed has issues: {feed.bozo_exception}")
            
            # Extract podcast metadata
            podcast_info = {
                'title': self._clean_text(feed.feed.get('title', 'Unknown Podcast')),
                'description': self._clean_text(feed.feed.get('description', '')),
                'author': self._clean_text(feed.feed.get('author', '')),
                'language': feed.feed.get('language', 'en'),
                'image_url': self._extract_image_url(feed.feed),
                'website_url': feed.feed.get('link', ''),
                'categories': self._extract_categories(feed.feed),
                'last_build_date': self._parse_date(feed.feed.get('updated')),
                'feed_url': url,
                'episodes': []
            }
            
            # Extract episodes
            for entry in feed.entries:  # Parse all available episodes
                episode = self._parse_episode(entry)
                if episode:
                    podcast_info['episodes'].append(episode)
            
            self.logger.info(f"Parsed feed: {podcast_info['title']} with {len(podcast_info['episodes'])} episodes")
            return podcast_info
            
        except Exception as e:
            self.logger.error(f"Failed to parse feed {url}: {str(e)}")
            return None
    
    def _parse_episode(self, entry) -> Optional[Dict]:
        """Parse individual episode from feed entry"""
        try:
            # Find audio enclosure
            audio_url = None
            audio_type = None
            audio_length = None
            
            for enclosure in getattr(entry, 'enclosures', []):
                if enclosure.get('type', '').startswith('audio/'):
                    audio_url = enclosure.get('href')
                    audio_type = enclosure.get('type')
                    audio_length = enclosure.get('length')
                    break
            
            if not audio_url:
                # Try to find audio URL in links
                for link in getattr(entry, 'links', []):
                    if link.get('type', '').startswith('audio/'):
                        audio_url = link.get('href')
                        audio_type = link.get('type')
                        break
            
            if not audio_url:
                return None  # Skip episodes without audio
            
            episode = {
                'title': self._clean_text(entry.get('title', 'Untitled Episode')),
                'description': self._clean_text(entry.get('description', '')),
                'summary': self._clean_text(entry.get('summary', '')),
                'published_date': self._parse_date(entry.get('published')),
                'duration': self._parse_duration(entry.get('itunes_duration')),
                'episode_number': self._extract_episode_number(entry),
                'season_number': self._extract_season_number(entry),
                'audio_url': audio_url,
                'audio_type': audio_type,
                'audio_length': self._parse_int(audio_length),
                'guid': entry.get('id', entry.get('guid', '')),
                'link': entry.get('link', '')
            }
            
            return episode
            
        except Exception as e:
            self.logger.warning(f"Failed to parse episode: {str(e)}")
            return None
    
    def _clean_text(self, text: str) -> str:
        """Clean and normalize text content"""
        if not text:
            return ''
        
        # Remove HTML tags
        soup = BeautifulSoup(text, 'html.parser')
        text = soup.get_text()
        
        # Normalize whitespace
        text = re.sub(r'\s+', ' ', text).strip()
        
        return text
    
    def _extract_image_url(self, feed_data) -> str:
        """Extract podcast image URL from feed"""
        # Try different image fields
        image_fields = ['image', 'itunes_image', 'logo']
        
        for field in image_fields:
            if hasattr(feed_data, field):
                image_data = getattr(feed_data, field)
                if isinstance(image_data, dict):
                    return image_data.get('href', '')
                elif isinstance(image_data, str):
                    return image_data
        
        return ''
    
    def _extract_categories(self, feed_data) -> List[str]:
        """Extract categories/tags from feed"""
        categories = []
        
        # iTunes categories
        if hasattr(feed_data, 'itunes_category'):
            categories.extend(feed_data.itunes_category)
        
        # Regular categories
        if hasattr(feed_data, 'tags'):
            categories.extend([tag.term for tag in feed_data.tags])
        
        return list(set(categories))  # Remove duplicates
    
    def _parse_date(self, date_str) -> Optional[datetime]:
        """Parse date string to datetime object"""
        if not date_str:
            return None
        
        try:
            # feedparser usually handles this
            if hasattr(date_str, 'timetuple'):
                return datetime(*date_str.timetuple()[:6])
            return datetime.fromisoformat(str(date_str))
        except:
            return None
    
    def _parse_duration(self, duration_str) -> Optional[int]:
        """Parse duration string to seconds"""
        if not duration_str:
            return None
        
        try:
            # Handle HH:MM:SS format
            if ':' in str(duration_str):
                parts = str(duration_str).split(':')
                if len(parts) == 3:
                    h, m, s = map(int, parts)
                    return h * 3600 + m * 60 + s
                elif len(parts) == 2:
                    m, s = map(int, parts)
                    return m * 60 + s
            
            # Handle seconds as integer
            return int(float(duration_str))
            
        except:
            return None
    
    def _extract_episode_number(self, entry) -> Optional[int]:
        """Extract episode number from entry"""
        # Try iTunes episode field
        if hasattr(entry, 'itunes_episode'):
            return self._parse_int(entry.itunes_episode)
        
        # Try to extract from title
        title = entry.get('title', '')
        match = re.search(r'(?:episode|ep\.?)\s*(\d+)', title, re.IGNORECASE)
        if match:
            return int(match.group(1))
        
        return None
    
    def _extract_season_number(self, entry) -> Optional[int]:
        """Extract season number from entry"""
        # Try iTunes season field
        if hasattr(entry, 'itunes_season'):
            return self._parse_int(entry.itunes_season)
        
        # Try to extract from title
        title = entry.get('title', '')
        match = re.search(r'(?:season|s)\s*(\d+)', title, re.IGNORECASE)
        if match:
            return int(match.group(1))
        
        return None
    
    def _parse_int(self, value) -> Optional[int]:
        """Safely parse integer value"""
        if value is None:
            return None
        try:
            return int(float(str(value)))
        except:
            return None
    
    async def discover_feed_from_url(self, url: str) -> List[str]:
        """Discover RSS feeds from a website URL
        
        Args:
            url: Website URL to search for feeds
            
        Returns:
            List of discovered feed URLs
        """
        feeds = []
        
        try:
            response = await asyncio.to_thread(
                self.session.get, url, timeout=10
            )
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Look for RSS/Atom feed links
            feed_links = soup.find_all('link', {
                'type': ['application/rss+xml', 'application/atom+xml']
            })
            
            for link in feed_links:
                href = link.get('href')
                if href:
                    # Convert relative URLs to absolute
                    feed_url = urljoin(url, href)
                    feeds.append(feed_url)
            
            # Common feed paths to try
            common_paths = ['/rss', '/feed', '/rss.xml', '/feed.xml', '/atom.xml']
            base_url = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
            
            for path in common_paths:
                potential_feed = base_url + path
                if potential_feed not in feeds:
                    # Quick check if it's a valid feed
                    is_valid, _ = await self.validate_feed_url(potential_feed)
                    if is_valid:
                        feeds.append(potential_feed)
            
        except Exception as e:
            self.logger.warning(f"Failed to discover feeds from {url}: {str(e)}")
        
        return feeds
    
    def close(self):
        """Clean up resources"""
        self.session.close()


# Global service instance
_rss_service: Optional[RSSParserService] = None


def get_rss_service() -> RSSParserService:
    """Get global RSS parser service instance"""
    global _rss_service
    if _rss_service is None:
        _rss_service = RSSParserService()
    return _rss_service