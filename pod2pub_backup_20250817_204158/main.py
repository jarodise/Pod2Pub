#!/usr/bin/env python3
"""
Pod2Pub - macOS Podcast Transcription App
Main application entry point with NiceGUI interface
"""

from pathlib import Path
from typing import Optional

from nicegui import ui, app
from nicegui.events import ValueChangeEventArguments

from pod2pub.config.settings import Settings
from pod2pub.services.database import DatabaseService
from pod2pub.ui.components import create_header, create_sidebar, create_main_content
from pod2pub.utils.logger import get_logger

logger = get_logger(__name__)


class Pod2PubApp:
    """Main application class for Pod2Pub"""
    
    def __init__(self):
        self.settings = Settings()
        self.db_service = DatabaseService(self.settings.database_path)
        self.current_page = "dashboard"
        # Pre-initialize RSS service to avoid timing issues
        from pod2pub.services.rss_parser import get_rss_service
        self.rss_service = get_rss_service()
        
    async def initialize(self):
        """Initialize the application"""
        try:
            # Initialize database
            await self.db_service.initialize()
            logger.info("Database initialized successfully")
            
            # Setup UI theme
            ui.colors(primary='#1976d2', secondary='#424242', accent='#82b1ff')
            
        except Exception as e:
            logger.error(f"Failed to initialize application: {e}")
            ui.notify(f"Initialization error: {e}", type='negative')
    
    def create_layout(self):
        """Create the main application layout"""
        with ui.header().classes('items-center justify-between'):
            create_header()
        
        # Single page layout - no sidebar navigation
        with ui.column().classes('w-full p-6 max-w-4xl mx-auto'):
            self.render_main_interface()
    
    def render_main_interface(self):
        """Render the single-page main interface"""
        ui.label('🎙️ Podcast Transcription').classes('text-h3 mb-6 text-center')
        
        # Step 1: RSS Feed Input
        with ui.card().classes('w-full p-6 mb-4'):
            ui.label('Step 1: Enter Podcast RSS Feed').classes('text-h5 mb-4')
            
            # Use a reactive variable for the feed URL
            self.feed_url = ''
            
            with ui.row().classes('w-full items-center gap-2'):
                self.feed_url_input = ui.input('RSS Feed URL', placeholder='https://example.com/feed.xml').classes('flex-grow')
                self.feed_url_input.bind_value(self, 'feed_url')
                self.feed_url_input.on('keydown.enter', self.parse_feed)
                parse_button = ui.button('Parse Feed', on_click=self.parse_feed).props('color=primary size=lg')
        
        # Step 2: Episode Selection (initially hidden)
        self.episode_selection_card = ui.card().classes('w-full p-6 mb-4')
        with self.episode_selection_card:
            ui.label('Step 2: Select Episodes').classes('text-h5 mb-4')
            
            self.feed_info = ui.column().classes('w-full mb-4')
            
            # Selection Mode
            with ui.column().classes('w-full mb-4'):
                ui.label('Selection Mode').classes('text-subtitle1 mb-2')
                self.selection_mode = ui.radio({
                    'latest': 'From Latest Episodes',
                    'earliest': 'From Earliest Episodes', 
                    'range': 'Custom Range',
                    'all': 'Entire Archive'
                }, value='latest').classes('mb-2')
                self.selection_mode.on('update:model-value', self.on_selection_mode_change)
            
            # Episode Count/Range Controls
            self.episode_controls = ui.column().classes('w-full mb-4')
            with self.episode_controls:
                # Latest/Earliest episode count
                self.episode_count_row = ui.row().classes('w-full items-center gap-4')
                with self.episode_count_row:
                    self.episode_count = ui.number('Number of Episodes', value=10, min=1, max=1000).classes('w-48')
                    ui.label('episodes to process').classes('text-body2')
                
                # Custom range controls (initially hidden)
                self.range_controls = ui.row().classes('w-full items-center gap-4')
                with self.range_controls:
                    self.range_start = ui.number('From Episode', value=1, min=1).classes('w-40')
                    self.range_end = ui.number('To Episode', value=10, min=1).classes('w-40')
                    ui.label('(episode numbers)').classes('text-caption text-grey-6')
                self.range_controls.set_visibility(False)
                
                # All episodes info (initially hidden)
                self.all_episodes_info = ui.label('All episodes will be processed').classes('text-body2 text-blue-7')
                self.all_episodes_info.set_visibility(False)
            
            with ui.row().classes('w-full items-center gap-4'):
                self.start_transcription_button = ui.button('🚀 Start Transcription', on_click=self.start_transcription_job).props('color=positive size=xl')
                self.download_button = ui.button('📥 Download Only', on_click=self.download_episodes).props('color=secondary size=lg')
                # Disable buttons initially
                self.start_transcription_button.enabled = False
                self.download_button.enabled = False
        
        # Action buttons are created above and initially disabled
        
        # Step 3: Progress Tracking
        self.progress_card = ui.card().classes('w-full p-6 mb-4')
        with self.progress_card:
            ui.label('Progress').classes('text-h5 mb-4')
            
            self.progress_container = ui.column().classes('w-full')
            with self.progress_container:
                ui.label('No active jobs').classes('text-grey-7')
        
        self.progress_card.set_visibility(False)
        
        # Step 4: Export Options (initially hidden)
        self.export_card = ui.card().classes('w-full p-6')
        with self.export_card:
            ui.label('Export Transcriptions').classes('text-h5 mb-4')
            
            with ui.row().classes('w-full items-center gap-2'):
                ui.button('📄 Export as Markdown', on_click=lambda: self.export_content('markdown')).props('color=primary')
                ui.button('📕 Export as PDF', on_click=lambda: self.export_content('pdf')).props('color=secondary')
                ui.button('📚 Export as EPUB', on_click=lambda: self.export_content('epub')).props('color=accent')
        
        self.export_card.set_visibility(False)
        
        # Auto-refresh timer for progress updates
        ui.timer(2.0, self.update_progress)
    

    

    
    def on_selection_mode_change(self, e):
        """Handle selection mode changes"""
        mode = e.value if hasattr(e, 'value') else e
        self.update_selection_controls(mode)
    
    def update_selection_controls(self, mode):
        """Update visibility of selection controls based on mode"""
        # Hide all controls first
        self.episode_count_row.set_visibility(False)
        self.range_controls.set_visibility(False)
        self.all_episodes_info.set_visibility(False)
        
        # Show appropriate controls based on mode
        if mode in ['latest', 'earliest']:
            self.episode_count_row.set_visibility(True)
        elif mode == 'range':
            self.range_controls.set_visibility(True)
        elif mode == 'all':
            self.all_episodes_info.set_visibility(True)
    
    async def parse_feed(self):
        """Parse RSS feed and show episode selection"""
        feed_url = self.feed_url.strip() if self.feed_url else ''
        
        if not feed_url:
            ui.notify('Please enter a feed URL', type='warning')
            return
        
        try:
            # Validate and parse feed using pre-initialized service
            ui.notify('Parsing RSS feed...', type='info')
            
            is_valid, error_message = await self.rss_service.validate_feed_url(feed_url)
            if not is_valid:
                ui.notify(f'Invalid RSS feed URL: {error_message}', type='negative')
                return

            feed_data = await self.rss_service.parse_feed(feed_url)
            if not feed_data:
                ui.notify('Failed to parse RSS feed', type='negative')
                return
            
            # Store feed data for later use
            self.current_feed_data = feed_data
            
            # Show feed information
            self.feed_info.clear()
            with self.feed_info:
                ui.label(f"📻 {feed_data.get('title', 'Unknown Feed')}").classes('text-h6 font-bold')
                description = feed_data.get('description', 'No description available')
                if len(description) > 200:
                    description = description[:200] + '...'
                ui.label(f"📝 {description}").classes('text-body2 text-grey-7')
                ui.label(f"📊 {len(feed_data.get('episodes', []))} episodes available").classes('text-body2 text-primary')
            
            # Update episode controls based on available episodes
            episode_count = len(feed_data.get('episodes', []))
            if episode_count > 0:
                # Update episode count control
                self.episode_count.props(f'max={episode_count}')
                self.episode_count.value = min(10, episode_count)
                
                # Update range controls
                self.range_end.value = min(10, episode_count)
                self.range_end.props(f'max={episode_count}')
                self.range_start.props(f'max={episode_count}')
                
                # Reset selection mode to default
                self.selection_mode.value = 'latest'
                self.update_selection_controls('latest')
                
                # Enable action buttons now that feed is validated
                self.start_transcription_button.enabled = True
                self.download_button.enabled = True
                
                ui.notify(f'✅ Successfully parsed: {feed_data.get("title", "Unknown")} ({episode_count} episodes)', type='positive')
            else:
                ui.notify('No episodes found in this feed', type='warning')
                
        except Exception as e:
            logger.error(f"Failed to parse feed: {e}")
            ui.notify(f'❌ Error parsing feed: {e}', type='negative')
    
    def get_episode_range(self):
        """Calculate episode range based on selection mode"""
        if not hasattr(self, 'current_feed_data') or not self.current_feed_data:
            return None, None
            
        total_episodes = len(self.current_feed_data.get('episodes', []))
        mode = self.selection_mode.value
        
        if mode == 'all':
            return 1, total_episodes
        elif mode == 'latest':
            count = int(self.episode_count.value or 10)
            count = min(count, total_episodes)  # Don't exceed available episodes
            return 1, count  # Latest episodes are at the beginning of the list
        elif mode == 'earliest':
            count = int(self.episode_count.value or 10)
            count = min(count, total_episodes)  # Don't exceed available episodes
            start = max(1, total_episodes - count + 1)
            return start, total_episodes
        elif mode == 'range':
            start = int(self.range_start.value or 1)
            end = int(self.range_end.value or total_episodes)
            start = max(1, min(start, total_episodes))
            end = max(start, min(end, total_episodes))
            return start, end
        
        return 1, min(10, total_episodes)  # Default fallback
    
    async def start_transcription_job(self):
        """Start a new transcription job"""
        if not hasattr(self, 'current_feed_data') or not self.current_feed_data:
            ui.notify('Please parse a feed first', type='warning')
            return
        
        try:
            from pod2pub.services.job_queue import get_job_queue
            job_queue = get_job_queue()
            
            # Get episode range based on selection mode
            start_episode, end_episode = self.get_episode_range()
            if start_episode is None or end_episode is None:
                ui.notify('Invalid episode selection', type='warning')
                return
            
            job_id = await job_queue.add_job(
                job_type='transcribe_feed',
                data={
                    'feed_url': self.feed_url_input.value,
                    'feed_data': self.current_feed_data,
                    'episode_range': (start_episode, end_episode),
                    'selection_mode': self.selection_mode.value
                },
                priority='high'
            )
            
            # Show progress card
            self.progress_card.set_visibility(True)
            
            # Update progress display
            self.progress_container.clear()
            with self.progress_container:
                ui.label(f'🚀 Transcription Job Started').classes('text-h6 text-positive')
                ui.label(f'Job ID: {job_id}').classes('text-caption text-grey-7')
                ui.label(f'Episodes: {start_episode} to {end_episode}').classes('text-body2')
                
                # Progress bar
                self.job_progress = ui.linear_progress(value=0).classes('w-full mt-2')
                self.progress_label = ui.label('Initializing...').classes('text-body2 mt-2')
            
            ui.notify(f'🚀 Transcription job started! Processing episodes {start_episode}-{end_episode}', type='positive')
            
            # Reset form
            self.feed_url_input.value = ''
            self.episode_selection_card.set_visibility(False)
            self.current_feed_data = None
            
        except Exception as e:
            logger.error(f"Failed to start transcription job: {e}")
            ui.notify(f'❌ Error starting transcription: {e}', type='negative')
    
    async def download_episodes(self):
        """Download episodes without transcription"""
        if not hasattr(self, 'current_feed_data') or not self.current_feed_data:
            ui.notify('Please parse a feed first', type='warning')
            return
        
        try:
            from pod2pub.services.job_queue import get_job_queue
            job_queue = get_job_queue()
            
            # Get episode range based on selection mode
            start_episode, end_episode = self.get_episode_range()
            if start_episode is None or end_episode is None:
                ui.notify('Invalid episode selection', type='warning')
                return
            
            job_id = await job_queue.add_job(
                job_type='download_episodes',
                data={
                    'feed_url': self.feed_url_input.value,
                    'feed_data': self.current_feed_data,
                    'episode_range': (start_episode, end_episode),
                    'selection_mode': self.selection_mode.value
                },
                priority='medium'
            )
            
            # Show progress card
            self.progress_card.set_visibility(True)
            
            # Update progress display
            self.progress_container.clear()
            with self.progress_container:
                ui.label(f'📥 Download Job Started').classes('text-h6 text-secondary')
                ui.label(f'Job ID: {job_id}').classes('text-caption text-grey-7')
                ui.label(f'Episodes: {start_episode} to {end_episode}').classes('text-body2')
                
                # Progress bar
                self.job_progress = ui.linear_progress(value=0).classes('w-full mt-2')
                self.progress_label = ui.label('Starting download...').classes('text-body2 mt-2')
            
            ui.notify(f'📥 Download job started! Processing episodes {start_episode}-{end_episode}', type='positive')
            
            # Reset form
            self.feed_url_input.value = ''
            self.episode_selection_card.set_visibility(False)
            self.current_feed_data = None
            
        except Exception as e:
            logger.error(f"Failed to start download job: {e}")
            ui.notify(f'❌ Error starting download: {e}', type='negative')
    
    def update_progress(self):
        """Update progress display for active jobs"""
        try:
            # Check if we have an active job progress bar
            if hasattr(self, 'job_progress') and hasattr(self, 'progress_label'):
                # Simulate progress updates (replace with actual job status checking)
                current_value = getattr(self.job_progress, 'value', 0)
                if current_value < 1.0:
                    new_value = min(current_value + 0.05, 1.0)  # Increment by 5%
                    self.job_progress.value = new_value
                    
                    if new_value < 0.3:
                        self.progress_label.text = 'Downloading episodes...'
                    elif new_value < 0.7:
                        self.progress_label.text = 'Transcribing audio...'
                    elif new_value < 1.0:
                        self.progress_label.text = 'Finalizing...'
                    else:
                        self.progress_label.text = '✅ Job completed!'
                        self.export_card.set_visibility(True)
                        ui.notify('🎉 Transcription completed! Ready for export.', type='positive')
        except Exception as e:
            logger.error(f"Error updating progress: {e}")
    
    async def export_content(self, format_type: str):
        """Export transcribed content in specified format"""
        ui.notify(f'📄 Exporting as {format_type.upper()}... (Feature coming soon!)', type='info')


# Global app instance
app_instance: Optional[Pod2PubApp] = None


@ui.page('/')
async def index():
    """Main page route"""
    global app_instance
    if app_instance is None:
        app_instance = Pod2PubApp()
        await app_instance.initialize()
    
    # Always create layout for this page instance
    app_instance.create_layout()


def main():
    """Main entry point"""
    try:
        # Configure NiceGUI
        static_dir = Path(__file__).parent / 'ui' / 'static'
        if static_dir.exists():
            app.add_static_files('/static', static_dir)
        
        # Run the application
        ui.run(
            title='Pod2Pub - Podcast Transcription App',
            port=8080,
            host='127.0.0.1',
            reload=False,
            show=True,
            favicon='🎙️'
        )
    except Exception as e:
        logger.error(f"Failed to start application: {e}")
        raise


if __name__ == '__main__':
    main()