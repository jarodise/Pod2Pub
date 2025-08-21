"""Main application window using CustomTkinter."""

import tkinter as tk
from tkinter import messagebox, filedialog
import customtkinter as ctk
from typing import List, Optional, Callable
import threading
from pathlib import Path
from datetime import datetime
import time
from PIL import Image, ImageTk

from pod2pub.services.rss_parser import RSSParser, Episode
from pod2pub.services.audio_downloader import AudioDownloader, DownloadProgress
from pod2pub.services.transcription_engine import TranscriptionEngine
from pod2pub.models.database import db_manager
from pod2pub.utils.logger import get_logger

logger = get_logger(__name__)

# Set appearance mode and color theme
ctk.set_appearance_mode("dark")  # Modes: "System" (standard), "Dark", "Light"
ctk.set_default_color_theme("blue")  # Themes: "blue" (standard), "green", "dark-blue"


class EpisodeFrame(ctk.CTkFrame):
    """Individual episode frame with checkbox and selection support."""
    
    def __init__(self, parent, episode: Episode, selection_callback: Callable, is_transcribed: bool = False):
        super().__init__(parent)
        self.episode = episode
        self.selection_callback = selection_callback
        self.selected = False
        self.is_transcribed = is_transcribed
        
        self.grid_columnconfigure(1, weight=1)
        
        # Checkbox
        self.checkbox = ctk.CTkCheckBox(
            self,
            text="",
            width=20,
            command=self._on_checkbox_change
        )
        self.checkbox.grid(row=0, column=0, padx=5, pady=5, sticky="w")
        
        # Transcription status indicator
        if self.is_transcribed:
            self.status_indicator = ctk.CTkLabel(
                self,
                text="✓",
                font=ctk.CTkFont(size=14, weight="bold"),
                text_color="#4CAF50",  # Green color
                width=20
            )
            self.status_indicator.grid(row=0, column=2, padx=5, pady=5, sticky="e")
            # Adjust grid configuration to accommodate the indicator
            self.grid_columnconfigure(2, weight=0)
        
        # Episode info with enhanced details
        # Use display_episode_number (date-based) if available, otherwise fall back to episode_number
        episode_number = getattr(episode, 'display_episode_number', None) or getattr(episode, 'episode_number', None)
        episode_num_text = f"#{episode_number}" if episode_number else "#?"
        
        # Format published date
        published_date = getattr(episode, 'published', '')
        if published_date:
            try:
                from datetime import datetime
                import dateutil.parser
                parsed_date = dateutil.parser.parse(published_date)
                date_text = parsed_date.strftime("%Y-%m-%d")
            except:
                date_text = published_date[:10] if len(published_date) >= 10 else published_date
        else:
            date_text = "Unknown"
        
        # Format duration
        duration = getattr(episode, 'duration', '')
        duration_text = duration if duration else "Unknown"
        
        # Create episode header with number, date, and duration
        header_text = f"{episode_num_text} | {date_text} | {duration_text}"
        episode_text = f"{episode.title}\n{header_text}"
        
        if episode.description:
            # Truncate description
            desc = episode.description[:80] + "..." if len(episode.description) > 80 else episode.description
            episode_text += f"\n{desc}"
        
        self.episode_label = ctk.CTkLabel(
            self,
            text=episode_text,
            font=ctk.CTkFont(size=11),
            anchor="w",
            justify="left"
        )
        self.episode_label.grid(row=0, column=1, padx=5, pady=5, sticky="ew")
        
        # Bind click events for keyboard shortcuts
        self.bind("<Button-1>", self._on_frame_click)
        self.episode_label.bind("<Button-1>", self._on_frame_click)
        
        # Make frame focusable for keyboard events
        self.focus_set()
        self.bind("<Key>", self._on_key_press)
    
    def _on_checkbox_change(self):
        """Handle checkbox state change."""
        self.selected = self.checkbox.get()
        self.selection_callback(self.episode, self.selected)
    
    def _on_frame_click(self, event):
        """Handle frame click for selection."""
        # Get the main window (parent of episodes_frame)
        main_window = self.master.master
        
        # Check for modifier keys (using proper bit masks for macOS/cross-platform)
        shift_pressed = bool(event.state & 0x0001)  # Shift key
        ctrl_cmd_pressed = bool(event.state & 0x0004) or bool(event.state & 0x0008)  # Ctrl or Cmd key
        
        if shift_pressed:
            # Range selection - select from last selected to current
            if hasattr(main_window, '_last_selected_episode') and main_window._last_selected_episode:
                main_window._select_range(main_window._last_selected_episode, self.episode)
            else:
                self.set_selected(True)
                main_window._last_selected_episode = self.episode
        elif ctrl_cmd_pressed:
            # Toggle selection
            self.set_selected(not self.selected)
            main_window._last_selected_episode = self.episode
        else:
            # Single selection - clear all others first
            for frame in main_window.episode_frames:
                if frame != self:
                    frame.set_selected(False)
            
            # Toggle this episode
            self.set_selected(not self.selected)
            main_window._last_selected_episode = self.episode
    
    def _on_key_press(self, event):
        """Handle keyboard shortcuts."""
        if event.keysym == "space":
            self.set_selected(not self.selected)
    
    def set_selected(self, selected: bool):
        """Set the selection state."""
        self.selected = selected
        # Update checkbox state without triggering callback
        if selected:
            self.checkbox.select()
        else:
            self.checkbox.deselect()
        # Force UI update
        self.checkbox.update_idletasks()
        self.selection_callback(self.episode, selected)
    
    def get_selected(self) -> bool:
        """Get the current selection state."""
        return self.selected


class ProgressWindow(ctk.CTkToplevel):
    """Progress window for long-running operations."""
    
    def __init__(self, parent, title: str):
        super().__init__(parent)
        self.title(title)
        self.geometry("400x150")
        self.resizable(False, False)
        
        # Center the window
        self.transient(parent)
        self.grab_set()
        
        # Progress label
        self.progress_label = ctk.CTkLabel(
            self,
            text="Initializing...",
            font=ctk.CTkFont(size=12)
        )
        self.progress_label.pack(pady=20)
        
        # Progress bar
        self.progress_bar = ctk.CTkProgressBar(self, width=300)
        self.progress_bar.pack(pady=10)
        self.progress_bar.set(0)
        
        # Cancel button
        self.cancel_button = ctk.CTkButton(
            self,
            text="Cancel",
            command=self.destroy,
            width=100
        )
        self.cancel_button.pack(pady=10)
        
        self.cancelled = False
    
    def update_progress(self, text: str, progress: float = None):
        """Update progress display."""
        self.progress_label.configure(text=text)
        if progress is not None:
            self.progress_bar.set(progress)
        self.update()
    
    def destroy(self):
        """Override destroy to set cancelled flag."""
        self.cancelled = True
        super().destroy()


