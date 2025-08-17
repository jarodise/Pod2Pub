#!/usr/bin/env python3
"""
Pod2Pub UI Components
Reusable UI components for the NiceGUI interface
"""

from typing import Callable, Optional
from nicegui import ui


def create_header():
    """Create the application header"""
    with ui.row().classes('w-full items-center'):
        ui.label('🎙️ Pod2Pub').classes('text-h5 text-white font-bold')
        ui.space()
        ui.label('Podcast Transcription App').classes('text-subtitle1 text-white')


def create_sidebar(on_page_change: Callable[[str], None]):
    """Create the navigation sidebar"""
    with ui.column().classes('w-full p-4'):
        ui.label('Navigation').classes('text-h6 mb-4')
        
        # Navigation items
        nav_items = [
            ('dashboard', '📊', 'Dashboard'),
            ('feeds', '📡', 'RSS Feeds'),
            ('transcriptions', '📝', 'Transcriptions'),
            ('exports', '📤', 'Exports'),
            ('settings', '⚙️', 'Settings')
        ]
        
        for page_id, icon, label in nav_items:
            with ui.row().classes('w-full items-center mb-2'):
                ui.button(
                    f'{icon} {label}',
                    on_click=lambda p=page_id: on_page_change(p)
                ).props('flat color=primary').classes('w-full justify-start')


def create_main_content():
    """Create the main content area"""
    with ui.column().classes('w-full p-4'):
        ui.label('Welcome to Pod2Pub').classes('text-h4 mb-4')
        ui.label('Select an option from the sidebar to get started.').classes('text-body1')


def create_feed_card(feed_data: dict, on_edit: Optional[Callable] = None, on_delete: Optional[Callable] = None):
    """Create a podcast feed card"""
    with ui.card().classes('w-full p-4 mb-4'):
        with ui.row().classes('w-full items-start'):
            # Feed image
            if feed_data.get('image_url'):
                ui.image(feed_data['image_url']).classes('w-16 h-16 rounded')
            else:
                ui.avatar('🎙️').classes('w-16 h-16')
            
            # Feed info
            with ui.column().classes('flex-grow ml-4'):
                ui.label(feed_data['title']).classes('text-h6 font-bold')
                if feed_data.get('author'):
                    ui.label(f"by {feed_data['author']}").classes('text-subtitle2 text-grey-7')
                if feed_data.get('description'):
                    ui.label(feed_data['description'][:200] + '...' if len(feed_data['description']) > 200 else feed_data['description']).classes('text-body2 mt-2')
            
            # Actions
            with ui.column().classes('items-end'):
                if on_edit:
                    ui.button('Edit', on_click=lambda: on_edit(feed_data)).props('flat color=primary size=sm')
                if on_delete:
                    ui.button('Delete', on_click=lambda: on_delete(feed_data)).props('flat color=negative size=sm')


def create_episode_card(episode_data: dict, on_download: Optional[Callable] = None, on_transcribe: Optional[Callable] = None):
    """Create an episode card"""
    with ui.card().classes('w-full p-4 mb-4'):
        with ui.row().classes('w-full items-start'):
            # Episode info
            with ui.column().classes('flex-grow'):
                ui.label(episode_data['title']).classes('text-h6 font-bold')
                ui.label(f"From: {episode_data.get('feed_title', 'Unknown Feed')}").classes('text-subtitle2 text-grey-7')
                
                if episode_data.get('published_date'):
                    ui.label(f"Published: {episode_data['published_date']}").classes('text-body2 text-grey-6')
                
                if episode_data.get('duration'):
                    duration_mins = episode_data['duration'] // 60
                    ui.label(f"Duration: {duration_mins} minutes").classes('text-body2 text-grey-6')
                
                # Download status
                status = episode_data.get('download_status', 'pending')
                status_colors = {
                    'pending': 'orange',
                    'downloading': 'blue',
                    'completed': 'green',
                    'failed': 'red'
                }
                ui.chip(status.title(), color=status_colors.get(status, 'grey')).classes('mt-2')
            
            # Actions
            with ui.column().classes('items-end gap-2'):
                if on_download and status in ['pending', 'failed']:
                    ui.button('Download', on_click=lambda: on_download(episode_data)).props('color=primary size=sm')
                
                if on_transcribe and status == 'completed':
                    ui.button('Transcribe', on_click=lambda: on_transcribe(episode_data)).props('color=secondary size=sm')


