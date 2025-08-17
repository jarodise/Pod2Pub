#!/usr/bin/env python3
"""
Export System for Pod2Pub
Handles exporting transcribed content to various formats (Markdown, PDF, EPUB)
"""

import asyncio
import json
import re
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Union, Any
from dataclasses import dataclass

from pod2pub.config.settings import get_settings
from pod2pub.services.database import get_database_service
from pod2pub.utils.logger import LoggerMixin, log_function_call


class ExportFormat(Enum):
    """Supported export formats"""
    MARKDOWN = "markdown"
    PDF = "pdf"
    EPUB = "epub"
    HTML = "html"
    TXT = "txt"


class ExportTemplate(Enum):
    """Export template styles"""
    BASIC = "basic"
    DETAILED = "detailed"
    SUMMARY = "summary"
    TRANSCRIPT_ONLY = "transcript_only"


@dataclass
class ExportOptions:
    """Export configuration options"""
    format: ExportFormat
    template: ExportTemplate = ExportTemplate.DETAILED
    include_metadata: bool = True
    include_timestamps: bool = True
    include_speaker_labels: bool = True
    include_summary: bool = True
    include_chapters: bool = True
    custom_title: Optional[str] = None
    custom_author: Optional[str] = None
    output_filename: Optional[str] = None
    
    # PDF specific options
    pdf_page_size: str = "A4"
    pdf_margin: str = "1in"
    pdf_font_size: int = 12
    
    # EPUB specific options
    epub_cover_image: Optional[str] = None
    epub_language: str = "en"
    
    def to_dict(self) -> Dict:
        """Convert to dictionary"""
        return {
            'format': self.format.value,
            'template': self.template.value,
            'include_metadata': self.include_metadata,
            'include_timestamps': self.include_timestamps,
            'include_speaker_labels': self.include_speaker_labels,
            'include_summary': self.include_summary,
            'include_chapters': self.include_chapters,
            'custom_title': self.custom_title,
            'custom_author': self.custom_author,
            'output_filename': self.output_filename,
            'pdf_page_size': self.pdf_page_size,
            'pdf_margin': self.pdf_margin,
            'pdf_font_size': self.pdf_font_size,
            'epub_cover_image': self.epub_cover_image,
            'epub_language': self.epub_language
        }


@dataclass
class ExportResult:
    """Result of export operation"""
    success: bool
    output_path: Optional[Path] = None
    file_size: Optional[int] = None
    error_message: Optional[str] = None
    export_time: Optional[float] = None
    
    def to_dict(self) -> Dict:
        """Convert to dictionary"""
        return {
            'success': self.success,
            'output_path': str(self.output_path) if self.output_path else None,
            'file_size': self.file_size,
            'error_message': self.error_message,
            'export_time': self.export_time
        }


