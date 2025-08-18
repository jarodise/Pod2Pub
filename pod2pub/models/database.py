"""Database models for Pod2Pub application."""

from datetime import datetime
from pathlib import Path
from typing import Optional, List

from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime, Float, Boolean, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship, Session

from pod2pub.config.settings import settings
from pod2pub.utils.logger import get_logger

logger = get_logger(__name__)

Base = declarative_base()


class Podcast(Base):
    """Podcast feed information."""
    __tablename__ = 'podcasts'
    
    id = Column(Integer, primary_key=True)
    title = Column(String(500), nullable=False)
    description = Column(Text)
    rss_url = Column(String(1000), nullable=False, unique=True)
    website_url = Column(String(1000))
    author = Column(String(200))
    language = Column(String(10))
    image_url = Column(String(1000))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    episodes = relationship("Episode", back_populates="podcast", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<Podcast(id={self.id}, title='{self.title}')>"


class Episode(Base):
    """Podcast episode information."""
    __tablename__ = 'episodes'
    
    id = Column(Integer, primary_key=True)
    podcast_id = Column(Integer, ForeignKey('podcasts.id'), nullable=False)
    title = Column(String(500), nullable=False)
    description = Column(Text)
    audio_url = Column(String(1000), nullable=False)
    published_date = Column(String(100))  # Store as string since RSS dates vary
    duration = Column(String(50))  # Store as string (e.g., "1:23:45")
    episode_number = Column(Integer)
    season_number = Column(Integer)
    file_size = Column(Integer)  # Size in bytes
    
    # Download and processing status
    downloaded = Column(Boolean, default=False)
    download_path = Column(String(1000))
    transcribed = Column(Boolean, default=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    downloaded_at = Column(DateTime)
    transcribed_at = Column(DateTime)
    
    # Relationships
    podcast = relationship("Podcast", back_populates="episodes")
    transcriptions = relationship("Transcription", back_populates="episode", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<Episode(id={self.id}, title='{self.title}')>"


class Transcription(Base):
    """Transcription results for episodes."""
    __tablename__ = 'transcriptions'
    
    id = Column(Integer, primary_key=True)
    episode_id = Column(Integer, ForeignKey('episodes.id'), nullable=False)
    
    # Transcription content
    full_text = Column(Text, nullable=False)
    word_count = Column(Integer)
    
    # Processing information
    model_used = Column(String(100))
    processing_time = Column(Float)  # Time in seconds
    
    # Export information
    exported_formats = Column(String(200))  # Comma-separated list of exported formats
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    episode = relationship("Episode", back_populates="transcriptions")
    segments = relationship("TranscriptionSegment", back_populates="transcription", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<Transcription(id={self.id}, episode_id={self.episode_id}, words={self.word_count})>"


class TranscriptionSegment(Base):
    """Individual segments/sentences from transcription with timestamps."""
    __tablename__ = 'transcription_segments'
    
    id = Column(Integer, primary_key=True)
    transcription_id = Column(Integer, ForeignKey('transcriptions.id'), nullable=False)
    
    # Segment content
    text = Column(Text, nullable=False)
    start_time = Column(Float)  # Start time in seconds
    end_time = Column(Float)    # End time in seconds
    duration = Column(Float)    # Duration in seconds
    
    # Segment metadata
    segment_index = Column(Integer)  # Order within transcription
    confidence = Column(Float)       # Confidence score if available
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    transcription = relationship("Transcription", back_populates="segments")
    
    def __repr__(self):
        return f"<TranscriptionSegment(id={self.id}, start={self.start_time}, end={self.end_time})>"


class DatabaseManager:
    """Database connection and session management."""
    
    def __init__(self, database_url: Optional[str] = None):
        self.database_url = database_url or settings.database_url
        self.engine = None
        self.SessionLocal = None
        self._initialize_database()
    
    def _initialize_database(self):
        """Initialize database connection and create tables."""
        try:
            logger.info(f"Initializing database: {self.database_url}")
            
            # Create engine
            self.engine = create_engine(
                self.database_url,
                echo=False,  # Set to True for SQL debugging
                pool_pre_ping=True
            )
            
            # Create session factory
            self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
            
            # Create all tables
            Base.metadata.create_all(bind=self.engine)
            
            logger.info("Database initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize database: {e}")
            raise
    
    def get_session(self) -> Session:
        """Get a new database session."""
        if not self.SessionLocal:
            raise RuntimeError("Database not initialized")
        return self.SessionLocal()
    
    def create_podcast(self, feed_data: dict) -> Podcast:
        """Create a new podcast record."""
        with self.get_session() as session:
            # Check if podcast already exists
            existing = session.query(Podcast).filter_by(rss_url=feed_data['rss_url']).first()
            if existing:
                logger.info(f"Podcast already exists: {existing.title}")
                return existing
            
            podcast = Podcast(
                title=feed_data['title'],
                description=feed_data.get('description', ''),
                rss_url=feed_data['rss_url'],
                website_url=feed_data.get('link', ''),
                author=feed_data.get('author', ''),
                language=feed_data.get('language', 'en'),
                image_url=feed_data.get('image_url')
            )
            
            session.add(podcast)
            session.commit()
            session.refresh(podcast)
            
            logger.info(f"Created podcast: {podcast.title} (ID: {podcast.id})")
            return podcast
    
    def create_episode(self, podcast_id: int, episode_data: dict) -> Episode:
        """Create a new episode record."""
        with self.get_session() as session:
            # Check if episode already exists by audio_url only
            existing = session.query(Episode).filter(
                Episode.podcast_id == podcast_id,
                Episode.audio_url == episode_data['audio_url']
            ).first()
            if existing:
                logger.info(f"Episode already exists: {existing.title}")
                return existing
            
            episode = Episode(
                podcast_id=podcast_id,
                title=episode_data['title'],
                description=episode_data.get('description', ''),
                audio_url=episode_data['audio_url'],
                published_date=episode_data.get('published', ''),
                duration=episode_data.get('duration', ''),
                episode_number=episode_data.get('episode_number'),
                season_number=episode_data.get('season_number'),
                file_size=episode_data.get('file_size')
            )
            
            session.add(episode)
            session.commit()
            session.refresh(episode)
            
            logger.info(f"Created episode: {episode.title} (ID: {episode.id})")
            return episode
    
    def update_episode_download(self, episode_id: int, download_path: str) -> None:
        """Update episode download status."""
        with self.get_session() as session:
            episode = session.query(Episode).filter_by(id=episode_id).first()
            if episode:
                episode.downloaded = True
                episode.download_path = download_path
                episode.downloaded_at = datetime.utcnow()
                session.commit()
                logger.info(f"Updated download status for episode {episode_id}")
    
    def create_transcription(self, episode_id: int, transcription_data: dict) -> Transcription:
        """Create a new transcription record."""
        with self.get_session() as session:
            transcription = Transcription(
                episode_id=episode_id,
                full_text=transcription_data['text'],
                word_count=transcription_data.get('word_count', 0),
                model_used=transcription_data.get('model_used', 'parakeet-mlx'),
                processing_time=transcription_data.get('processing_time', 0.0)
            )
            
            session.add(transcription)
            session.commit()
            session.refresh(transcription)
            
            # Create segments if provided
            if 'sentences' in transcription_data:
                for i, sentence in enumerate(transcription_data['sentences']):
                    segment = TranscriptionSegment(
                        transcription_id=transcription.id,
                        text=sentence.get('text', ''),
                        start_time=sentence.get('start', 0.0),
                        end_time=sentence.get('end', 0.0),
                        duration=sentence.get('duration', 0.0),
                        segment_index=i
                    )
                    session.add(segment)
                
                session.commit()
            
            # Update episode transcription status
            episode = session.query(Episode).filter_by(id=episode_id).first()
            if episode:
                episode.transcribed = True
                episode.transcribed_at = datetime.utcnow()
                session.commit()
            
            logger.info(f"Created transcription for episode {episode_id} (ID: {transcription.id})")
            return transcription
    
    def get_podcasts(self) -> List[Podcast]:
        """Get all podcasts."""
        with self.get_session() as session:
            return session.query(Podcast).all()
    
    def get_episodes(self, podcast_id: Optional[int] = None) -> List[Episode]:
        """Get episodes, optionally filtered by podcast."""
        with self.get_session() as session:
            query = session.query(Episode)
            if podcast_id:
                query = query.filter_by(podcast_id=podcast_id)
            return query.all()
    
    def get_transcriptions(self, episode_id: Optional[int] = None) -> List[Transcription]:
        """Get transcriptions, optionally filtered by episode."""
        with self.get_session() as session:
            query = session.query(Transcription)
            if episode_id:
                query = query.filter_by(episode_id=episode_id)
            return query.all()
    
    def get_recent_podcasts(self, limit: int = 5) -> List[Podcast]:
        """Get the most recently updated podcasts."""
        with self.get_session() as session:
            return session.query(Podcast).order_by(Podcast.updated_at.desc()).limit(limit).all()


# Global database manager instance
db_manager = DatabaseManager()