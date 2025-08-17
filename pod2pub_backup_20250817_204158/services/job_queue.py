#!/usr/bin/env python3
"""
Job Queue System for Pod2Pub
Manages background processing tasks for downloads and transcriptions
"""

import asyncio
import json
import uuid
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Union
from dataclasses import dataclass, asdict

from pod2pub.config.settings import get_settings
from pod2pub.services.database import get_database_service
from pod2pub.services.audio_downloader import get_downloader_service
from pod2pub.services.transcription_engine import get_transcription_engine
from pod2pub.utils.logger import LoggerMixin, log_function_call


class JobType(Enum):
    """Types of background jobs"""
    DOWNLOAD_EPISODE = "download_episode"
    TRANSCRIBE_AUDIO = "transcribe_audio"
    EXPORT_CONTENT = "export_content"
    PARSE_FEED = "parse_feed"
    CLEANUP_FILES = "cleanup_files"


class JobStatus(Enum):
    """Job execution status"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    RETRYING = "retrying"


class JobPriority(Enum):
    """Job priority levels"""
    LOW = 1
    NORMAL = 2
    HIGH = 3
    URGENT = 4


@dataclass
class JobResult:
    """Result of job execution"""
    success: bool
    data: Optional[Dict] = None
    error: Optional[str] = None
    output_files: Optional[List[str]] = None
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class Job:
    """Background job definition"""
    id: str
    type: JobType
    status: JobStatus
    priority: JobPriority
    data: Dict[str, Any]
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    result: Optional[JobResult] = None
    retry_count: int = 0
    max_retries: int = 3
    progress: int = 0
    error_message: Optional[str] = None
    
    def to_dict(self) -> Dict:
        """Convert job to dictionary for serialization"""
        data = asdict(self)
        # Convert enums to strings
        data['type'] = self.type.value
        data['status'] = self.status.value
        data['priority'] = self.priority.value
        # Convert datetime objects
        data['created_at'] = self.created_at.isoformat()
        if self.started_at:
            data['started_at'] = self.started_at.isoformat()
        if self.completed_at:
            data['completed_at'] = self.completed_at.isoformat()
        return data
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'Job':
        """Create job from dictionary"""
        # Convert string enums back to enum objects
        data['type'] = JobType(data['type'])
        data['status'] = JobStatus(data['status'])
        data['priority'] = JobPriority(data['priority'])
        # Convert datetime strings back to datetime objects
        data['created_at'] = datetime.fromisoformat(data['created_at'])
        if data.get('started_at'):
            data['started_at'] = datetime.fromisoformat(data['started_at'])
        if data.get('completed_at'):
            data['completed_at'] = datetime.fromisoformat(data['completed_at'])
        # Convert result dict back to JobResult if present
        if data.get('result'):
            data['result'] = JobResult(**data['result'])
        return cls(**data)
    
    @property
    def duration(self) -> Optional[timedelta]:
        """Get job execution duration"""
        if self.started_at and self.completed_at:
            return self.completed_at - self.started_at
        return None
    
    @property
    def is_finished(self) -> bool:
        """Check if job is in a finished state"""
        return self.status in [JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED]
    
    @property
    def can_retry(self) -> bool:
        """Check if job can be retried"""
        return self.status == JobStatus.FAILED and self.retry_count < self.max_retries


class JobQueue(LoggerMixin):
    """Background job queue manager"""
    
    def __init__(self):
        super().__init__()
        self.settings = get_settings()
        self.db = get_database_service()
        
        # Job storage
        self.jobs: Dict[str, Job] = {}
        self.job_queue: asyncio.Queue = asyncio.Queue()
        
        # Worker management
        self.workers: List[asyncio.Task] = []
        self.max_workers = self.settings.max_concurrent_jobs
        self.running = False
        
        # Job handlers
        self.job_handlers: Dict[JobType, Callable] = {
            JobType.DOWNLOAD_EPISODE: self._handle_download_episode,
            JobType.TRANSCRIBE_AUDIO: self._handle_transcribe_audio,
            JobType.EXPORT_CONTENT: self._handle_export_content,
            JobType.PARSE_FEED: self._handle_parse_feed,
            JobType.CLEANUP_FILES: self._handle_cleanup_files,
        }
        
        # Progress callbacks
        self.progress_callbacks: Dict[str, Callable[[str, int], None]] = {}
    
    @log_function_call
    async def start(self):
        """Start the job queue workers"""
        if self.running:
            return
        
        self.running = True
        
        # Load pending jobs from database
        await self._load_pending_jobs()
        
        # Start worker tasks
        for i in range(self.max_workers):
            worker = asyncio.create_task(self._worker(f"worker-{i}"))
            self.workers.append(worker)
        
        self.logger.info(f"Job queue started with {self.max_workers} workers")
    
    async def stop(self):
        """Stop the job queue workers"""
        if not self.running:
            return
        
        self.running = False
        
        # Cancel all workers
        for worker in self.workers:
            worker.cancel()
        
        # Wait for workers to finish
        await asyncio.gather(*self.workers, return_exceptions=True)
        
        self.workers.clear()
        self.logger.info("Job queue stopped")
    
    @log_function_call
    async def add_job(
        self,
        job_type: JobType,
        data: Dict[str, Any],
        priority: JobPriority = JobPriority.NORMAL,
        max_retries: int = 3
    ) -> str:
        """Add a new job to the queue
        
        Args:
            job_type: Type of job to execute
            data: Job data/parameters
            priority: Job priority
            max_retries: Maximum retry attempts
            
        Returns:
            Job ID
        """
        job_id = str(uuid.uuid4())
        
        job = Job(
            id=job_id,
            type=job_type,
            status=JobStatus.PENDING,
            priority=priority,
            data=data,
            created_at=datetime.now(),
            max_retries=max_retries
        )
        
        # Store job
        self.jobs[job_id] = job
        
        # Save to database
        await self._save_job_to_db(job)
        
        # Add to queue
        await self.job_queue.put(job)
        
        self.logger.info(f"Added job {job_id} ({job_type.value}) to queue")
        return job_id
    
    async def get_job(self, job_id: str) -> Optional[Job]:
        """Get job by ID
        
        Args:
            job_id: Job identifier
            
        Returns:
            Job object or None
        """
        return self.jobs.get(job_id)
    
    async def cancel_job(self, job_id: str) -> bool:
        """Cancel a job
        
        Args:
            job_id: Job identifier
            
        Returns:
            True if cancelled successfully
        """
        job = self.jobs.get(job_id)
        if not job:
            return False
        
        if job.status in [JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED]:
            return False
        
        job.status = JobStatus.CANCELLED
        job.completed_at = datetime.now()
        
        # Update database
        await self._save_job_to_db(job)
        
        self.logger.info(f"Job {job_id} cancelled")
        return True
    
    async def retry_job(self, job_id: str) -> bool:
        """Retry a failed job
        
        Args:
            job_id: Job identifier
            
        Returns:
            True if retry was queued
        """
        job = self.jobs.get(job_id)
        if not job or not job.can_retry:
            return False
        
        job.status = JobStatus.PENDING
        job.retry_count += 1
        job.started_at = None
        job.completed_at = None
        job.progress = 0
        job.error_message = None
        
        # Add back to queue
        await self.job_queue.put(job)
        
        # Update database
        await self._save_job_to_db(job)
        
        self.logger.info(f"Job {job_id} queued for retry (attempt {job.retry_count})")
        return True
    
    def get_job_stats(self) -> Dict[str, int]:
        """Get job queue statistics
        
        Returns:
            Dictionary with job statistics
        """
        stats = {
            'total': len(self.jobs),
            'pending': 0,
            'running': 0,
            'completed': 0,
            'failed': 0,
            'cancelled': 0,
            'retrying': 0
        }
        
        for job in self.jobs.values():
            status_key = job.status.value
            if status_key in stats:
                stats[status_key] += 1
        
        return stats
    
    def get_jobs_by_status(self, status: JobStatus) -> List[Job]:
        """Get jobs by status
        
        Args:
            status: Job status to filter by
            
        Returns:
            List of jobs with the specified status
        """
        return [job for job in self.jobs.values() if job.status == status]
    
    def set_progress_callback(self, job_id: str, callback: Callable[[str, int], None]):
        """Set progress callback for a job
        
        Args:
            job_id: Job identifier
            callback: Progress callback function
        """
        self.progress_callbacks[job_id] = callback
    
    def _update_job_progress(self, job_id: str, progress: int):
        """Update job progress and call callback if set"""
        job = self.jobs.get(job_id)
        if job:
            job.progress = progress
            
            # Call progress callback if set
            callback = self.progress_callbacks.get(job_id)
            if callback:
                try:
                    callback(job_id, progress)
                except Exception as e:
                    self.logger.warning(f"Progress callback failed for job {job_id}: {e}")
    
    async def _worker(self, worker_name: str):
        """Background worker to process jobs"""
        self.logger.info(f"Worker {worker_name} started")
        
        while self.running:
            try:
                # Get next job from queue
                job = await asyncio.wait_for(self.job_queue.get(), timeout=1.0)
                
                # Skip cancelled jobs
                if job.status == JobStatus.CANCELLED:
                    continue
                
                # Process job
                await self._process_job(job, worker_name)
                
            except asyncio.TimeoutError:
                # No jobs available, continue
                continue
            except asyncio.CancelledError:
                # Worker cancelled
                break
            except Exception as e:
                self.logger.error(f"Worker {worker_name} error: {e}")
        
        self.logger.info(f"Worker {worker_name} stopped")
    
    async def _process_job(self, job: Job, worker_name: str):
        """Process a single job"""
        self.logger.info(f"Worker {worker_name} processing job {job.id} ({job.type.value})")
        
        # Update job status
        job.status = JobStatus.RUNNING
        job.started_at = datetime.now()
        await self._save_job_to_db(job)
        
        try:
            # Get job handler
            handler = self.job_handlers.get(job.type)
            if not handler:
                raise ValueError(f"No handler for job type: {job.type.value}")
            
            # Execute job
            result = await handler(job)
            
            # Update job with result
            job.status = JobStatus.COMPLETED
            job.result = result
            job.completed_at = datetime.now()
            job.progress = 100
            
            self.logger.info(f"Job {job.id} completed successfully")
            
        except Exception as e:
            # Job failed
            error_msg = str(e)
            job.status = JobStatus.FAILED
            job.error_message = error_msg
            job.completed_at = datetime.now()
            job.result = JobResult(success=False, error=error_msg)
            
            self.logger.error(f"Job {job.id} failed: {error_msg}")
            
            # Auto-retry if possible
            if job.can_retry:
                self.logger.info(f"Auto-retrying job {job.id} (attempt {job.retry_count + 1})")
                await asyncio.sleep(2 ** job.retry_count)  # Exponential backoff
                await self.retry_job(job.id)
        
        finally:
            # Save final job state
            await self._save_job_to_db(job)
            
            # Update progress
            self._update_job_progress(job.id, job.progress)
    
    # Job Handlers
    
    async def _handle_download_episode(self, job: Job) -> JobResult:
        """Handle episode download job"""
        data = job.data
        episode_id = data['episode_id']
        audio_url = data['audio_url']
        filename = data.get('filename')
        
        downloader = get_downloader_service()
        
        # Set up progress callback
        def progress_callback(downloaded: int, total: int):
            if total > 0:
                progress = int((downloaded / total) * 100)
                self._update_job_progress(job.id, progress)
        
        success, message, file_path = await downloader.download_episode(
            episode_id, audio_url, filename, progress_callback
        )
        
        return JobResult(
            success=success,
            data={'message': message, 'file_path': str(file_path) if file_path else None},
            error=None if success else message,
            output_files=[str(file_path)] if file_path else None
        )
    
    async def _handle_transcribe_audio(self, job: Job) -> JobResult:
        """Handle audio transcription job"""
        data = job.data
        audio_path = Path(data['audio_path'])
        
        transcription_engine = get_transcription_engine()
        
        # Set up progress callback
        def progress_callback(current: int, total: int):
            if total > 0:
                progress = int((current / total) * 100)
                self._update_job_progress(job.id, progress)
        
        result = await transcription_engine.transcribe_audio(
            audio_path, job.id, progress_callback
        )
        
        if result:
            return JobResult(
                success=True,
                data=result.to_dict(),
                output_files=[]  # Transcription is stored in database
            )
        else:
            return JobResult(
                success=False,
                error="Transcription failed"
            )
    
    async def _handle_export_content(self, job: Job) -> JobResult:
        """Handle content export job"""
        # Placeholder for export functionality
        data = job.data
        export_format = data.get('format', 'markdown')
        
        # Simulate export process
        await asyncio.sleep(2)
        
        return JobResult(
            success=True,
            data={'format': export_format, 'message': 'Export completed'},
            output_files=[]
        )
    
    async def _handle_parse_feed(self, job: Job) -> JobResult:
        """Handle RSS feed parsing job"""
        from pod2pub.services.rss_parser import get_rss_service
        
        data = job.data
        feed_url = data['feed_url']
        
        rss_service = get_rss_service()
        
        # Validate and parse feed
        is_valid, message = await rss_service.validate_feed_url(feed_url)
        if not is_valid:
            return JobResult(success=False, error=message)
        
        feed_data = await rss_service.parse_feed(feed_url)
        if not feed_data:
            return JobResult(success=False, error="Failed to parse feed")
        
        return JobResult(
            success=True,
            data=feed_data
        )
    
    async def _handle_cleanup_files(self, job: Job) -> JobResult:
        """Handle file cleanup job"""
        downloader = get_downloader_service()
        cleaned_count = await downloader.cleanup_failed_downloads()
        
        return JobResult(
            success=True,
            data={'cleaned_files': cleaned_count}
        )
    
    # Database operations
    
    async def _save_job_to_db(self, job: Job):
        """Save job to database"""
        try:
            job_data = job.to_dict()
            await self.db.save_job(job.id, job_data)
        except Exception as e:
            self.logger.error(f"Failed to save job {job.id} to database: {e}")
    
    async def _load_pending_jobs(self):
        """Load pending jobs from database"""
        try:
            pending_jobs = await self.db.get_pending_jobs()
            
            for job_data in pending_jobs:
                job = Job.from_dict(job_data)
                self.jobs[job.id] = job
                
                # Add to queue if still pending
                if job.status == JobStatus.PENDING:
                    await self.job_queue.put(job)
            
            self.logger.info(f"Loaded {len(pending_jobs)} pending jobs from database")
            
        except Exception as e:
            self.logger.error(f"Failed to load pending jobs: {e}")
    
    async def cleanup_old_jobs(self, days: int = 7):
        """Clean up old completed jobs
        
        Args:
            days: Number of days to keep completed jobs
        """
        cutoff_date = datetime.now() - timedelta(days=days)
        
        jobs_to_remove = [
            job_id for job_id, job in self.jobs.items()
            if job.is_finished and job.completed_at and job.completed_at < cutoff_date
        ]
        
        for job_id in jobs_to_remove:
            del self.jobs[job_id]
            await self.db.delete_job(job_id)
        
        self.logger.info(f"Cleaned up {len(jobs_to_remove)} old jobs")


# Global service instance
_job_queue: Optional[JobQueue] = None


def get_job_queue() -> JobQueue:
    """Get global job queue instance"""
    global _job_queue
    if _job_queue is None:
        _job_queue = JobQueue()
    return _job_queue