class ExportSystem(LoggerMixin):
    """Export system for converting transcriptions to various formats"""
    
    def __init__(self):
        super().__init__()
        self.settings = get_settings()
        self.db = get_database_service()
        
        # Export directory
        self.export_dir = Path(self.settings.app_dir) / "exports"
        self.export_dir.mkdir(exist_ok=True)
        
        # Template directory
        self.template_dir = Path(__file__).parent.parent / "templates"
        
        # Supported formats and their handlers
        self.format_handlers = {
            ExportFormat.MARKDOWN: self._export_markdown,
            ExportFormat.HTML: self._export_html,
            ExportFormat.TXT: self._export_txt,
            ExportFormat.PDF: self._export_pdf,
            ExportFormat.EPUB: self._export_epub
        }
    
    @log_function_call
    async def export_episode(
        self,
        episode_id: int,
        options: ExportOptions,
        progress_callback: Optional[callable] = None
    ) -> ExportResult:
        """Export a single episode
        
        Args:
            episode_id: Episode database ID
            options: Export configuration
            progress_callback: Optional progress callback
            
        Returns:
            Export result
        """
        start_time = datetime.now()
        
        try:
            # Update progress
            if progress_callback:
                progress_callback(10)
            
            # Get episode data
            episode_data = await self._get_episode_data(episode_id)
            if not episode_data:
                return ExportResult(
                    success=False,
                    error_message=f"Episode {episode_id} not found"
                )
            
            # Update progress
            if progress_callback:
                progress_callback(30)
            
            # Get transcription data
            transcription_data = await self._get_transcription_data(episode_id)
            if not transcription_data:
                return ExportResult(
                    success=False,
                    error_message=f"No transcription found for episode {episode_id}"
                )
            
            # Update progress
            if progress_callback:
                progress_callback(50)
            
            # Generate content
            content_data = await self._prepare_content_data(
                episode_data, transcription_data, options
            )
            
            # Update progress
            if progress_callback:
                progress_callback(70)
            
            # Export to specified format
            handler = self.format_handlers.get(options.format)
            if not handler:
                return ExportResult(
                    success=False,
                    error_message=f"Unsupported format: {options.format.value}"
                )
            
            output_path = await handler(content_data, options)
            
            # Update progress
            if progress_callback:
                progress_callback(90)
            
            # Get file size
            file_size = output_path.stat().st_size if output_path.exists() else None
            
            # Calculate export time
            export_time = (datetime.now() - start_time).total_seconds()
            
            # Update progress
            if progress_callback:
                progress_callback(100)
            
            self.logger.info(
                f"Successfully exported episode {episode_id} to {options.format.value}"
            )
            
            return ExportResult(
                success=True,
                output_path=output_path,
                file_size=file_size,
                export_time=export_time
            )
            
        except Exception as e:
            error_msg = f"Export failed: {str(e)}"
            self.logger.error(error_msg)
            
            return ExportResult(
                success=False,
                error_message=error_msg,
                export_time=(datetime.now() - start_time).total_seconds()
            )
    
    @log_function_call
    async def export_multiple_episodes(
        self,
        episode_ids: List[int],
        options: ExportOptions,
        progress_callback: Optional[callable] = None
    ) -> List[ExportResult]:
        """Export multiple episodes
        
        Args:
            episode_ids: List of episode database IDs
            options: Export configuration
            progress_callback: Optional progress callback
            
        Returns:
            List of export results
        """
        results = []
        total_episodes = len(episode_ids)
        
        for i, episode_id in enumerate(episode_ids):
            # Individual episode progress callback
            def episode_progress(progress: int):
                if progress_callback:
                    overall_progress = int(((i + progress / 100) / total_episodes) * 100)
                    progress_callback(overall_progress)
            
            result = await self.export_episode(episode_id, options, episode_progress)
            results.append(result)
        
        return results
    
    async def _get_episode_data(self, episode_id: int) -> Optional[Dict]:
        """Get episode data from database"""
        try:
            episode = await self.db.get_episode(episode_id)
            return episode
        except Exception as e:
            self.logger.error(f"Failed to get episode data: {e}")
            return None
    
    async def _get_transcription_data(self, episode_id: int) -> Optional[Dict]:
        """Get transcription data from database"""
        try:
            transcription = await self.db.get_transcription_by_episode(episode_id)
            return transcription
        except Exception as e:
            self.logger.error(f"Failed to get transcription data: {e}")
            return None
    
    async def _prepare_content_data(
        self,
        episode_data: Dict,
        transcription_data: Dict,
        options: ExportOptions
    ) -> Dict:
        """Prepare content data for export"""
        content = {
            'episode': episode_data,
            'transcription': transcription_data,
            'options': options,
            'generated_at': datetime.now().isoformat(),
            'title': options.custom_title or episode_data.get('title', 'Untitled Episode'),
            'author': options.custom_author or episode_data.get('podcast_title', 'Unknown Podcast')
        }
        
        # Process transcription segments
        if transcription_data and 'segments' in transcription_data:
            segments = json.loads(transcription_data['segments']) if isinstance(
                transcription_data['segments'], str
            ) else transcription_data['segments']
            
            content['segments'] = segments
            content['full_text'] = self._extract_full_text(segments)
            
            if options.include_chapters:
                content['chapters'] = self._generate_chapters(segments)
            
            if options.include_summary:
                content['summary'] = self._generate_summary(segments)
        
        return content
    
    def _extract_full_text(self, segments: List[Dict]) -> str:
        """Extract full text from transcription segments"""
        return ' '.join(segment.get('text', '') for segment in segments)
    
    def _generate_chapters(self, segments: List[Dict]) -> List[Dict]:
        """Generate chapter markers from transcription segments"""
        chapters = []
        current_chapter = None
        chapter_threshold = 300  # 5 minutes in seconds
        
        for segment in segments:
            start_time = segment.get('start', 0)
            
            # Start new chapter if enough time has passed
            if not current_chapter or start_time - current_chapter['start'] > chapter_threshold:
                if current_chapter:
                    chapters.append(current_chapter)
                
                current_chapter = {
                    'title': f"Chapter {len(chapters) + 1}",
                    'start': start_time,
                    'text': segment.get('text', '')
                }
            else:
                # Add to current chapter
                current_chapter['text'] += ' ' + segment.get('text', '')
        
        # Add final chapter
        if current_chapter:
            chapters.append(current_chapter)
        
        return chapters
    
    def _generate_summary(self, segments: List[Dict]) -> str:
        """Generate a simple summary from transcription segments"""
        full_text = self._extract_full_text(segments)
        
        # Simple extractive summary - take first and last few sentences
        sentences = re.split(r'[.!?]+', full_text)
        sentences = [s.strip() for s in sentences if s.strip()]
        
        if len(sentences) <= 5:
            return full_text
        
        # Take first 2 and last 2 sentences
        summary_sentences = sentences[:2] + sentences[-2:]
        return '. '.join(summary_sentences) + '.'
    
    def _format_timestamp(self, seconds: float) -> str:
        """Format timestamp for display"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        seconds = int(seconds % 60)
        
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        else:
            return f"{minutes:02d}:{seconds:02d}"
    
    # Format-specific export methods
    
    async def _export_markdown(self, content_data: Dict, options: ExportOptions) -> Path:
        """Export to Markdown format"""
        filename = options.output_filename or f"{content_data['title']}.md"
        output_path = self.export_dir / filename
        
        # Generate Markdown content
        md_content = []
        
        # Title
        md_content.append(f"# {content_data['title']}\n")
        
        # Metadata
        if options.include_metadata:
            md_content.append("## Metadata\n")
            episode = content_data['episode']
            md_content.append(f"- **Podcast:** {episode.get('podcast_title', 'Unknown')}")
            md_content.append(f"- **Episode:** {episode.get('title', 'Untitled')}")
            md_content.append(f"- **Duration:** {episode.get('duration', 'Unknown')}")
            md_content.append(f"- **Published:** {episode.get('published_date', 'Unknown')}")
            md_content.append(f"- **Generated:** {content_data['generated_at']}\n")
        
        # Summary
        if options.include_summary and 'summary' in content_data:
            md_content.append("## Summary\n")
            md_content.append(f"{content_data['summary']}\n")
        
        # Chapters
        if options.include_chapters and 'chapters' in content_data:
            md_content.append("## Chapters\n")
            for i, chapter in enumerate(content_data['chapters'], 1):
                timestamp = self._format_timestamp(chapter['start'])
                md_content.append(f"### {chapter['title']} ({timestamp})\n")
                md_content.append(f"{chapter['text']}\n")
        
        # Full transcript
        md_content.append("## Transcript\n")
        
        if options.template == ExportTemplate.TRANSCRIPT_ONLY:
            md_content.append(content_data.get('full_text', ''))
        else:
            # Detailed transcript with timestamps
            segments = content_data.get('segments', [])
            for segment in segments:
                text = segment.get('text', '')
                if options.include_timestamps:
                    timestamp = self._format_timestamp(segment.get('start', 0))
                    md_content.append(f"**[{timestamp}]** {text}")
                else:
                    md_content.append(text)
        
        # Write to file
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(md_content))
        
        return output_path
    
    async def _export_html(self, content_data: Dict, options: ExportOptions) -> Path:
        """Export to HTML format"""
        filename = options.output_filename or f"{content_data['title']}.html"
        output_path = self.export_dir / filename
        
        # Generate HTML content
        html_content = [
            "<!DOCTYPE html>",
            "<html lang='en'>",
            "<head>",
            "<meta charset='UTF-8'>",
            "<meta name='viewport' content='width=device-width, initial-scale=1.0'>",
            f"<title>{content_data['title']}</title>",
            "<style>",
            "body { font-family: Arial, sans-serif; max-width: 800px; margin: 0 auto; padding: 20px; }",
            "h1, h2, h3 { color: #333; }",
            ".metadata { background: #f5f5f5; padding: 15px; border-radius: 5px; }",
            ".timestamp { color: #666; font-weight: bold; }",
            ".chapter { margin: 20px 0; }",
            "</style>",
            "</head>",
            "<body>",
            f"<h1>{content_data['title']}</h1>"
        ]
        
        # Metadata
        if options.include_metadata:
            html_content.append("<div class='metadata'>")
            html_content.append("<h2>Metadata</h2>")
            episode = content_data['episode']
            html_content.append(f"<p><strong>Podcast:</strong> {episode.get('podcast_title', 'Unknown')}</p>")
            html_content.append(f"<p><strong>Episode:</strong> {episode.get('title', 'Untitled')}</p>")
            html_content.append(f"<p><strong>Duration:</strong> {episode.get('duration', 'Unknown')}</p>")
            html_content.append(f"<p><strong>Published:</strong> {episode.get('published_date', 'Unknown')}</p>")
            html_content.append("</div>")
        
        # Summary
        if options.include_summary and 'summary' in content_data:
            html_content.append("<h2>Summary</h2>")
            html_content.append(f"<p>{content_data['summary']}</p>")
        
        # Chapters
        if options.include_chapters and 'chapters' in content_data:
            html_content.append("<h2>Chapters</h2>")
            for chapter in content_data['chapters']:
                timestamp = self._format_timestamp(chapter['start'])
                html_content.append(f"<div class='chapter'>")
                html_content.append(f"<h3>{chapter['title']} <span class='timestamp'>({timestamp})</span></h3>")
                html_content.append(f"<p>{chapter['text']}</p>")
                html_content.append("</div>")
        
        # Transcript
        html_content.append("<h2>Transcript</h2>")
        
        if options.template == ExportTemplate.TRANSCRIPT_ONLY:
            html_content.append(f"<p>{content_data.get('full_text', '')}</p>")
        else:
            segments = content_data.get('segments', [])
            for segment in segments:
                text = segment.get('text', '')
                if options.include_timestamps:
                    timestamp = self._format_timestamp(segment.get('start', 0))
                    html_content.append(f"<p><span class='timestamp'>[{timestamp}]</span> {text}</p>")
                else:
                    html_content.append(f"<p>{text}</p>")
        
        html_content.extend(["</body>", "</html>"])
        
        # Write to file
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(html_content))
        
        return output_path
    
    async def _export_txt(self, content_data: Dict, options: ExportOptions) -> Path:
        """Export to plain text format"""
        filename = options.output_filename or f"{content_data['title']}.txt"
        output_path = self.export_dir / filename
        
        # Generate text content
        txt_content = []
        
        # Title
        txt_content.append(content_data['title'])
        txt_content.append('=' * len(content_data['title']))
        txt_content.append('')
        
        # Metadata
        if options.include_metadata:
            txt_content.append('METADATA')
            txt_content.append('-' * 8)
            episode = content_data['episode']
            txt_content.append(f"Podcast: {episode.get('podcast_title', 'Unknown')}")
            txt_content.append(f"Episode: {episode.get('title', 'Untitled')}")
            txt_content.append(f"Duration: {episode.get('duration', 'Unknown')}")
            txt_content.append(f"Published: {episode.get('published_date', 'Unknown')}")
            txt_content.append('')
        
        # Summary
        if options.include_summary and 'summary' in content_data:
            txt_content.append('SUMMARY')
            txt_content.append('-' * 7)
            txt_content.append(content_data['summary'])
            txt_content.append('')
        
        # Transcript
        txt_content.append('TRANSCRIPT')
        txt_content.append('-' * 10)
        
        if options.template == ExportTemplate.TRANSCRIPT_ONLY:
            txt_content.append(content_data.get('full_text', ''))
        else:
            segments = content_data.get('segments', [])
            for segment in segments:
                text = segment.get('text', '')
                if options.include_timestamps:
                    timestamp = self._format_timestamp(segment.get('start', 0))
                    txt_content.append(f"[{timestamp}] {text}")
                else:
                    txt_content.append(text)
        
        # Write to file
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(txt_content))
        
        return output_path
    
    async def _export_pdf(self, content_data: Dict, options: ExportOptions) -> Path:
        """Export to PDF format (requires additional dependencies)"""
        # For now, export as HTML and suggest PDF conversion
        # In a full implementation, you would use libraries like reportlab or weasyprint
        
        html_path = await self._export_html(content_data, options)
        
        # Rename to PDF extension for now
        pdf_filename = options.output_filename or f"{content_data['title']}.pdf"
        pdf_path = self.export_dir / pdf_filename
        
        # Copy HTML file to PDF name (placeholder)
        import shutil
        shutil.copy2(html_path, pdf_path)
        
        self.logger.warning("PDF export is not fully implemented. Generated HTML file instead.")
        
        return pdf_path
    
    async def _export_epub(self, content_data: Dict, options: ExportOptions) -> Path:
        """Export to EPUB format (requires additional dependencies)"""
        # For now, export as HTML and suggest EPUB conversion
        # In a full implementation, you would use libraries like ebooklib
        
        html_path = await self._export_html(content_data, options)
        
        # Rename to EPUB extension for now
        epub_filename = options.output_filename or f"{content_data['title']}.epub"
        epub_path = self.export_dir / epub_filename
        
        # Copy HTML file to EPUB name (placeholder)
        import shutil
        shutil.copy2(html_path, epub_path)
        
        self.logger.warning("EPUB export is not fully implemented. Generated HTML file instead.")
        
        return epub_path
    
    def get_export_formats(self) -> List[str]:
        """Get list of supported export formats"""
        return [fmt.value for fmt in ExportFormat]
    
    def get_export_templates(self) -> List[str]:
        """Get list of available export templates"""
        return [tpl.value for tpl in ExportTemplate]
    
    async def cleanup_old_exports(self, days: int = 30):
        """Clean up old export files
        
        Args:
            days: Number of days to keep export files
        """
        cutoff_time = datetime.now().timestamp() - (days * 24 * 60 * 60)
        cleaned_count = 0
        
        for file_path in self.export_dir.iterdir():
            if file_path.is_file() and file_path.stat().st_mtime < cutoff_time:
                try:
                    file_path.unlink()
                    cleaned_count += 1
                except Exception as e:
                    self.logger.warning(f"Failed to delete old export file {file_path}: {e}")
        
        self.logger.info(f"Cleaned up {cleaned_count} old export files")


# Global service instance
_export_system: Optional[ExportSystem] = None


def get_export_system() -> ExportSystem:
    """Get global export system instance"""
    global _export_system
    if _export_system is None:
        _export_system = ExportSystem()
    return _export_system