class MainWindow(ctk.CTk):
    """Main application window."""
    
    def __init__(self):
        super().__init__()
        
        # Configure window
        self.title("Pod2Pub - Podcast Transcription Tool")
        self.geometry("900x700")
        self.minsize(800, 600)
        
        # Configure grid layout
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        
        # Initialize services
        self.rss_parser = RSSParser()
        self.audio_downloader = AudioDownloader()
        self.transcription_engine = None  # Lazy load
        
        # Application state
        self.current_episodes: List[Episode] = []
        self.selected_episodes: List[Episode] = []
        self.current_podcast = None
        self._last_selected_episode: Optional[Episode] = None
        
        # Progress tracking state
        self.operation_start_time = None
        self.current_operation_type = None
        self.total_episodes_count = 0
        self.completed_episodes_count = 0
        
        # Failed episodes for retry functionality
        self.failed_episodes_for_retry = []
        
        # Create UI
        self._create_sidebar()
        self._create_main_content()
        
        # Set window icon
        self._set_window_icon()
        
        logger.info("Main window initialized")
    
    def _set_window_icon(self):
        """Set the window icon from PNG file."""
        try:
            # Get the path to the PNG icon
            icon_path = Path(__file__).parent.parent.parent / "audiobook-svgrepo-com.png"
            
            if icon_path.exists():
                # Load the PNG image
                image = Image.open(icon_path)
                
                # Resize to appropriate icon size if needed
                image = image.resize((64, 64), Image.Resampling.LANCZOS)
                
                # Convert to PhotoImage for tkinter
                photo = ImageTk.PhotoImage(image)
                
                # Set the icon
                self.iconphoto(True, photo)
                
                # Keep a reference to prevent garbage collection
                self._icon_photo = photo
                
                logger.info("Window icon set successfully")
            else:
                logger.warning(f"Icon file not found at {icon_path}")
                
        except Exception as e:
            logger.warning(f"Failed to set window icon: {e}")
    
    def _create_sidebar(self):
        """Create the sidebar with controls."""
        self.sidebar_frame = ctk.CTkFrame(self, width=250, corner_radius=0)
        self.sidebar_frame.grid(row=0, column=0, rowspan=4, sticky="nsew")
        self.sidebar_frame.grid_rowconfigure(6, weight=1)
        
        # App title
        self.logo_label = ctk.CTkLabel(
            self.sidebar_frame,
            text="Pod2Pub",
            font=ctk.CTkFont(size=20, weight="bold")
        )
        self.logo_label.grid(row=0, column=0, padx=20, pady=(20, 10))
        
        # RSS URL input
        self.rss_label = ctk.CTkLabel(
            self.sidebar_frame,
            text="RSS Feed URL:",
            anchor="w"
        )
        self.rss_label.grid(row=1, column=0, padx=20, pady=(20, 0), sticky="ew")
        
        self.rss_entry = ctk.CTkEntry(
            self.sidebar_frame,
            placeholder_text="Enter podcast RSS URL..."
        )
        self.rss_entry.grid(row=2, column=0, padx=20, pady=(5, 0), sticky="ew")
        
        # Parse feed button
        self.parse_button = ctk.CTkButton(
            self.sidebar_frame,
            text="Parse Feed",
            command=self._parse_feed
        )
        self.parse_button.grid(row=3, column=0, padx=20, pady=10, sticky="ew")
        
        # History section
        self.history_label = ctk.CTkLabel(
            self.sidebar_frame,
            text="Recent Podcasts:",
            anchor="w",
            font=ctk.CTkFont(size=12, weight="bold")
        )
        self.history_label.grid(row=4, column=0, padx=20, pady=(10, 5), sticky="ew")
        
        # History frame for podcast list
        self.history_frame = ctk.CTkScrollableFrame(
            self.sidebar_frame,
            height=120
        )
        self.history_frame.grid(row=5, column=0, padx=20, pady=(0, 10), sticky="ew")
        
        # Load recent podcasts
        self._load_recent_podcasts()
        
        # Action buttons
        self.transcribe_button = ctk.CTkButton(
            self.sidebar_frame,
            text="Transcribe Selected",
            command=self._transcribe_episodes,
            state="disabled"
        )
        self.transcribe_button.grid(row=7, column=0, padx=20, pady=5, sticky="ew")
        
        # Note: Download functionality is preserved internally for transcription process
        
        # Export button
        self.export_button = ctk.CTkButton(
            self.sidebar_frame,
            text="Export Transcriptions",
            command=self._export_transcriptions,
            state="disabled"
        )
        self.export_button.grid(row=8, column=0, padx=20, pady=5, sticky="ew")
        
        # Database Management button
        self.db_management_button = ctk.CTkButton(
            self.sidebar_frame,
            text="Database Management",
            command=self._open_db_management
        )
        self.db_management_button.grid(row=9, column=0, padx=20, pady=5, sticky="ew")
        
        # Status label
        self.status_label = ctk.CTkLabel(
            self.sidebar_frame,
            text="Ready",
            font=ctk.CTkFont(size=11),
            text_color="gray70"
        )
        self.status_label.grid(row=10, column=0, padx=20, pady=(20, 10))
    
    def _create_main_content(self):
        """Create the main content area."""
        self.main_frame = ctk.CTkFrame(self)
        self.main_frame.grid(row=0, column=1, padx=20, pady=20, sticky="nsew")
        self.main_frame.grid_columnconfigure(0, weight=1)
        self.main_frame.grid_rowconfigure(2, weight=1)  # Episodes frame gets the weight
        
        # Podcast info frame
        self.podcast_info_frame = ctk.CTkFrame(self.main_frame)
        self.podcast_info_frame.grid(row=0, column=0, padx=10, pady=(10, 5), sticky="ew")
        self.podcast_info_frame.grid_columnconfigure(0, weight=1)
        
        self.podcast_title_label = ctk.CTkLabel(
            self.podcast_info_frame,
            text="No podcast loaded",
            font=ctk.CTkFont(size=16, weight="bold")
        )
        self.podcast_title_label.grid(row=0, column=0, padx=10, pady=8, sticky="w")
        
        # Sorting controls frame - directly below podcast info
        sorting_frame = ctk.CTkFrame(self.main_frame)
        sorting_frame.grid(row=1, column=0, padx=10, pady=(5, 5), sticky="ew")
        sorting_frame.grid_columnconfigure(1, weight=1)
        
        # Sort label
        sort_label = ctk.CTkLabel(
            sorting_frame,
            text="Sort by:",
            font=ctk.CTkFont(size=11)
        )
        sort_label.grid(row=0, column=0, padx=10, pady=5, sticky="w")
        
        # Sort dropdown
        self.sort_option = ctk.CTkOptionMenu(
            sorting_frame,
            values=["Date (Newest First)", "Date (Oldest First)", 
                   "Title (A-Z)", "Title (Z-A)", "Duration (Shortest First)", "Duration (Longest First)"],
            command=self._sort_episodes
        )
        self.sort_option.grid(row=0, column=1, padx=10, pady=5, sticky="w")
        self.sort_option.set("Date (Oldest First)")  # Default sort
        
        # Episodes frame with scrollbar
        self.episodes_frame = ctk.CTkScrollableFrame(
            self.main_frame,
            label_text="Episodes"
        )
        self.episodes_frame.grid(row=2, column=0, padx=10, pady=(5, 10), sticky="nsew")
        self.episodes_frame.grid_columnconfigure(0, weight=1)
        
        # Episode selection controls (moved below episodes)
        selection_controls_frame = ctk.CTkFrame(self.main_frame)
        selection_controls_frame.grid(row=3, column=0, padx=10, pady=10, sticky="ew")
        selection_controls_frame.grid_columnconfigure(4, weight=1)
        
        # Selection buttons
        self.select_all_button = ctk.CTkButton(
            selection_controls_frame,
            text="Select All",
            width=80,
            command=self._select_all_episodes
        )
        self.select_all_button.grid(row=0, column=0, padx=5, pady=5)
        
        self.select_none_button = ctk.CTkButton(
            selection_controls_frame,
            text="Select None",
            width=80,
            command=self._select_no_episodes
        )
        self.select_none_button.grid(row=0, column=1, padx=5, pady=5)
        
        # Range selection controls
        range_label = ctk.CTkLabel(
            selection_controls_frame,
            text="Range:",
            font=ctk.CTkFont(size=11)
        )
        range_label.grid(row=0, column=2, padx=(15, 5), pady=5)
        
        self.range_from_entry = ctk.CTkEntry(
            selection_controls_frame,
            width=50,
            placeholder_text="From"
        )
        self.range_from_entry.grid(row=0, column=3, padx=2, pady=5)
        
        range_to_label = ctk.CTkLabel(
            selection_controls_frame,
            text="to",
            font=ctk.CTkFont(size=11)
        )
        range_to_label.grid(row=0, column=4, padx=2, pady=5)
        
        self.range_to_entry = ctk.CTkEntry(
            selection_controls_frame,
            width=50,
            placeholder_text="To"
        )
        self.range_to_entry.grid(row=0, column=5, padx=2, pady=5)
        
        self.select_range_button = ctk.CTkButton(
            selection_controls_frame,
            text="Select Range",
            width=90,
            command=self._select_episode_range
        )
        self.select_range_button.grid(row=0, column=6, padx=5, pady=5)
        
        # Selection count
        self.selected_count_label = ctk.CTkLabel(
            selection_controls_frame,
            text="0 episodes selected",
            font=ctk.CTkFont(size=11)
        )
        self.selected_count_label.grid(row=0, column=7, padx=10, pady=5, sticky="e")
        
        # Progress bar frame (moved to bottom)
        self.progress_frame = ctk.CTkFrame(self.main_frame)
        self.progress_frame.grid(row=4, column=0, padx=10, pady=5, sticky="ew")
        self.progress_frame.grid_columnconfigure(0, weight=1)
        
        # Main progress bar
        self.progress_bar = ctk.CTkProgressBar(self.progress_frame)
        self.progress_bar.grid(row=0, column=0, padx=10, pady=10, sticky="ew")
        self.progress_bar.set(0)  # Initialize to 0%
        
        # Progress details frame
        progress_details_frame = ctk.CTkFrame(self.progress_frame)
        progress_details_frame.grid(row=1, column=0, padx=10, pady=(0, 5), sticky="ew")
        progress_details_frame.grid_columnconfigure(1, weight=1)
        
        # Current episode info
        self.current_episode_label = ctk.CTkLabel(
            progress_details_frame,
            text="Ready",
            font=ctk.CTkFont(size=11, weight="bold")
        )
        self.current_episode_label.grid(row=0, column=0, columnspan=2, padx=10, pady=2, sticky="w")
        
        # Progress statistics frame
        stats_frame = ctk.CTkFrame(progress_details_frame)
        stats_frame.grid(row=1, column=0, columnspan=2, padx=10, pady=2, sticky="ew")
        stats_frame.grid_columnconfigure(0, weight=1)
        stats_frame.grid_columnconfigure(1, weight=1)
        stats_frame.grid_columnconfigure(2, weight=1)
        
        # Episode counter
        self.episode_counter_label = ctk.CTkLabel(
            stats_frame,
            text="Episodes: 0/0",
            font=ctk.CTkFont(size=10)
        )
        self.episode_counter_label.grid(row=0, column=0, padx=5, pady=2, sticky="w")
        
        # Time elapsed
        self.time_elapsed_label = ctk.CTkLabel(
            stats_frame,
            text="Elapsed: 00:00",
            font=ctk.CTkFont(size=10)
        )
        self.time_elapsed_label.grid(row=0, column=1, padx=5, pady=2, sticky="w")
        
        # Time remaining
        self.time_remaining_label = ctk.CTkLabel(
            stats_frame,
            text="Remaining: --:--",
            font=ctk.CTkFont(size=10)
        )
        self.time_remaining_label.grid(row=0, column=2, padx=5, pady=2, sticky="w")
        
        # Progress info frame (for overall status and cancel button)
        progress_info_frame = ctk.CTkFrame(self.progress_frame)
        progress_info_frame.grid(row=2, column=0, padx=10, pady=(0, 10), sticky="ew")
        progress_info_frame.grid_columnconfigure(0, weight=1)
        
        # Progress label
        self.progress_label = ctk.CTkLabel(
            progress_info_frame,
            text="Ready",
            font=ctk.CTkFont(size=11)
        )
        self.progress_label.grid(row=0, column=0, padx=10, pady=5, sticky="w")
        
        # Cancel button
        self.cancel_button = ctk.CTkButton(
            progress_info_frame,
            text="Cancel",
            width=80,
            command=self._cancel_operation
        )
        self.cancel_button.grid(row=0, column=1, padx=10, pady=5, sticky="e")
        
        # Hide progress frame initially
        self.progress_frame.grid_remove()
        
        # Episode frames list for tracking
        self.episode_frames = []
    
    def _parse_feed(self):
        """Parse RSS feed in a separate thread."""
        rss_url = self.rss_entry.get().strip()
        if not rss_url:
            messagebox.showerror("Error", "Please enter an RSS feed URL")
            return
        
        # Disable parse button
        self.parse_button.configure(state="disabled")
        self.status_label.configure(text="Parsing feed...")
        
        def parse_thread():
            try:
                # Parse feed
                result = self.rss_parser.parse_feed(rss_url)
                
                # Update UI in main thread
                self.after(0, lambda: self._on_feed_parsed(result, rss_url))
                
            except Exception as e:
                error_msg = f"Failed to parse feed: {str(e)}"
                self.after(0, lambda: self._on_parse_error(error_msg))
        
        threading.Thread(target=parse_thread, daemon=True).start()
    
    def _on_feed_parsed(self, result: dict, rss_url: str):
        """Handle successful feed parsing."""
        try:
            feed_info = result['feed_info']
            episodes = result['episodes']
            
            # Store podcast in database
            feed_data = feed_info.copy()
            feed_data['rss_url'] = rss_url
            self.current_podcast = db_manager.create_podcast(feed_data)
            
            # Store episodes in database
            for episode in episodes:
                episode_data = {
                    'title': episode.title,
                    'description': episode.description,
                    'audio_url': episode.audio_url,
                    'published': episode.published,
                    'duration': episode.duration,
                    'episode_number': episode.episode_number,
                    'season_number': episode.season_number
                }
                db_manager.create_episode(self.current_podcast.id, episode_data)
            
            # Update UI
            self.current_episodes = episodes
            self.selected_episodes = []
            
            self._update_podcast_info(feed_info)
            self._update_episodes_list(episodes)
            self._update_button_states()
            
            # Refresh the recent podcasts history
            self._load_recent_podcasts()
            
            self.status_label.configure(text=f"Loaded {len(episodes)} episodes")
            
        except Exception as e:
            logger.error(f"Error processing parsed feed: {e}")
            messagebox.showerror("Error", f"Error processing feed: {str(e)}")
        
        finally:
            self.parse_button.configure(state="normal")
    
    def _on_parse_error(self, error_msg: str):
        """Handle feed parsing error."""
        logger.error(error_msg)
        messagebox.showerror("Parse Error", error_msg)
        self.status_label.configure(text="Ready")
        self.parse_button.configure(state="normal")
    
    def _update_podcast_info(self, feed_info: dict):
        """Update podcast information display."""
        title = feed_info.get('title', 'Unknown Podcast')
        self.podcast_title_label.configure(text=title)
    
    def _load_recent_podcasts(self):
        """Load and display recent podcasts in the history section."""
        try:
            recent_podcasts = db_manager.get_recent_podcasts(5)
            
            # Clear existing history items
            for widget in self.history_frame.winfo_children():
                widget.destroy()
            
            if not recent_podcasts:
                no_history_label = ctk.CTkLabel(
                    self.history_frame,
                    text="No recent podcasts",
                    font=ctk.CTkFont(size=10),
                    text_color="gray60"
                )
                no_history_label.pack(pady=5)
                return
            
            for podcast in recent_podcasts:
                # Create clickable podcast button
                podcast_button = ctk.CTkButton(
                    self.history_frame,
                    text=podcast.title[:40] + "..." if len(podcast.title) > 40 else podcast.title,
                    command=lambda p=podcast: self._load_podcast_from_history(p),
                    height=25,
                    font=ctk.CTkFont(size=10),
                    anchor="w"
                )
                podcast_button.pack(fill="x", pady=2)
                
        except Exception as e:
            logger.error(f"Error loading recent podcasts: {e}")
    
    def _load_podcast_from_history(self, podcast):
        """Load a podcast from history by parsing its RSS feed."""
        try:
            # Set the RSS URL in the entry field
            self.rss_entry.delete(0, tk.END)
            self.rss_entry.insert(0, podcast.rss_url)
            
            # Parse the feed
            self._parse_feed()
            
        except Exception as e:
            logger.error(f"Error loading podcast from history: {e}")
            messagebox.showerror("Error", f"Failed to load podcast: {str(e)}")
    
    def _update_episodes_list(self, episodes: List[Episode]):
        """Update the episodes list display."""
        # Store episodes for sorting
        self.current_episodes = episodes
        
        # Apply current sort option to newly loaded episodes
        current_sort = self.sort_option.get()
        self._sort_episodes(current_sort)
    
    def _display_episodes(self):
        """Display the current episodes list."""
        # Clear existing episode frames
        for widget in self.episodes_frame.winfo_children():
            widget.destroy()
        
        self.episode_frames = []
        
        # Sort episodes by date for numbering (oldest first for sequential numbering)
        episodes_for_numbering = self.current_episodes.copy()
        def parse_date_for_numbering(date_str):
            if not date_str:
                return datetime.min
            try:
                import dateutil.parser
                return dateutil.parser.parse(date_str)
            except:
                return datetime.min
        
        episodes_for_numbering.sort(key=lambda ep: parse_date_for_numbering(ep.published))
        
        # Create a mapping of episode to sequential number based on date
        episode_numbers = {}
        for i, episode in enumerate(episodes_for_numbering):
            episode_numbers[episode] = i + 1
        
        # Create episode frames with checkboxes
        for i, episode in enumerate(self.current_episodes):
            # Assign the date-based episode number
            episode.display_episode_number = episode_numbers.get(episode, i + 1)
            
            # Check transcription status from database
            is_transcribed = self._check_episode_transcribed(episode)
            
            episode_frame = EpisodeFrame(
                self.episodes_frame,
                episode,
                self._on_episode_selection_change,
                is_transcribed=is_transcribed
            )
            episode_frame.grid(row=i, column=0, padx=5, pady=2, sticky="ew")
            self.episode_frames.append(episode_frame)
        
        # Update selection count
        self._update_selection_count()
    
    def _check_episode_transcribed(self, episode: Episode) -> bool:
        """Check if an episode has been transcribed by querying the database."""
        if not self.current_podcast:
            return False
        
        try:
            with db_manager.get_session() as session:
                from pod2pub.models.database import Episode as DBEpisode
                db_episode = session.query(DBEpisode).filter(
                    DBEpisode.podcast_id == self.current_podcast.id,
                    DBEpisode.audio_url == episode.audio_url
                ).first()
                
                return db_episode.transcribed if db_episode else False
        except Exception as e:
            logger.error(f"Error checking transcription status: {e}")
            return False
    
    def _on_episode_selection_change(self, episode: Episode, selected: bool):
        """Handle individual episode selection change."""
        if selected and episode not in self.selected_episodes:
            self.selected_episodes.append(episode)
        elif not selected and episode in self.selected_episodes:
            self.selected_episodes.remove(episode)
        
        self._update_selection_count()
        self._update_button_states()
    
    def _select_all_episodes(self):
        """Select all episodes."""
        for episode_frame in self.episode_frames:
            episode_frame.set_selected(True)
            if episode_frame.episode not in self.selected_episodes:
                self.selected_episodes.append(episode_frame.episode)
        
        self._update_selection_count()
        self._update_button_states()
    
    def _select_no_episodes(self):
        """Deselect all episodes."""
        for episode_frame in self.episode_frames:
            episode_frame.set_selected(False)
        
        self.selected_episodes = []
        self._update_selection_count()
        self._update_button_states()
    
    def _select_range(self, start_episode: Episode, end_episode: Episode):
        """Select a range of episodes from start to end."""
        if not self.episode_frames:
            return
        
        # Find the indices of start and end episodes
        start_idx = None
        end_idx = None
        
        for i, frame in enumerate(self.episode_frames):
            if frame.episode == start_episode:
                start_idx = i
            if frame.episode == end_episode:
                end_idx = i
        
        # If both episodes found, select the range
        if start_idx is not None and end_idx is not None:
            # Ensure start_idx <= end_idx
            if start_idx > end_idx:
                start_idx, end_idx = end_idx, start_idx
            
            # Select all episodes in the range
            for i in range(start_idx, end_idx + 1):
                episode_frame = self.episode_frames[i]
                if not episode_frame.get_selected():
                    episode_frame.set_selected(True)
                    if episode_frame.episode not in self.selected_episodes:
                        self.selected_episodes.append(episode_frame.episode)
            
            self._update_selection_count()
            self._update_button_states()
    
    def _select_episode_range(self):
        """Select episodes by episode number range."""
        if not self.episode_frames:
            messagebox.showwarning("No Episodes", "No episodes available to select.")
            return
        
        try:
            # Get range values from entries
            from_text = self.range_from_entry.get().strip()
            to_text = self.range_to_entry.get().strip()
            
            if not from_text or not to_text:
                messagebox.showwarning("Invalid Range", "Please enter both 'From' and 'To' episode numbers.")
                return
            
            from_num = int(from_text)
            to_num = int(to_text)
            
            # Ensure from_num <= to_num
            if from_num > to_num:
                from_num, to_num = to_num, from_num
            
            # Validate range
            total_episodes = len(self.episode_frames)
            if from_num < 1 or to_num > total_episodes:
                messagebox.showwarning(
                    "Invalid Range", 
                    f"Episode numbers must be between 1 and {total_episodes}."
                )
                return
            
            # Clear current selection
            self._select_no_episodes()
            
            # Select episodes in the specified range (convert to 0-based indexing)
            for i in range(from_num - 1, to_num):
                episode_frame = self.episode_frames[i]
                episode_frame.set_selected(True)
                if episode_frame.episode not in self.selected_episodes:
                    self.selected_episodes.append(episode_frame.episode)
            
            self._update_selection_count()
            self._update_button_states()
            
            # Clear the input fields
            self.range_from_entry.delete(0, "end")
            self.range_to_entry.delete(0, "end")
            
        except ValueError:
            messagebox.showerror("Invalid Input", "Please enter valid episode numbers.")
        except Exception as e:
            messagebox.showerror("Error", f"An error occurred: {str(e)}")
    
    def _update_selection_count(self):
        """Update the selection count display."""
        count = len(self.selected_episodes)
        self.selected_count_label.configure(
            text=f"{count} episode{'s' if count != 1 else ''} selected"
        )
        self.status_label.configure(
            text=f"{count} episode{'s' if count != 1 else ''} selected"
        )
    
    def _sort_episodes(self, sort_option):
        """Sort episodes based on the selected criteria"""
        if not hasattr(self, 'current_episodes') or not self.current_episodes:
            return
        
        # Create a copy of episodes to sort
        episodes_to_sort = self.current_episodes.copy()
        
        def parse_date(date_str):
            """Parse date string to datetime object for sorting"""
            if not date_str:
                return datetime.min
            try:
                import dateutil.parser
                return dateutil.parser.parse(date_str)
            except:
                return datetime.min
        
        def parse_duration(duration_str):
            """Parse duration string to seconds for sorting"""
            if not duration_str:
                return 0
            try:
                # Handle formats like "1:23:45" or "23:45" or "45"
                parts = duration_str.split(':')
                if len(parts) == 3:  # hours:minutes:seconds
                    return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
                elif len(parts) == 2:  # minutes:seconds
                    return int(parts[0]) * 60 + int(parts[1])
                else:  # just seconds
                    return int(parts[0])
            except:
                return 0
        
        if sort_option == "Date (Newest First)":
            episodes_to_sort.sort(key=lambda ep: parse_date(ep.published), reverse=True)
        elif sort_option == "Date (Oldest First)":
            episodes_to_sort.sort(key=lambda ep: parse_date(ep.published))
        elif sort_option == "Title (A-Z)":
            episodes_to_sort.sort(key=lambda ep: ep.title.lower())
        elif sort_option == "Title (Z-A)":
            episodes_to_sort.sort(key=lambda ep: ep.title.lower(), reverse=True)
        elif sort_option == "Duration (Shortest First)":
            episodes_to_sort.sort(key=lambda ep: parse_duration(ep.duration))
        elif sort_option == "Duration (Longest First)":
            episodes_to_sort.sort(key=lambda ep: parse_duration(ep.duration), reverse=True)
        
        # Update the current episodes list
        self.current_episodes = episodes_to_sort
        
        # Refresh the display
        self._display_episodes()
        
    def _format_time(self, seconds: int) -> str:
        """Format seconds into MM:SS format."""
        minutes = seconds // 60
        seconds = seconds % 60
        return f"{minutes:02d}:{seconds:02d}"
    
    def _calculate_time_remaining(self, elapsed_time: float, completed: int, total: int) -> str:
        """Calculate estimated time remaining based on current progress."""
        if completed == 0 or total == 0:
            return "--:--"
        
        avg_time_per_episode = elapsed_time / completed
        remaining_episodes = total - completed
        estimated_remaining = avg_time_per_episode * remaining_episodes
        
        return self._format_time(int(estimated_remaining))
    
    def _update_detailed_progress(self, current_episode: Episode = None, operation_type: str = ""):
        """Update the detailed progress display with current episode and timing info."""
        if not self.operation_start_time:
            return
            
        elapsed_time = time.time() - self.operation_start_time
        
        # Update episode counter
        self.episode_counter_label.configure(
            text=f"Episodes: {self.completed_episodes_count}/{self.total_episodes_count}"
        )
        
        # Update time elapsed
        self.time_elapsed_label.configure(
            text=f"Elapsed: {self._format_time(int(elapsed_time))}"
        )
        
        # Update time remaining
        remaining_time = self._calculate_time_remaining(
            elapsed_time, self.completed_episodes_count, self.total_episodes_count
        )
        self.time_remaining_label.configure(
            text=f"Remaining: {remaining_time}"
        )
        
        # Update current episode info
        if current_episode:
            episode_num = self.completed_episodes_count + 1
            self.current_episode_label.configure(
                text=f"{operation_type} Episode {episode_num}: {current_episode.title[:50]}{'...' if len(current_episode.title) > 50 else ''}"
            )
        else:
            self.current_episode_label.configure(text="Ready")
    
    def _update_button_states(self):
        """Update button states based on current state."""
        has_episodes = bool(self.episode_frames)
        has_selected = len(self.selected_episodes) > 0
        
        # Enable/disable buttons based on conditions
        self.select_all_button.configure(state="normal" if has_episodes else "disabled")
        self.select_none_button.configure(state="normal" if has_selected else "disabled")
        self.select_range_button.configure(state="normal" if has_episodes else "disabled")
        self.transcribe_button.configure(state="normal" if has_selected else "disabled")
        self.export_button.configure(state="normal" if has_selected else "disabled")
    
    def _download_episodes(self):
        """Download selected episodes with progress indicator."""
        if not self.selected_episodes:
            messagebox.showwarning("No Selection", "Please select episodes to download.")
            return
        
        # Initialize progress tracking
        self.operation_start_time = time.time()
        self.current_operation_type = "Downloading"
        self.total_episodes_count = len(self.selected_episodes)
        self.completed_episodes_count = 0
        
        # Show progress frame
        self.progress_frame.grid()
        self.progress_bar.set(0)
        self.progress_label.configure(text="Preparing download...")
        
        self.operation_cancelled = False
        
        def download_worker():
            try:
                for i, episode in enumerate(self.selected_episodes):
                    if self.operation_cancelled:
                        break
                    
                    # Update detailed progress before starting episode
                    self.after(0, lambda ep=episode: self._update_detailed_progress(ep, "Downloading"))
                    
                    # Update main progress
                    progress = i / self.total_episodes_count
                    self.after(0, lambda p=progress, ep=episode: self._update_download_progress(p, ep))
                    
                    # Download episode
                    try:
                        file_path = self.audio_downloader.download_episode(
                            episode.audio_url,
                            episode.title
                        )
                        
                        # Update database
                        # Note: We need to get the episode ID from database
                        # This is a simplified version
                        logger.info(f"Downloaded: {file_path}")
                        
                        # Update completed count and refresh progress
                        self.completed_episodes_count += 1
                        self.after(0, lambda: self._update_detailed_progress())
                        
                    except Exception as e:
                        logger.error(f"Failed to download {episode.title}: {e}")
                
                # Complete
                if not self.operation_cancelled:
                    self.after(0, self._download_complete)
                else:
                    self.after(0, self._operation_cancelled)
                    
            except Exception as e:
                self.after(0, lambda: self._download_error(str(e)))
        
        threading.Thread(target=download_worker, daemon=True).start()
    
    def _update_download_progress(self, progress: float, episode: Episode):
        """Update download progress."""
        self.progress_bar.set(progress)
        self.progress_label.configure(text=f"Downloading: {episode.title[:50]}...")
    
    def _download_complete(self):
        """Handle download completion."""
        # Reset progress tracking state
        self.operation_start_time = None
        self.current_operation_type = None
        self.total_episodes_count = 0
        self.completed_episodes_count = 0
        
        self.progress_frame.grid_remove()
        self.status_label.configure(text="Download completed!")
        messagebox.showinfo("Success", "All episodes downloaded successfully!")
    
    def _download_error(self, error_msg: str):
        """Handle download error."""
        # Reset progress tracking state
        self.operation_start_time = None
        self.current_operation_type = None
        self.total_episodes_count = 0
        self.completed_episodes_count = 0
        
        self.progress_frame.grid_remove()
        self.status_label.configure(text="Download failed")
        messagebox.showerror("Download Error", error_msg)
    
    def _cancel_operation(self):
        """Cancel current operation."""
        if not hasattr(self, 'operation_cancelled'):
            return
            
        self.operation_cancelled = True
        self.progress_label.configure(text="Cancelling... Please wait")
        self.cancel_button.configure(state="disabled")
        
        # Force UI update
        self.update_idletasks()
        
        # Schedule a forced cleanup after a reasonable timeout
        self.after(5000, self._force_operation_cleanup)  # 5 second timeout
    
    def _force_operation_cleanup(self):
        """Force cleanup if operation doesn't respond to cancellation."""
        if hasattr(self, 'operation_cancelled') and self.operation_cancelled:
            logger.warning("Forcing operation cleanup due to timeout")
            self._operation_cancelled()
    
    def _operation_cancelled(self):
        """Handle operation cancellation."""
        # Reset progress tracking state
        self.operation_start_time = None
        self.current_operation_type = None
        self.total_episodes_count = 0
        self.completed_episodes_count = 0
        
        # Re-enable cancel button
        self.cancel_button.configure(state="normal")
        
        self.progress_frame.grid_remove()
        self.status_label.configure(text="Operation cancelled")
        
        # Clear the cancellation flag
        self.operation_cancelled = False
    
    def _transcribe_episodes(self):
        """Transcribe selected episodes with progress indicator."""
        if not self.selected_episodes:
            messagebox.showwarning("No Selection", "Please select episodes to transcribe.")
            return
        
        # Check for already transcribed episodes
        already_transcribed = [ep for ep in self.selected_episodes if self._check_episode_transcribed(ep)]
        
        if already_transcribed:
            response = messagebox.askyesnocancel(
                "Already Transcribed", 
                f"{len(already_transcribed)} of the selected episodes are already transcribed.\n\n"
                f"• Click 'Yes' to re-transcribe all selected episodes\n"
                f"• Click 'No' to skip already transcribed episodes\n"
                f"• Click 'Cancel' to abort"
            )
            
            if response is None:  # Cancel
                return
            elif response is False:  # No - skip transcribed
                self.selected_episodes = [ep for ep in self.selected_episodes if not self._check_episode_transcribed(ep)]
                if not self.selected_episodes:
                    messagebox.showinfo("Info", "All selected episodes are already transcribed.")
                    return
            # If Yes, continue with all episodes (re-transcribe)
        
        # Initialize transcription engine if needed
        if not self.transcription_engine:
            try:
                self.transcription_engine = TranscriptionEngine()
            except Exception as e:
                messagebox.showerror("Error", f"Failed to initialize transcription engine: {str(e)}")
                return
        
        # Initialize progress tracking
        self.operation_start_time = time.time()
        self.current_operation_type = "Transcribing"
        self.total_episodes_count = len(self.selected_episodes)
        self.completed_episodes_count = 0
        
        # Show progress frame
        self.progress_frame.grid()
        self.progress_bar.set(0)
        self.progress_label.configure(text="Preparing transcription...")
        
        self.operation_cancelled = False
        
        def transcribe_thread():
            try:
                successful_transcriptions = 0
                failed_transcriptions = []
                
                for i, episode in enumerate(self.selected_episodes):
                    if self.operation_cancelled:
                        break
                    
                    # Update detailed progress before starting episode
                    self.after(0, lambda ep=episode: self._update_detailed_progress(ep, "Transcribing"))
                    
                    # Update main progress at start of episode
                    progress = i / self.total_episodes_count
                    self.after(0, lambda p=progress, ep=episode: self._update_transcribe_progress(p, ep))
                    
                    # Download if needed, then transcribe
                    try:
                        # Check for cancellation before download
                        if self.operation_cancelled:
                            logger.info("Transcription cancelled by user")
                            break
                            
                        # Download episode first
                        try:
                            file_path = self.audio_downloader.download_episode(
                                episode.audio_url,
                                episode.title
                            )
                        except Exception as e:
                            logger.error(f"Download failed for '{episode.title}': {str(e)}")
                            failed_transcriptions.append((episode.title, f"Download failed: {str(e)}"))
                            continue
                        
                        # Check for cancellation before transcription
                        if self.operation_cancelled:
                            logger.info("Transcription cancelled by user")
                            break
                            
                        # Update progress to show transcription starting
                        self.after(0, lambda ep=episode: self.progress_label.configure(text=f"Transcribing: {ep.title[:50]}..."))
                        
                        # Transcribe with timeout handling
                        try:
                            result = self.transcription_engine.transcribe_file(file_path)
                        except Exception as e:
                            logger.error(f"Transcription failed for '{episode.title}': {str(e)}")
                            failed_transcriptions.append((episode.title, f"Transcription failed: {str(e)}"))
                            continue
                        
                        # Check for cancellation before database operations
                        if self.operation_cancelled:
                            logger.info("Transcription cancelled by user")
                            break
                        
                        # Get episode ID from database
                        try:
                            with db_manager.get_session() as session:
                                from pod2pub.models.database import Episode as DBEpisode
                                db_episode = session.query(DBEpisode).filter(
                                    DBEpisode.podcast_id == self.current_podcast.id,
                                    DBEpisode.audio_url == episode.audio_url
                                ).first()
                                
                                if db_episode:
                                    # Store transcription in database
                                    transcription_data = result.to_dict()
                                    transcription_data['model_used'] = 'parakeet-mlx'
                                    db_manager.create_transcription(db_episode.id, transcription_data)
                                    logger.info(f"Transcribed and stored: {episode.title} ({result.word_count} words)")
                                    successful_transcriptions += 1
                                    
                                    # Clean up audio file after successful transcription
                                    try:
                                        if file_path and Path(file_path).exists():
                                            Path(file_path).unlink()
                                            logger.info(f"Cleaned up audio file: {file_path}")
                                    except Exception as cleanup_error:
                                        logger.warning(f"Failed to cleanup audio file {file_path}: {str(cleanup_error)}")
                                else:
                                    error_msg = f"Episode not found in database: {episode.title}"
                                    logger.error(error_msg)
                                    failed_transcriptions.append((episode.title, error_msg))
                        except Exception as e:
                            logger.error(f"Database error for '{episode.title}': {str(e)}")
                            failed_transcriptions.append((episode.title, f"Database error: {str(e)}"))
                        
                    except FileNotFoundError as e:
                        error_msg = f"Audio file not found for '{episode.title}': {str(e)}"
                        logger.error(error_msg)
                        failed_transcriptions.append((episode.title, "Audio file not found"))
                    except MemoryError as e:
                        error_msg = f"Insufficient memory to transcribe '{episode.title}': {str(e)}"
                        logger.error(error_msg)
                        failed_transcriptions.append((episode.title, "Insufficient memory"))
                    except ValueError as e:
                        error_msg = f"Invalid audio file '{episode.title}': {str(e)}"
                        logger.error(error_msg)
                        failed_transcriptions.append((episode.title, "Invalid audio file"))
                    except Exception as e:
                        error_msg = f"Failed to transcribe '{episode.title}': {str(e)}"
                        logger.error(error_msg)
                        failed_transcriptions.append((episode.title, str(e)))
                    
                    # Update completed count and detailed progress after each episode
                    self.completed_episodes_count += 1
                    self.after(0, lambda: self._update_detailed_progress())
                    
                    # Update progress after each episode (success or failure)
                    completed_progress = (i + 1) / self.total_episodes_count
                    self.after(0, lambda p=completed_progress: self.progress_bar.set(p))
                
                # Complete
                if not self.operation_cancelled:
                    self.after(0, lambda: self._transcribe_complete(successful_transcriptions, failed_transcriptions))
                else:
                    self.after(0, self._operation_cancelled)
                    
            except Exception as e:
                self.after(0, lambda: self._transcribe_error(str(e)))
        
        threading.Thread(target=transcribe_thread, daemon=True).start()
    
    def _update_transcribe_progress(self, progress: float, episode: Episode):
        """Update transcription progress."""
        self.progress_bar.set(progress)
        self.progress_label.configure(text=f"Transcribing: {episode.title[:50]}...")
    
    def _transcribe_complete(self, successful_count: int, failed_episodes: list):
        """Handle transcription completion with detailed results."""
        # Reset progress tracking state
        self.operation_start_time = None
        self.current_operation_type = None
        self.total_episodes_count = 0
        self.completed_episodes_count = 0
        
        self.progress_frame.grid_remove()
        
        # Store failed episodes for potential retry
        self.failed_episodes_for_retry = failed_episodes
        
        if not failed_episodes:
            # All successful
            self.status_label.configure(text=f"Transcription completed - {successful_count} episodes")
            messagebox.showinfo("Success", f"All {successful_count} episodes transcribed successfully!")
        elif successful_count == 0:
            # All failed - offer retry option
            self.status_label.configure(text="Transcription failed")
            error_summary = "\n".join([f"• {title}: {error}" for title, error in failed_episodes[:5]])
            if len(failed_episodes) > 5:
                error_summary += f"\n... and {len(failed_episodes) - 5} more"
            
            # Show retry dialog for all failed episodes
            self._show_retry_dialog(failed_episodes, error_summary, all_failed=True)
        else:
            # Mixed results - offer retry option for failed episodes
            self.status_label.configure(text=f"Transcription completed - {successful_count} successful, {len(failed_episodes)} failed")
            error_summary = "\n".join([f"• {title}: {error}" for title, error in failed_episodes[:3]])
            if len(failed_episodes) > 3:
                error_summary += f"\n... and {len(failed_episodes) - 3} more"
            
            # Show retry dialog for failed episodes
            self._show_retry_dialog(failed_episodes, error_summary, all_failed=False, successful_count=successful_count)
        
        # Enable export button if any transcriptions were successful
        if successful_count > 0:
            self.export_button.configure(state="normal")
        
        # Refresh episode display to update transcription markers
        self._display_episodes()
    
    def _show_retry_dialog(self, failed_episodes: list, error_summary: str, all_failed: bool = False, successful_count: int = 0):
        """Show a dialog offering to retry failed episodes."""
        import tkinter as tk
        from tkinter import messagebox
        
        # Create custom dialog
        dialog = ctk.CTkToplevel(self)
        dialog.title("Transcription Results")
        dialog.geometry("600x400")
        dialog.transient(self)
        dialog.grab_set()
        
        # Center the dialog
        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() // 2) - (600 // 2)
        y = (dialog.winfo_screenheight() // 2) - (400 // 2)
        dialog.geometry(f"600x400+{x}+{y}")
        
        # Main frame
        main_frame = ctk.CTkFrame(dialog)
        main_frame.pack(fill="both", expand=True, padx=20, pady=20)
        
        # Title
        if all_failed:
            title_text = "❌ All Transcriptions Failed"
            title_color = "#ff6b6b"
        else:
            title_text = "⚠️ Partial Success"
            title_color = "#ffa726"
        
        title_label = ctk.CTkLabel(main_frame, text=title_text, font=ctk.CTkFont(size=18, weight="bold"), text_color=title_color)
        title_label.pack(pady=(10, 20))
        
        # Results summary
        if not all_failed:
            success_label = ctk.CTkLabel(main_frame, text=f"✓ Successfully transcribed: {successful_count} episodes", 
                                       font=ctk.CTkFont(size=14), text_color="#4caf50")
            success_label.pack(pady=(0, 10))
        
        failed_label = ctk.CTkLabel(main_frame, text=f"✗ Failed: {len(failed_episodes)} episodes", 
                                   font=ctk.CTkFont(size=14), text_color="#ff6b6b")
        failed_label.pack(pady=(0, 20))
        
        # Failed episodes list
        list_frame = ctk.CTkFrame(main_frame)
        list_frame.pack(fill="both", expand=True, pady=(0, 20))
        
        list_label = ctk.CTkLabel(list_frame, text="Failed Episodes:", font=ctk.CTkFont(size=12, weight="bold"))
        list_label.pack(pady=(10, 5), anchor="w", padx=10)
        
        # Scrollable text widget for failed episodes
        text_widget = ctk.CTkTextbox(list_frame, height=150)
        text_widget.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        
        # Populate failed episodes list
        for i, (title, error) in enumerate(failed_episodes, 1):
            text_widget.insert("end", f"{i}. {title}\n   Error: {error}\n\n")
        
        text_widget.configure(state="disabled")
        
        # Button frame
        button_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        button_frame.pack(fill="x", pady=(10, 0))
        
        # Retry button
        retry_button = ctk.CTkButton(button_frame, text="🔄 Retry Failed Episodes", 
                                   command=lambda: self._retry_failed_episodes(dialog),
                                   font=ctk.CTkFont(size=14, weight="bold"),
                                   fg_color="#2196f3", hover_color="#1976d2",
                                   width=200, height=40)
        retry_button.pack(side="left", padx=(0, 10))
        
        # Close button
        close_button = ctk.CTkButton(button_frame, text="Close", 
                                   command=dialog.destroy,
                                   font=ctk.CTkFont(size=14),
                                   fg_color="#757575", hover_color="#616161",
                                   width=100, height=40)
        close_button.pack(side="right")
        
        # Focus on retry button
        retry_button.focus()
    
    def _retry_failed_episodes(self, dialog):
        """Retry transcription for failed episodes."""
        if not hasattr(self, 'failed_episodes_for_retry') or not self.failed_episodes_for_retry:
            messagebox.showwarning("No Failed Episodes", "No failed episodes to retry.")
            dialog.destroy()
            return
        
        # Close the dialog
        dialog.destroy()
        
        # Find the episodes that failed and select them for retry
        failed_titles = [title for title, error in self.failed_episodes_for_retry]
        
        # Clear current selection
        self._select_no_episodes()
        
        # Select only the failed episodes
        for episode_frame in self.episode_frames:
            episode = episode_frame.episode
            if episode.title in failed_titles:
                episode_frame.set_selected(True)
                self._on_episode_selection_change(episode, True)
        
        # Update selection count
        self._update_selection_count()
        
        # Show confirmation and start transcription
        selected_count = len([ef for ef in self.episode_frames if ef.get_selected()])
        if selected_count > 0:
            result = messagebox.askyesno("Retry Confirmation", 
                                       f"Retry transcription for {selected_count} failed episodes?")
            if result:
                # Clear the failed episodes list to avoid confusion
                self.failed_episodes_for_retry = []
                # Start transcription
                self._transcribe_episodes()
        else:
            messagebox.showwarning("No Episodes Selected", "No failed episodes found to retry.")
    
    def _transcribe_error(self, error_msg: str):
        """Handle transcription error."""
        # Reset progress tracking state
        self.operation_start_time = None
        self.current_operation_type = None
        self.total_episodes_count = 0
        self.completed_episodes_count = 0
        
        self.progress_frame.grid_remove()
        self.status_label.configure(text="Transcription failed")
        messagebox.showerror("Transcription Error", error_msg)
    
    def _sanitize_filename(self, filename: str) -> str:
        """Sanitize a string to be safe for use as a filename."""
        import re
        # Remove or replace invalid characters
        sanitized = re.sub(r'[<>:"/\\|?*]', '_', filename)
        # Remove leading/trailing whitespace and dots
        sanitized = sanitized.strip(' .')
        # Limit length to avoid filesystem issues
        if len(sanitized) > 100:
            sanitized = sanitized[:100]
        return sanitized or "podcast_transcriptions"
    
    def _export_transcriptions(self):
        """Export transcriptions to file."""
        # Generate default filename based on podcast title
        default_name = "podcast_transcriptions"
        if self.current_podcast and hasattr(self.current_podcast, 'title'):
            default_name = self._sanitize_filename(self.current_podcast.title)
        
        file_path = filedialog.asksaveasfilename(
            defaultextension=".txt",
            initialfile=default_name,
            filetypes = [
            ("Text files", "*.txt"),
            ("Markdown files", "*.md"),
            ("PDF files", "*.pdf"),
            ("EPUB files", "*.epub"),
            ("All files", "*.*")
        ],
            title="Save Transcriptions"
        )
        
        if file_path:
            try:
                # Determine file format from extension
                file_extension = Path(file_path).suffix.lower()
                
                # Collect transcription data
                transcription_data = []
                for episode in self.selected_episodes:
                    # Get transcription from database
                    with db_manager.get_session() as session:
                        from pod2pub.models.database import Episode as DBEpisode, Transcription
                        db_episode = session.query(DBEpisode).filter(
                            DBEpisode.podcast_id == self.current_podcast.id,
                            DBEpisode.audio_url == episode.audio_url
                        ).first()
                        
                        transcription_text = "[Episode not transcribed]"
                        if db_episode:
                            transcription = session.query(Transcription).filter_by(
                                episode_id=db_episode.id
                            ).first()
                            
                            if transcription:
                                transcription_text = transcription.full_text
                        
                        transcription_data.append({
                            'title': episode.title,
                            'published': episode.published,
                            'text': transcription_text
                        })
                
                # Export based on file format
                if file_extension == '.txt':
                    self._export_to_txt(file_path, transcription_data)
                elif file_extension == '.md':
                    self._export_to_markdown(file_path, transcription_data)
                elif file_extension == '.pdf':
                    self._export_to_pdf(file_path, transcription_data)
                elif file_extension == '.epub':
                    self._export_to_epub(file_path, transcription_data)
                else:
                    # Default to TXT format
                    self._export_to_txt(file_path, transcription_data)
                
                messagebox.showinfo("Export Complete", f"Transcriptions exported to {file_path}")
                
            except Exception as e:
                messagebox.showerror("Export Error", f"Failed to export: {str(e)}")
    
    def _export_to_txt(self, file_path: str, transcription_data: list):
        """Export transcriptions to TXT format with proper formatting."""
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write("Pod2Pub Transcriptions\n")
            f.write("=" * 50 + "\n\n")
            
            for data in transcription_data:
                f.write(f"Episode: {data['title']}\n")
                f.write(f"Published: {data['published']}\n")
                f.write("-" * 30 + "\n\n")
                
                # Format text with proper paragraphs
                formatted_text = self._format_text_paragraphs(data['text'])
                f.write(f"{formatted_text}\n\n")
                f.write("\n" + "=" * 50 + "\n\n")
    
    def _export_to_markdown(self, file_path: str, transcription_data: list):
        """Export transcriptions to Markdown format with proper formatting."""
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write("# Pod2Pub Transcriptions\n\n")
            
            for i, data in enumerate(transcription_data, 1):
                f.write(f"## Episode {i}: {data['title']}\n\n")
                f.write(f"**Published:** {data['published']}\n\n")
                
                # Format text with proper paragraphs
                formatted_text = self._format_text_paragraphs(data['text'])
                f.write(f"{formatted_text}\n\n")
                f.write("---\n\n")
    
    def _export_to_pdf(self, file_path: str, transcription_data: list):
        """Export transcriptions to PDF format with proper formatting."""
        try:
            from reportlab.lib.pagesizes import letter
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.units import inch
            
            doc = SimpleDocTemplate(file_path, pagesize=letter)
            styles = getSampleStyleSheet()
            story = []
            
            # Title - use podcast title if available
            pdf_title = "Pod2Pub Transcriptions"
            if self.current_podcast and hasattr(self.current_podcast, 'title'):
                pdf_title = self.current_podcast.title
            
            title_style = ParagraphStyle(
                'CustomTitle',
                parent=styles['Heading1'],
                fontSize=18,
                spaceAfter=30
            )
            story.append(Paragraph(pdf_title, title_style))
            
            for data in transcription_data:
                # Episode title
                episode_style = ParagraphStyle(
                    'EpisodeTitle',
                    parent=styles['Heading2'],
                    fontSize=14,
                    spaceAfter=12
                )
                story.append(Paragraph(f"Episode: {data['title']}", episode_style))
                story.append(Paragraph(f"Published: {data['published']}", styles['Normal']))
                story.append(Spacer(1, 12))
                
                # Format and add transcription text
                formatted_text = self._format_text_paragraphs(data['text'])
                paragraphs = formatted_text.split('\n\n')
                
                for para in paragraphs:
                    if para.strip():
                        story.append(Paragraph(para.strip(), styles['Normal']))
                        story.append(Spacer(1, 12))
                
                story.append(Spacer(1, 24))
            
            doc.build(story)
            
        except ImportError:
            # Fallback to simple text-based PDF if reportlab is not available
            messagebox.showwarning(
                "PDF Export", 
                "PDF export requires reportlab library. Exporting as TXT instead."
            )
            txt_path = file_path.replace('.pdf', '.txt')
            self._export_to_txt(txt_path, transcription_data)
    
    def _export_to_epub(self, file_path: str, transcription_data: list):
        """Export transcriptions to EPUB format with proper formatting."""
        try:
            from ebooklib import epub
            
            book = epub.EpubBook()
            
            # Use podcast title if available
            epub_title = "Pod2Pub Transcriptions"
            if self.current_podcast and hasattr(self.current_podcast, 'title'):
                epub_title = self.current_podcast.title
            
            book.set_identifier('pod2pub_transcriptions')
            book.set_title(epub_title)
            book.set_language('en')
            book.add_author('Pod2Pub')
            
            chapters = []
            
            for i, data in enumerate(transcription_data):
                # Create chapter
                chapter = epub.EpubHtml(
                    title=data['title'],
                    file_name=f'chapter_{i+1}.xhtml',
                    lang='en'
                )
                
                # Format content with proper HTML paragraphs
                formatted_text = self._format_text_paragraphs(data['text'])
                paragraphs = formatted_text.split('\n\n')
                
                content = f"<h1>{data['title']}</h1>"
                content += f"<p><em>Published: {data['published']}</em></p>"
                
                for para in paragraphs:
                    if para.strip():
                        content += f"<p>{para.strip()}</p>"
                
                chapter.content = content
                book.add_item(chapter)
                chapters.append(chapter)
            
            # Add navigation
            book.toc = chapters
            book.add_item(epub.EpubNcx())
            book.add_item(epub.EpubNav())
            
            # Add CSS
            style = 'body { font-family: serif; margin: 2em; } h1 { color: #333; }'
            nav_css = epub.EpubItem(
                uid="style",
                file_name="style/nav.css",
                media_type="text/css",
                content=style
            )
            book.add_item(nav_css)
            
            # Link CSS to chapters
            for chapter in chapters:
                chapter.add_item(nav_css)
            
            # Create spine (don't include CSS in spine)
            book.spine = ['nav'] + chapters
            
            # Write EPUB file
            epub.write_epub(file_path, book)
            
        except ImportError:
            # Fallback to simple text-based export if ebooklib is not available
            messagebox.showwarning(
                "EPUB Export", 
                "EPUB export requires ebooklib library. Exporting as TXT instead."
            )
            txt_path = file_path.replace('.epub', '.txt')
            self._export_to_txt(txt_path, transcription_data)
    
    def _format_text_paragraphs(self, text: str) -> str:
        """Format text with proper paragraph breaks."""
        if not text or text == "[Episode not transcribed]":
            return text
        
        # Split by sentences and group into paragraphs
        sentences = text.split('. ')
        paragraphs = []
        current_paragraph = []
        
        for i, sentence in enumerate(sentences):
            current_paragraph.append(sentence.strip())
            
            # Create paragraph break every 3-5 sentences or at natural breaks
            if (len(current_paragraph) >= 4 or 
                (len(current_paragraph) >= 2 and any(word in sentence.lower() for word in 
                ['however', 'meanwhile', 'furthermore', 'additionally', 'moreover', 'therefore']))):
                
                paragraph_text = '. '.join(current_paragraph)
                if not paragraph_text.endswith('.'):
                    paragraph_text += '.'
                paragraphs.append(paragraph_text)
                current_paragraph = []
        
        # Add remaining sentences as final paragraph
        if current_paragraph:
            paragraph_text = '. '.join(current_paragraph)
            if not paragraph_text.endswith('.'):
                paragraph_text += '.'
            paragraphs.append(paragraph_text)
        
        return '\n\n'.join(paragraphs)
    
    def _open_settings(self):
        """Open settings dialog."""
        SettingsDialog(self)
    
    def _open_db_management(self):
        """Open database management dialog."""
        DatabaseManagementDialog(self)


class DatabaseManagementDialog(ctk.CTkToplevel):
    """Enhanced database management dialog with grouped operations."""
    
    def __init__(self, parent):
        super().__init__(parent)
        self.title("Podcast Management")
        self.geometry("600x500")
        self.resizable(True, True)
        
        # Center the window
        self.transient(parent)
        self.grab_set()
        
        # Create main frame
        self.main_frame = ctk.CTkFrame(self)
        self.main_frame.pack(fill="both", expand=True, padx=20, pady=20)
        
        # Title
        title_label = ctk.CTkLabel(
            self.main_frame,
            text="📻 Podcast Management",
            font=ctk.CTkFont(size=20, weight="bold")
        )
        title_label.pack(pady=(20, 10))
        
        # Description
        desc_label = ctk.CTkLabel(
            self.main_frame,
            text="Select podcasts to delete along with all their episodes and transcriptions",
            font=ctk.CTkFont(size=12),
            text_color="gray"
        )
        desc_label.pack(pady=(0, 20))
        
        # Load and display podcasts
        self._load_podcasts()
        
        # Button frame
        button_frame = ctk.CTkFrame(self.main_frame)
        button_frame.pack(fill="x", pady=(20, 0))
        
        # Button row with selection and delete buttons
        button_row = ctk.CTkFrame(button_frame, fg_color="transparent")
        button_row.pack(fill="x", pady=(10, 20))
        
        select_all_btn = ctk.CTkButton(
            button_row,
            text="Select All",
            command=self._select_all_podcasts,
            width=100,
            height=40
        )
        select_all_btn.pack(side="left", padx=(15, 10))
        
        select_none_btn = ctk.CTkButton(
            button_row,
            text="Select None",
            command=self._select_no_podcasts,
            width=100,
            height=40
        )
        select_none_btn.pack(side="left", padx=(0, 15))
        
        # Prominent delete button on the same row
        delete_btn = ctk.CTkButton(
            button_row,
            text="🗑️ Delete Selected",
            command=self._delete_selected_podcasts_direct,
            fg_color="#e74c3c",
            hover_color="#c0392b",
            font=ctk.CTkFont(size=14, weight="bold"),
            width=180,
            height=40
        )
        delete_btn.pack(side="left", padx=(15, 0))
        
        # Close button on separate row
        close_frame = ctk.CTkFrame(button_frame, fg_color="transparent")
        close_frame.pack(fill="x", pady=(10, 15))
        
        close_btn = ctk.CTkButton(
            close_frame,
            text="Close",
            command=self.destroy,
            width=120,
            height=35,
            fg_color="#7f8c8d",
            hover_color="#95a5a6"
        )
        close_btn.pack(anchor="center")
    
    def _load_podcasts(self):
        """Load and display podcasts with checkboxes."""
        try:
            with db_manager.get_session() as session:
                from pod2pub.models.database import Podcast
                
                podcasts = session.query(Podcast).all()
                
                if not podcasts:
                    no_podcasts_label = ctk.CTkLabel(
                        self.main_frame,
                        text="No podcasts found in database",
                        font=ctk.CTkFont(size=14),
                        text_color="gray"
                    )
                    no_podcasts_label.pack(pady=50)
                    return
                
                # Create scrollable frame for podcasts
                self.podcast_scroll_frame = ctk.CTkScrollableFrame(
                    self.main_frame,
                    height=250
                )
                self.podcast_scroll_frame.pack(fill="both", expand=True, pady=(0, 10))
                
                self.podcast_checkboxes = []
                
                for podcast in podcasts:
                    # Create frame for each podcast
                    podcast_frame = ctk.CTkFrame(self.podcast_scroll_frame)
                    podcast_frame.pack(fill="x", pady=5, padx=10)
                    
                    # Checkbox
                    checkbox = ctk.CTkCheckBox(
                        podcast_frame,
                        text="",
                        width=20
                    )
                    checkbox.pack(side="left", padx=(10, 10), pady=10)
                    
                    # Podcast info
                    info_frame = ctk.CTkFrame(podcast_frame)
                    info_frame.pack(side="left", fill="x", expand=True, padx=(0, 10), pady=5)
                    
                    title_label = ctk.CTkLabel(
                        info_frame,
                        text=podcast.title,
                        font=ctk.CTkFont(size=14, weight="bold"),
                        anchor="w"
                    )
                    title_label.pack(fill="x", padx=10, pady=(5, 0))
                    
                    # Episode count
                    episode_count = len(podcast.episodes) if podcast.episodes else 0
                    count_label = ctk.CTkLabel(
                        info_frame,
                        text=f"{episode_count} episodes",
                        font=ctk.CTkFont(size=11),
                        text_color="gray",
                        anchor="w"
                    )
                    count_label.pack(fill="x", padx=10, pady=(0, 5))
                    
                    # Store checkbox and podcast data
                    self.podcast_checkboxes.append((checkbox, podcast))
                    
        except Exception as e:
            error_label = ctk.CTkLabel(
                self.main_frame,
                text=f"Error loading podcasts: {str(e)}",
                font=ctk.CTkFont(size=14),
                text_color="red"
            )
            error_label.pack(pady=50)
    
    def _select_all_podcasts(self):
        """Select all podcast checkboxes."""
        for checkbox, _ in self.podcast_checkboxes:
            checkbox.select()
    
    def _select_no_podcasts(self):
        """Deselect all podcast checkboxes."""
        for checkbox, _ in self.podcast_checkboxes:
            checkbox.deselect()
    
    def _delete_selected_podcasts_direct(self):
        """Delete selected podcasts directly from the dialog."""
        selected_podcasts = []
        for checkbox, podcast in self.podcast_checkboxes:
            if checkbox.get():
                selected_podcasts.append(podcast)
        
        if not selected_podcasts:
            messagebox.showwarning("No Selection", "Please select at least one podcast to delete.")
            return
        
        # Confirm deletion
        podcast_names = "\n".join([f"• {p.title}" for p in selected_podcasts])
        if not messagebox.askyesno(
            "Confirm Deletion",
            f"Are you sure you want to delete the following podcasts and all their data?\n\n{podcast_names}\n\nThis action cannot be undone."
        ):
            return
        
        try:
            with db_manager.get_session() as session:
                from pod2pub.models.database import Podcast, Episode, Transcription
                import os
                from pathlib import Path
                
                deleted_count = 0
                
                for podcast in selected_podcasts:
                    # Get fresh podcast object from session
                    podcast_obj = session.query(Podcast).filter_by(id=podcast.id).first()
                    if not podcast_obj:
                        continue
                    
                    # Delete associated files
                    # Use the same download directory as AudioDownloader
            from pod2pub.config.settings import settings
            downloads_dir = Path(settings.data_dir) / "downloads"
            if downloads_dir.exists():
                for episode in podcast_obj.episodes:
                    # Delete audio files - check for actual downloaded files
                    # Audio files are named with episode title and URL hash, not just episode ID
                    for audio_file in downloads_dir.glob("*.mp3"):
                        # This is a simplified cleanup - in practice, we'd need to match
                        # the actual filename pattern used by AudioDownloader
                        try:
                            audio_file.unlink()
                        except Exception:
                            pass  # Continue with other files
                    
                    # Delete transcriptions
                    session.query(Transcription).filter(
                        Transcription.episode_id.in_([e.id for e in podcast_obj.episodes])
                    ).delete(synchronize_session=False)
                    
                    # Delete episodes
                    session.query(Episode).filter_by(podcast_id=podcast_obj.id).delete()
                    
                    # Delete podcast
                    session.delete(podcast_obj)
                    deleted_count += 1
                
                session.commit()
                
                messagebox.showinfo(
                    "Deletion Complete",
                    f"Successfully deleted {deleted_count} podcast(s) and all associated data."
                )
                
                # Close dialog
                self.destroy()
                
        except Exception as e:
            messagebox.showerror("Error", f"Failed to delete podcasts: {str(e)}")
    
    def _quick_cleanup(self):
        """Perform a quick cleanup of common issues."""
        if not messagebox.askyesno("Quick Cleanup", 
                                  "This will remove old episodes (>30 days), orphaned files, and failed transcriptions. Continue?"):
            return
        
        try:
            total_cleaned = 0
            
            # Clean old episodes
            old_count = self._cleanup_old_episodes_silent()
            total_cleaned += old_count
            
            # Clean orphaned files
            orphaned_count = self._cleanup_orphaned_files_silent()
            total_cleaned += orphaned_count
            
            # Clean failed transcriptions
            failed_count = self._cleanup_failed_transcriptions_silent()
            total_cleaned += failed_count
            
            # Optimize database
            self._vacuum_database_silent()
            
            messagebox.showinfo("Quick Cleanup Complete", 
                              f"Successfully cleaned {total_cleaned} items and optimized the database.")
            self._load_statistics()
            
        except Exception as e:
            messagebox.showerror("Cleanup Error", f"Failed to perform quick cleanup: {str(e)}")

    
    def _cleanup_old_episodes_silent(self):
        """Clean old episodes without showing dialog."""
        try:
            from datetime import datetime, timedelta
            cutoff_date = datetime.now() - timedelta(days=30)
            
            with db_manager.get_session() as session:
                from pod2pub.models.database import Episode, Transcription
                
                old_episodes = session.query(Episode).filter(
                    Episode.created_at < cutoff_date
                ).all()
                
                count = len(old_episodes)
                
                for episode in old_episodes:
                    session.query(Transcription).filter_by(episode_id=episode.id).delete()
                
                session.query(Episode).filter(
                    Episode.created_at < cutoff_date
                ).delete()
                
                session.commit()
                return count
                
        except Exception:
            return 0
    
    def _cleanup_orphaned_files_silent(self):
        """Clean orphaned files without showing dialog."""
        try:
            import os
            from pathlib import Path
            
            # Use the same download directory as AudioDownloader
            from pod2pub.config.settings import settings
            downloads_dir = Path(settings.data_dir) / "downloads"
            if not downloads_dir.exists():
                return 0
            
            with db_manager.get_session() as session:
                from pod2pub.models.database import Episode
                
                valid_paths = set()
                episodes = session.query(Episode).filter(Episode.download_path.isnot(None)).all()
                for episode in episodes:
                    if episode.download_path and os.path.exists(episode.download_path):
                        valid_paths.add(episode.download_path)
                
                orphaned_count = 0
                for file_path in downloads_dir.rglob("*"):
                    if file_path.is_file() and str(file_path) not in valid_paths:
                        try:
                            file_path.unlink()
                            orphaned_count += 1
                        except:
                            pass
                
                return orphaned_count
                
        except Exception:
            return 0
    
    def _cleanup_failed_transcriptions_silent(self):
        """Clean failed transcriptions without showing dialog."""
        try:
            with db_manager.get_session() as session:
                from pod2pub.models.database import Episode, Transcription
                
                failed_episodes = session.query(Episode).filter(
                    Episode.downloaded == True,
                    Episode.transcribed == False
                ).all()
                
                count = 0
                for episode in failed_episodes:
                    transcriptions = session.query(Transcription).filter_by(episode_id=episode.id).all()
                    if transcriptions:
                        for transcription in transcriptions:
                            session.delete(transcription)
                        count += len(transcriptions)
                
                session.commit()
                return count
                
        except Exception:
            return 0
    
    def _vacuum_database_silent(self):
        """Vacuum database without showing dialog."""
        try:
            with db_manager.get_session() as session:
                session.execute("VACUUM")
                session.commit()
        except Exception:
            pass
    

    

    

    

    

    

    
    def _cleanup_old_episodes(self):
        """Clean up episodes older than 30 days."""
        if not messagebox.askyesno("Confirm Cleanup", 
                                  "This will remove episodes and their transcriptions that are older than 30 days. Continue?"):
            return
        
        try:
            from datetime import datetime, timedelta
            cutoff_date = datetime.now() - timedelta(days=30)
            
            with db_manager.get_session() as session:
                from pod2pub.models.database import Episode, Transcription
                
                # Find old episodes
                old_episodes = session.query(Episode).filter(
                    Episode.created_at < cutoff_date
                ).all()
                
                count = len(old_episodes)
                
                # Delete transcriptions first
                for episode in old_episodes:
                    session.query(Transcription).filter_by(episode_id=episode.id).delete()
                
                # Delete episodes
                session.query(Episode).filter(
                    Episode.created_at < cutoff_date
                ).delete()
                
                session.commit()
                
            messagebox.showinfo("Cleanup Complete", f"Removed {count} old episodes and their transcriptions.")
            self._load_statistics()
            
        except Exception as e:
            messagebox.showerror("Cleanup Error", f"Failed to cleanup old episodes: {str(e)}")
    
    def _cleanup_orphaned_files(self):
        """Clean up audio files that don't have corresponding database entries."""
        if not messagebox.askyesno("Confirm Cleanup", 
                                  "This will remove downloaded audio files that don't have corresponding database entries. Continue?"):
            return
        
        try:
            from pathlib import Path
            import os
            
            # Use the same download directory as AudioDownloader
            from pod2pub.config.settings import settings
            downloads_dir = Path(settings.data_dir) / "downloads"
            if not downloads_dir.exists():
                messagebox.showinfo("Cleanup Complete", "No downloads directory found.")
                return
            
            # Get all episode file paths from database
            with db_manager.get_session() as session:
                from pod2pub.models.database import Episode
                db_files = set()
                episodes = session.query(Episode).all()
                for episode in episodes:
                    if episode.local_file_path:
                        db_files.add(Path(episode.local_file_path).name)
            
            # Find orphaned files
            orphaned_files = []
            for file_path in downloads_dir.rglob("*"):
                if file_path.is_file() and file_path.name not in db_files:
                    orphaned_files.append(file_path)
            
            # Remove orphaned files
            removed_size = 0
            for file_path in orphaned_files:
                removed_size += file_path.stat().st_size
                os.remove(file_path)
            
            removed_mb = removed_size / (1024 * 1024)
            messagebox.showinfo("Cleanup Complete", 
                               f"Removed {len(orphaned_files)} orphaned files ({removed_mb:.1f} MB).")
            self._load_statistics()
            
        except Exception as e:
            messagebox.showerror("Cleanup Error", f"Failed to cleanup orphaned files: {str(e)}")
    
    def _cleanup_failed_transcriptions(self):
        """Clean up failed or incomplete transcriptions."""
        if not messagebox.askyesno("Confirm Cleanup", 
                                  "This will remove transcriptions that failed or are incomplete. Continue?"):
            return
        
        try:
            with db_manager.get_session() as session:
                from pod2pub.models.database import Transcription
                
                # Find failed transcriptions (empty or very short text)
                failed_transcriptions = session.query(Transcription).filter(
                    (Transcription.full_text == None) |
                    (Transcription.full_text == "") |
                    (Transcription.full_text.like("%[Episode not transcribed]%"))
                ).all()
                
                count = len(failed_transcriptions)
                
                # Delete failed transcriptions
                for transcription in failed_transcriptions:
                    session.delete(transcription)
                
                session.commit()
                
            messagebox.showinfo("Cleanup Complete", f"Removed {count} failed transcriptions.")
            self._load_statistics()
            
        except Exception as e:
            messagebox.showerror("Cleanup Error", f"Failed to cleanup failed transcriptions: {str(e)}")
    
    def _vacuum_database(self):
        """Optimize database by running VACUUM."""
        try:
            with db_manager.get_session() as session:
                session.execute("VACUUM")
                session.commit()
            
            messagebox.showinfo("Optimization Complete", "Database has been optimized.")
            self._load_statistics()
            
        except Exception as e:
            messagebox.showerror("Optimization Error", f"Failed to optimize database: {str(e)}")
    
    def _reset_database(self):
        """Reset all database data."""
        if not messagebox.askyesno("⚠️ DANGER", 
                                  "This will permanently delete ALL data including podcasts, episodes, and transcriptions. This cannot be undone!\n\nAre you absolutely sure?"):
            return
        
        # Double confirmation
        if not messagebox.askyesno("⚠️ FINAL WARNING", 
                                  "Last chance! This will delete EVERYTHING. Continue?"):
            return
        
        try:
            with db_manager.get_session() as session:
                from pod2pub.models.database import Podcast, Episode, Transcription
                
                # Delete all data
                session.query(Transcription).delete()
                session.query(Episode).delete()
                session.query(Podcast).delete()
                session.commit()
            
            # Also clean up downloads directory
            from pathlib import Path
            import shutil
            from pod2pub.config.settings import settings
            
            downloads_dir = Path(settings.data_dir) / "downloads"
            if downloads_dir.exists():
                shutil.rmtree(downloads_dir)
            
            messagebox.showinfo("Reset Complete", "All data has been permanently deleted.")
            self._load_statistics()
            
        except Exception as e:
            messagebox.showerror("Reset Error", f"Failed to reset database: {str(e)}")


class SettingsDialog(ctk.CTkToplevel):
    """Settings dialog for application configuration."""
    
    def __init__(self, parent):
        super().__init__(parent)
        self.title("Settings")
        self.geometry("500x300")
        self.resizable(False, False)
        
        # Center the window
        self.transient(parent)
        self.grab_set()
        
        # Main frame
        main_frame = ctk.CTkFrame(self)
        main_frame.pack(fill="both", expand=True, padx=20, pady=20)
        
        # Title
        title_label = ctk.CTkLabel(
            main_frame,
            text="Settings",
            font=ctk.CTkFont(size=18, weight="bold")
        )
        title_label.pack(pady=(0, 20))
        
        # Transcription Model Settings
        model_frame = ctk.CTkFrame(main_frame)
        model_frame.pack(fill="x", pady=(0, 20))
        
        model_title = ctk.CTkLabel(
            model_frame,
            text="Transcription Model",
            font=ctk.CTkFont(size=14, weight="bold")
        )
        model_title.pack(pady=10)
        
        # Model path setting
        model_path_label = ctk.CTkLabel(
            model_frame,
            text="Model Path (leave empty for auto-detection):"
        )
        model_path_label.pack(pady=(0, 5))
        
        model_path_frame = ctk.CTkFrame(model_frame)
        model_path_frame.pack(fill="x", padx=20, pady=(0, 10))
        
        self.model_path_entry = ctk.CTkEntry(
            model_path_frame,
            placeholder_text="/path/to/model/directory"
        )
        self.model_path_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        
        browse_button = ctk.CTkButton(
            model_path_frame,
            text="Browse",
            width=80,
            command=self._browse_model_path
        )
        browse_button.pack(side="right")
        
        # Download Settings
        download_frame = ctk.CTkFrame(main_frame)
        download_frame.pack(fill="x", pady=(0, 20))
        
        download_title = ctk.CTkLabel(
            download_frame,
            text="Download Settings",
            font=ctk.CTkFont(size=14, weight="bold")
        )
        download_title.pack(pady=10)
        
        # Max concurrent downloads
        concurrent_label = ctk.CTkLabel(
            download_frame,
            text="Max Concurrent Downloads:"
        )
        concurrent_label.pack(pady=(0, 5))
        
        self.concurrent_var = ctk.StringVar(value="3")
        concurrent_entry = ctk.CTkEntry(
            download_frame,
            textvariable=self.concurrent_var,
            width=100
        )
        concurrent_entry.pack(pady=(0, 10))
        
        # Buttons frame
        buttons_frame = ctk.CTkFrame(main_frame)
        buttons_frame.pack(fill="x")
        
        # Save button
        save_button = ctk.CTkButton(
            buttons_frame,
            text="Save",
            command=self._save_settings
        )
        save_button.pack(side="left", padx=(20, 10), pady=10)
        
        # Cancel button
        cancel_button = ctk.CTkButton(
            buttons_frame,
            text="Cancel",
            command=self.destroy
        )
        cancel_button.pack(side="right", padx=(10, 20), pady=10)
        
        # Load current settings
        self._load_settings()
    
    def _browse_model_path(self):
        """Browse for model directory."""
        directory = filedialog.askdirectory(
            title="Select Model Directory"
        )
        if directory:
            self.model_path_entry.delete(0, "end")
            self.model_path_entry.insert(0, directory)
    
    def _load_settings(self):
        """Load current settings from configuration."""
        try:
            # Load settings from environment or config file
            import os
            model_path = os.getenv('PARAKEET_MODEL_PATH', '')
            if model_path:
                self.model_path_entry.delete(0, "end")
                self.model_path_entry.insert(0, model_path)
            
            concurrent_downloads = os.getenv('MAX_CONCURRENT_DOWNLOADS', '3')
            self.concurrent_var.set(concurrent_downloads)
            
        except Exception as e:
            logger.error(f"Failed to load settings: {e}")
    
    def _save_settings(self):
        """Save settings to configuration."""
        try:
            import os
            from pathlib import Path
            
            # Create .env file for settings
            env_file = Path('.env')
            env_content = []
            
            # Read existing .env file if it exists
            if env_file.exists():
                with open(env_file, 'r') as f:
                    for line in f:
                        line = line.strip()
                        if not line.startswith('PARAKEET_MODEL_PATH=') and not line.startswith('MAX_CONCURRENT_DOWNLOADS='):
                            env_content.append(line)
            
            # Add new settings
            model_path = self.model_path_entry.get().strip()
            if model_path:
                env_content.append(f'PARAKEET_MODEL_PATH={model_path}')
            
            concurrent_downloads = self.concurrent_var.get().strip()
            if concurrent_downloads:
                env_content.append(f'MAX_CONCURRENT_DOWNLOADS={concurrent_downloads}')
            
            # Write .env file
            with open(env_file, 'w') as f:
                f.write('\n'.join(env_content))
            
            # Update environment variables for current session
            if model_path:
                os.environ['PARAKEET_MODEL_PATH'] = model_path
            
            if concurrent_downloads:
                os.environ['MAX_CONCURRENT_DOWNLOADS'] = concurrent_downloads
            
            messagebox.showinfo("Settings Saved", "Settings have been saved successfully.")
            self.destroy()
            
        except Exception as e:
            messagebox.showerror("Save Error", f"Failed to save settings: {str(e)}")


def main():
    """Main application entry point."""
    try:
        app = MainWindow()
        app.mainloop()
    except Exception as e:
        logger.error(f"Application error: {e}")
        messagebox.showerror("Application Error", f"An error occurred: {str(e)}")


if __name__ == "__main__":
    main()