def create_transcription_job_card(job_data: dict, on_view: Optional[Callable] = None, on_export: Optional[Callable] = None):
    """Create a transcription job card"""
    with ui.card().classes('w-full p-4 mb-4'):
        with ui.row().classes('w-full items-start'):
            # Job info
            with ui.column().classes('flex-grow'):
                ui.label(job_data.get('episode_title', 'Unknown Episode')).classes('text-h6 font-bold')
                ui.label(f"From: {job_data.get('feed_title', 'Unknown Feed')}").classes('text-subtitle2 text-grey-7')
                ui.label(f"Model: {job_data.get('model_used', 'Unknown')}").classes('text-body2 text-grey-6')
                
                if job_data.get('created_at'):
                    ui.label(f"Started: {job_data['created_at']}").classes('text-body2 text-grey-6')
                
                # Status and progress
                status = job_data.get('status', 'pending')
                progress = job_data.get('progress', 0.0)
                
                status_colors = {
                    'pending': 'orange',
                    'processing': 'blue',
                    'completed': 'green',
                    'failed': 'red'
                }
                
                with ui.row().classes('items-center gap-2 mt-2'):
                    ui.chip(status.title(), color=status_colors.get(status, 'grey'))
                    if status == 'processing':
                        ui.linear_progress(value=progress).classes('flex-grow')
                        ui.label(f'{progress:.1%}').classes('text-body2')
            
            # Actions
            with ui.column().classes('items-end gap-2'):
                if on_view and status == 'completed':
                    ui.button('View', on_click=lambda: on_view(job_data)).props('color=primary size=sm')
                
                if on_export and status == 'completed':
                    ui.button('Export', on_click=lambda: on_export(job_data)).props('color=secondary size=sm')


def create_progress_dialog(title: str, message: str, progress: float = 0.0):
    """Create a progress dialog"""
    with ui.dialog() as dialog:
        with ui.card().classes('p-6 min-w-96'):
            ui.label(title).classes('text-h6 mb-4')
            ui.label(message).classes('text-body1 mb-4')
            ui.linear_progress(value=progress).classes('w-full mb-4')
            ui.label(f'{progress:.1%}').classes('text-center')
    
    return dialog


def create_confirmation_dialog(title: str, message: str, on_confirm: Callable, on_cancel: Optional[Callable] = None):
    """Create a confirmation dialog"""
    with ui.dialog() as dialog:
        with ui.card().classes('p-6'):
            ui.label(title).classes('text-h6 mb-4')
            ui.label(message).classes('text-body1 mb-6')
            
            with ui.row().classes('w-full justify-end gap-2'):
                ui.button('Cancel', on_click=lambda: (on_cancel() if on_cancel else None, dialog.close())).props('flat')
                ui.button('Confirm', on_click=lambda: (on_confirm(), dialog.close())).props('color=primary')
    
    return dialog


def create_settings_section(title: str, description: Optional[str] = None):
    """Create a settings section"""
    with ui.card().classes('w-full p-4 mb-4'):
        ui.label(title).classes('text-h6 mb-2')
        if description:
            ui.label(description).classes('text-body2 text-grey-7 mb-4')
        
        # Return the card context for adding content
        return ui.column().classes('w-full gap-4')


def create_stats_card(title: str, value: str, icon: str = '📊', color: str = 'primary'):
    """Create a statistics card"""
    with ui.card().classes('p-4 text-center'):
        ui.label(icon).classes('text-4xl mb-2')
        ui.label(value).classes('text-h4 font-bold mb-1')
        ui.label(title).classes('text-subtitle2 text-grey-7')


def create_empty_state(title: str, message: str, action_text: Optional[str] = None, on_action: Optional[Callable] = None):
    """Create an empty state component"""
    with ui.column().classes('items-center text-center p-8'):
        ui.label('📭').classes('text-6xl mb-4 text-grey-5')
        ui.label(title).classes('text-h5 mb-2')
        ui.label(message).classes('text-body1 text-grey-7 mb-4')
        
        if action_text and on_action:
            ui.button(action_text, on_click=on_action).props('color=primary')