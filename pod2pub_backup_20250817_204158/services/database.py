#!/usr/bin/env python3
"""
Pod2Pub Database Service
SQLite database management and operations
"""

import sqlite3
import asyncio
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime
from contextlib import asynccontextmanager

from pod2pub.utils.logger import get_logger

logger = get_logger(__name__)


class DatabaseService:
    """SQLite database service for Pod2Pub"""
    
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._connection: Optional[sqlite3.Connection] = None
    
    async def initialize(self):
        """Initialize the database and create tables"""
        try:
            # Create database connection
            self._connection = sqlite3.connect(
                self.db_path,
                check_same_thread=False
            )
            self._connection.row_factory = sqlite3.Row
            
            # Create tables
            await self._create_tables()
            logger.info(f"Database initialized at {self.db_path}")
            
        except Exception as e:
            logger.error(f"Failed to initialize database: {e}")
            raise
    
    async def _create_tables(self):
        """Create database tables"""
        cursor = self._connection.cursor()
        
        # Podcast feeds table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS podcast_feeds (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                url TEXT UNIQUE NOT NULL,
                description TEXT,
                image_url TEXT,
                language TEXT,
                author TEXT,
                category TEXT,
                last_updated TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_active BOOLEAN DEFAULT 1
            )
        """)
        
        # Episodes table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS episodes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                feed_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                audio_url TEXT NOT NULL,
                duration INTEGER,
                file_size INTEGER,
                published_date TIMESTAMP,
                guid TEXT UNIQUE,
                local_audio_path TEXT,
                download_status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (feed_id) REFERENCES podcast_feeds (id) ON DELETE CASCADE
            )
        """)
        
        # Transcription jobs table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS transcription_jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                episode_id INTEGER NOT NULL,
                status TEXT DEFAULT 'pending',
                progress REAL DEFAULT 0.0,
                transcription_text TEXT,
                model_used TEXT,
                processing_time REAL,
                error_message TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                completed_at TIMESTAMP,
                FOREIGN KEY (episode_id) REFERENCES episodes (id) ON DELETE CASCADE
            )
        """)
        
        # Export jobs table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS export_jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                transcription_job_id INTEGER NOT NULL,
                export_format TEXT NOT NULL,
                output_path TEXT,
                status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                completed_at TIMESTAMP,
                FOREIGN KEY (transcription_job_id) REFERENCES transcription_jobs (id) ON DELETE CASCADE
            )
        """)
        
        # Settings table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Create indexes for better performance
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_episodes_feed_id ON episodes(feed_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_episodes_guid ON episodes(guid)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_transcription_jobs_episode_id ON transcription_jobs(episode_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_export_jobs_transcription_id ON export_jobs(transcription_job_id)")
        
        self._connection.commit()
        logger.info("Database tables created successfully")
    
    @asynccontextmanager
    async def get_cursor(self):
        """Get a database cursor with automatic commit/rollback"""
        cursor = self._connection.cursor()
        try:
            yield cursor
            self._connection.commit()
        except Exception as e:
            self._connection.rollback()
            logger.error(f"Database operation failed: {e}")
            raise
        finally:
            cursor.close()
    
    # Podcast feeds operations
    async def add_podcast_feed(self, title: str, url: str, **kwargs) -> int:
        """Add a new podcast feed"""
        async with self.get_cursor() as cursor:
            cursor.execute("""
                INSERT INTO podcast_feeds (title, url, description, image_url, language, author, category)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                title, url,
                kwargs.get('description'),
                kwargs.get('image_url'),
                kwargs.get('language'),
                kwargs.get('author'),
                kwargs.get('category')
            ))
            return cursor.lastrowid
    
    async def get_podcast_feeds(self, active_only: bool = True) -> List[Dict[str, Any]]:
        """Get all podcast feeds"""
        async with self.get_cursor() as cursor:
            query = "SELECT * FROM podcast_feeds"
            if active_only:
                query += " WHERE is_active = 1"
            query += " ORDER BY title"
            
            cursor.execute(query)
            return [dict(row) for row in cursor.fetchall()]
    
    async def update_podcast_feed(self, feed_id: int, **kwargs) -> bool:
        """Update a podcast feed"""
        if not kwargs:
            return False
        
        set_clause = ", ".join([f"{key} = ?" for key in kwargs.keys()])
        values = list(kwargs.values()) + [datetime.now(), feed_id]
        
        async with self.get_cursor() as cursor:
            cursor.execute(f"""
                UPDATE podcast_feeds 
                SET {set_clause}, updated_at = ?
                WHERE id = ?
            """, values)
            return cursor.rowcount > 0
    
    # Episodes operations
    async def add_episode(self, feed_id: int, title: str, audio_url: str, **kwargs) -> int:
        """Add a new episode"""
        async with self.get_cursor() as cursor:
            cursor.execute("""
                INSERT INTO episodes (feed_id, title, description, audio_url, duration, 
                                    file_size, published_date, guid)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                feed_id, title, kwargs.get('description'), audio_url,
                kwargs.get('duration'), kwargs.get('file_size'),
                kwargs.get('published_date'), kwargs.get('guid')
            ))
            return cursor.lastrowid
    
    async def get_episodes(self, feed_id: Optional[int] = None) -> List[Dict[str, Any]]:
        """Get episodes, optionally filtered by feed"""
        async with self.get_cursor() as cursor:
            if feed_id:
                cursor.execute("""
                    SELECT e.*, pf.title as feed_title 
                    FROM episodes e 
                    JOIN podcast_feeds pf ON e.feed_id = pf.id 
                    WHERE e.feed_id = ? 
                    ORDER BY e.published_date DESC
                """, (feed_id,))
            else:
                cursor.execute("""
                    SELECT e.*, pf.title as feed_title 
                    FROM episodes e 
                    JOIN podcast_feeds pf ON e.feed_id = pf.id 
                    ORDER BY e.published_date DESC
                """)
            return [dict(row) for row in cursor.fetchall()]
    
    async def update_episode_download_status(self, episode_id: int, status: str, local_path: Optional[str] = None) -> bool:
        """Update episode download status"""
        async with self.get_cursor() as cursor:
            cursor.execute("""
                UPDATE episodes 
                SET download_status = ?, local_audio_path = ?, updated_at = ?
                WHERE id = ?
            """, (status, local_path, datetime.now(), episode_id))
            return cursor.rowcount > 0
    
    # Transcription jobs operations
    async def create_transcription_job(self, episode_id: int, model_used: str = "parakeet-mlx") -> int:
        """Create a new transcription job"""
        async with self.get_cursor() as cursor:
            cursor.execute("""
                INSERT INTO transcription_jobs (episode_id, model_used)
                VALUES (?, ?)
            """, (episode_id, model_used))
            return cursor.lastrowid
    
    async def update_transcription_job(self, job_id: int, **kwargs) -> bool:
        """Update a transcription job"""
        if not kwargs:
            return False
        
        # Add updated_at timestamp
        kwargs['updated_at'] = datetime.now()
        
        set_clause = ", ".join([f"{key} = ?" for key in kwargs.keys()])
        values = list(kwargs.values()) + [job_id]
        
        async with self.get_cursor() as cursor:
            cursor.execute(f"""
                UPDATE transcription_jobs 
                SET {set_clause}
                WHERE id = ?
            """, values)
            return cursor.rowcount > 0
    
    async def get_transcription_jobs(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get transcription jobs, optionally filtered by status"""
        async with self.get_cursor() as cursor:
            query = """
                SELECT tj.*, e.title as episode_title, pf.title as feed_title
                FROM transcription_jobs tj
                JOIN episodes e ON tj.episode_id = e.id
                JOIN podcast_feeds pf ON e.feed_id = pf.id
            """
            
            if status:
                query += " WHERE tj.status = ?"
                cursor.execute(query + " ORDER BY tj.created_at DESC", (status,))
            else:
                cursor.execute(query + " ORDER BY tj.created_at DESC")
            
            return [dict(row) for row in cursor.fetchall()]
    
    # Settings operations
    async def get_setting(self, key: str) -> Optional[str]:
        """Get a setting value"""
        async with self.get_cursor() as cursor:
            cursor.execute("SELECT value FROM app_settings WHERE key = ?", (key,))
            row = cursor.fetchone()
            return row['value'] if row else None
    
    async def set_setting(self, key: str, value: str) -> bool:
        """Set a setting value"""
        async with self.get_cursor() as cursor:
            cursor.execute("""
                INSERT OR REPLACE INTO app_settings (key, value, updated_at)
                VALUES (?, ?, ?)
            """, (key, value, datetime.now()))
            return cursor.rowcount > 0
    
    # Statistics
    async def get_stats(self) -> Dict[str, int]:
        """Get application statistics"""
        async with self.get_cursor() as cursor:
            stats = {}
            
            # Total feeds
            cursor.execute("SELECT COUNT(*) as count FROM podcast_feeds WHERE is_active = 1")
            stats['total_feeds'] = cursor.fetchone()['count']
            
            # Total episodes
            cursor.execute("SELECT COUNT(*) as count FROM episodes")
            stats['total_episodes'] = cursor.fetchone()['count']
            
            # Downloaded episodes
            cursor.execute("SELECT COUNT(*) as count FROM episodes WHERE download_status = 'completed'")
            stats['downloaded_episodes'] = cursor.fetchone()['count']
            
            # Completed transcriptions
            cursor.execute("SELECT COUNT(*) as count FROM transcription_jobs WHERE status = 'completed'")
            stats['completed_transcriptions'] = cursor.fetchone()['count']
            
            return stats
    
    async def close(self):
        """Close database connection"""
        if self._connection:
            self._connection.close()
            self._connection = None
            logger.info("Database connection closed")


# Global database service instance
_database_service: Optional[DatabaseService] = None


def get_database_service() -> DatabaseService:
    """Get the global database service instance"""
    global _database_service
    if _database_service is None:
        from pod2pub.config.settings import Settings
        settings = Settings()
        _database_service = DatabaseService(settings.database_path)
    return _database_service