# macOS Podcast Transcription App - Development Plan

## Project Overview
A macOS application for transcribing podcast archives using NVIDIA's Parakeet MLX model. The app allows users to input RSS feeds, select download ranges, and output markdown files or compiled PDF/EPUB files with chronological chapters.

## Core Features
- RSS feed input and episode discovery
- Configurable download range (specific episodes or entire archive)
- Audio transcription using Parakeet MLX
- Export to Markdown files (per episode) or compiled PDF/EPUB
- Progress tracking with time estimation
- Robust caching and validation system
- Extensible architecture for future transcription models

## Technology Stack Analysis

### NVIDIA Parakeet MLX Requirements
- **Platform**: Apple Silicon Macs only (M1/M2/M3)
- **Language**: Python-based implementation
- **Model**: `mlx-community/parakeet-tdt-0.6b-v2`
- **Integration**: Direct Python API calls

### Python GUI Framework Detailed Comparison

#### Option 1: NiceGUI
**Pros:**
- **Real-time Progress**: Built-in `ui.timer()` for automatic UI updates every few seconds
- **Rich Components**: Progress bars, charts, tables, file uploads out-of-the-box
- **Data Binding**: Automatic UI updates when data changes
- **Modern UI**: Web-based interface with responsive design
- **Rapid Development**: Minimal boilerplate code
- **Deployment Flexibility**: Can run as desktop app or web server
- **Documentation**: Well-documented with live examples

**Cons:**
- **Web Dependency**: Requires browser/webview (adds ~50MB to app size)
- **Newer Framework**: Smaller community, fewer third-party resources
- **Memory Usage**: Higher than native desktop apps
- **Network Requirement**: Local server architecture

**Timeline**: 1-2 months
**Best for**: Apps requiring real-time progress monitoring, modern UI aesthetics

#### Option 2: CustomTkinter
**Pros:**
- **Native Feel**: True desktop application experience
- **Lightweight**: Minimal memory footprint (~10-20MB)
- **No Dependencies**: No web server or browser required
- **Mature**: Based on stable Tkinter foundation
- **Offline**: Completely self-contained
- **Apple Integration**: Better macOS system integration potential
- **Performance**: Faster UI rendering for complex operations

**Cons:**
- **Progress Tracking**: Manual implementation of real-time updates
- **Limited Components**: Fewer built-in widgets for complex data display
- **Styling**: More effort required for modern appearance
- **State Management**: Manual handling of UI state synchronization
- **Development Speed**: More boilerplate code required

**Timeline**: 2-3 months
**Best for**: Traditional desktop apps, minimal resource usage, offline operation

## Framework Recommendation Analysis

### For Your Podcast Transcription App Specifically:

**NiceGUI Advantages:**
- Progress tracking is crucial for long transcription jobs (hours)
- Built-in timers perfect for showing real-time job status
- Rich table components ideal for episode lists
- File upload widgets for RSS feeds
- Charts for showing transcription progress over time

**CustomTkinter Advantages:**
- Better suited for Apple Silicon optimization
- Lower resource usage (important during CPU-intensive transcription)
- More "native" feel on macOS
- No web server overhead during transcription

### Final Decision: **NiceGUI Selected** ✅

Based on the requirements for real-time progress tracking and rapid development, **NiceGUI** is the chosen framework.

## Technology Stack (NiceGUI + Python + Parakeet MLX)

### Core Requirements
- **Platform**: Apple Silicon Macs (M1/M2/M3)
- **Language**: Python 3.9+ (required for MLX)
- **GUI Framework**: NiceGUI (web-based Python UI)
- **Transcription**: NVIDIA Parakeet MLX
- **Database**: SQLite for local data storage
- **Audio Processing**: ffmpeg for audio handling

### Primary Dependencies
- **nicegui**: Main UI framework with built-in FastAPI/Uvicorn
- **parakeet-mlx**: NVIDIA transcription model for Apple Silicon
- **feedparser**: RSS feed parsing and episode discovery
- **requests**: HTTP downloads and RSS fetching
- **sqlite3**: Database operations (built-in Python)
- **threading**: Background job processing
- **queue**: Job queue management

### Export and Processing Libraries
- **markdown**: Markdown file generation
- **weasyprint**: PDF generation from HTML
- **ebooklib**: EPUB creation and compilation
- **jinja2**: Template rendering for exports
- **ffmpeg-python**: Audio file processing and conversion
- **pathlib**: File system operations (built-in)
- **datetime**: Timestamp handling (built-in)

## Architecture Design (NiceGUI + Python)

### Application Structure

```
pod2epub/
├── main.py                 # NiceGUI application entry point
├── requirements.txt        # Python dependencies
├── config/
│   ├── __init__.py
│   ├── settings.py        # Application configuration
│   └── database.py        # Database schema and connection
├── models/
│   ├── __init__.py
│   ├── podcast.py         # Podcast and episode data models
│   ├── job.py            # Background job models
│   └── export.py         # Export configuration models
├── services/
│   ├── __init__.py
│   ├── rss_parser.py     # RSS feed parsing and validation
│   ├── audio_downloader.py # Audio file download manager
│   ├── transcription.py  # Parakeet MLX integration
│   ├── job_queue.py      # Background job processing
│   └── export_manager.py # Export functionality
├── ui/
│   ├── __init__.py
│   ├── components/       # Reusable UI components
│   │   ├── __init__.py
│   │   ├── feed_input.py
│   │   ├── progress_tracker.py
│   │   └── export_panel.py
│   ├── pages/           # Main application pages
│   │   ├── __init__.py
│   │   ├── home.py
│   │   ├── jobs.py
│   │   └── settings.py
│   └── styles.py        # CSS styling for NiceGUI
├── utils/
│   ├── __init__.py
│   ├── validators.py    # Input validation utilities
│   ├── formatters.py   # Data formatting helpers
│   └── file_manager.py # File system operations
└── data/
    ├── database.db     # SQLite database
    ├── downloads/      # Downloaded audio files
    ├── transcripts/    # Generated transcripts
    └── exports/        # Generated exports
```

### Core Components

1. **NiceGUI Application (main.py)**
   - FastAPI-based web server
   - Real-time UI updates
   - WebSocket connections for progress
   - Route management

2. **RSS Feed Service**
   - Feed parsing and validation
   - Episode discovery and filtering
   - Date range selection

3. **Audio Download Service**
   - Concurrent download management
   - Progress tracking with real-time updates
   - Resume capability for interrupted downloads

4. **Transcription Service**
   - Parakeet MLX model integration
   - Batch processing capabilities
   - Progress reporting and error handling

5. **Job Queue System**
   - Background task management
   - Real-time progress updates via WebSocket
   - Job prioritization and scheduling

6. **Database Layer**
   - SQLite with proper indexing
   - Data models for podcasts, episodes, jobs
   - Transaction management

7. **Export System**
   - Template-based generation
   - Multiple format support (MD, PDF, EPUB)
   - Chronological ordering

8. **UI Components**
   - Responsive web interface
   - Real-time progress visualization
   - Interactive controls and forms

### 1. Project Structure

### 2. Database Schema (SQLite)
```
podcast-transcriber/
├── package.json
├── main.js                    # Electron main process
├── preload.js                 # Secure context bridge
├── src/
│   ├── renderer/              # Frontend (web app)
│   │   ├── index.html
│   │   ├── styles/
│   │   │   └── main.css
│   │   ├── js/
│   │   │   ├── app.js
│   │   │   ├── components/
│   │   │   │   ├── feed-input.js
│   │   │   │   ├── episode-list.js
│   │   │   │   ├── progress-tracker.js
│   │   │   │   └── export-panel.js
│   │   │   └── utils/
│   │   │       └── api.js
│   │   └── assets/
│   ├── main/                  # Backend (Node.js)
│   │   ├── server.js          # Express server
│   │   ├── database/
│   │   │   ├── db.js          # SQLite setup
│   │   │   └── models.js      # Data models
│   │   ├── services/
│   │   │   ├── rss-parser.js
│   │   │   ├── downloader.js
│   │   │   ├── transcriber.js
│   │   │   ├── cache-manager.js
│   │   │   ├── job-queue.js
│   │   │   └── export-manager.js
│   │   └── routes/
│   │       ├── feeds.js
│   │       ├── episodes.js
│   │       ├── jobs.js
│   │       └── exports.js
│   └── python/                # Transcription scripts
│       ├── parakeet_transcriber.py
│       ├── requirements.txt
│       └── utils.py
└── build/                     # Distribution files
```

### 2. Database Schema (SQLite)
```sql
-- podcast_feeds table
CREATE TABLE podcast_feeds (
    id TEXT PRIMARY KEY,
    url TEXT UNIQUE NOT NULL,
    title TEXT,
    description TEXT,
    last_updated DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- episodes table
CREATE TABLE episodes (
    id TEXT PRIMARY KEY,
    feed_id TEXT,
    title TEXT,
    description TEXT,
    audio_url TEXT,
    publish_date DATETIME,
    duration INTEGER,
    transcript_path TEXT,
    download_status TEXT DEFAULT 'pending',
    transcription_status TEXT DEFAULT 'pending',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (feed_id) REFERENCES podcast_feeds(id)
);

-- transcription_jobs table
CREATE TABLE transcription_jobs (
    id TEXT PRIMARY KEY,
    feed_url TEXT,
    episode_range_start INTEGER,
    episode_range_end INTEGER,
    status TEXT DEFAULT 'pending',
    progress REAL DEFAULT 0,
    estimated_time_remaining INTEGER,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    completed_at DATETIME
);

-- job_episodes junction table
CREATE TABLE job_episodes (
    job_id TEXT,
    episode_id TEXT,
    PRIMARY KEY (job_id, episode_id),
    FOREIGN KEY (job_id) REFERENCES transcription_jobs(id),
    FOREIGN KEY (episode_id) REFERENCES episodes(id)
);
```

### 3. Service Layer Architecture

#### RSSParser Service
- Parse RSS/Atom feeds
- Extract episode metadata
- Handle feed updates and new episodes
- Support for common podcast feed formats

#### AudioDownloader Service
- Concurrent download management
- Resume interrupted downloads
- Progress tracking per episode
- Disk space validation
- Audio format validation

#### TranscriptionEngine Service
- Abstract base class for transcription models
- Parakeet TDT implementation
- Queue management for batch processing
- Error handling and retry logic
- Progress callbacks

#### CacheManager Service
- File system organization
- Cache validation and integrity checks
- Cleanup policies
- Storage quota management

#### JobQueue Service
- Background job processing
- Priority queue implementation
- Progress aggregation
- Time estimation algorithms
- Cancellation support

#### ExportManager Service
- Markdown file generation
- PDF compilation with chapters
- EPUB creation with metadata
- Chronological ordering
- Template system for customization

### 4. UI/UX Design Principles

#### Main Interface
- Clean, minimal design following macOS Human Interface Guidelines
- Three-panel layout: Feed Input | Episode Selection | Progress/Export
- Native macOS controls and animations
- Dark mode support

#### Progress Tracking
- Real-time progress bars for downloads and transcriptions
- Detailed status messages
- Time estimation with confidence indicators
- Ability to pause/resume/cancel jobs

#### Error Handling
- Graceful error recovery
- User-friendly error messages
- Retry mechanisms with exponential backoff
- Detailed logs for troubleshooting

## Implementation Phases (NiceGUI + Python)

### Phase 1: Foundation & Setup (Week 1)
1. **Project Initialization**
   - Set up Python virtual environment
   - Install NiceGUI and core dependencies
   - Create project structure
   - Initialize SQLite database

2. **Basic NiceGUI Application**
   - Create main.py with NiceGUI app
   - Set up basic routing and navigation
   - Implement responsive layout
   - Add basic CSS styling

3. **Database Models**
   - Define SQLite schema
   - Create data models for podcasts, episodes, jobs
   - Implement database connection and basic operations

### Phase 2: Core Services (Weeks 2-3)
1. **RSS Feed Processing**
   - Implement RSS parser service
   - Create feed validation and episode discovery
   - Build episode listing UI component
   - Add database storage for feed data

2. **Audio Download System**
   - Implement concurrent audio downloader
   - Create progress tracking with NiceGUI timers
   - Add file management and validation
   - Implement resume capability

3. **Parakeet MLX Integration**
   - Set up Parakeet TDT model
   - Create transcription service wrapper
   - Implement audio preprocessing
   - Add basic transcription testing

### Phase 3: Job Processing & UI (Week 4)
1. **Background Job System**
   - Implement job queue with threading
   - Create real-time progress tracking
   - Add WebSocket updates for UI
   - Build job management interface

2. **Transcription Pipeline**
   - Integrate full transcription workflow
   - Add batch processing capabilities
   - Implement error handling and retry logic
   - Create transcript validation and storage

3. **Progress Monitoring**
   - Build real-time progress components
   - Add time estimation algorithms
   - Implement job cancellation
   - Create detailed status reporting

### Phase 4: Export & Polish (Weeks 5-6)
1. **Export System**
   - Implement Markdown generation
   - Add PDF compilation with WeasyPrint
   - Create EPUB generation with ebooklib
   - Build chronological chapter ordering

2. **UI Enhancement**
   - Polish NiceGUI interface design
   - Add responsive layouts and animations
   - Implement settings and preferences
   - Create comprehensive error handling

3. **Testing & Packaging**
   - End-to-end workflow testing
   - Performance optimization
   - Create standalone executable
   - Write user documentation

## Technical Considerations

### Performance
- Background processing for long-running tasks
- Efficient memory management for large audio files
- Concurrent operations with proper resource limits
- Progress persistence across app restarts

### Reliability
- Robust error handling and recovery
- Data integrity validation
- Atomic operations for critical data
- Comprehensive logging

### Extensibility
- Protocol-based transcription engine design
- Plugin architecture for future models
- Configurable export templates
- Modular service architecture

### Security & Privacy
- Local processing (no cloud dependencies)
- Secure file handling
- User data protection
- Minimal permissions required

## Dependencies

### System Requirements
- macOS 12+ with Apple Silicon (M1/M2/M3) for Parakeet MLX
- Python 3.9+ (required for MLX framework)
- 8GB+ RAM recommended (16GB for large podcast archives)
- 10GB+ free disk space for audio files and transcripts
- Internet connection for RSS feeds and model downloads

### Python Dependencies (requirements.txt)
```
# Core NiceGUI and web framework
nicegui>=1.4.0
fastapi>=0.104.0
uvicorn>=0.24.0

# Transcription and audio processing
mlx>=0.0.9
mlx-community>=0.0.1
librosa>=0.10.0
soundfile>=0.12.0
ffmpeg-python>=0.2.0

# RSS and web processing
feedparser>=6.0.10
requests>=2.31.0
beautifulsoup4>=4.12.0

# Database and data handling
sqlite3  # Built-in Python module
pandas>=2.1.0
numpy>=1.24.0

# Export functionality
markdown>=3.5.0
weasyprint>=60.0
ebooklib>=0.18
jinja2>=3.1.0

# Utilities
python-dateutil>=2.8.0
click>=8.1.0
tqdm>=4.66.0
pathlib  # Built-in Python module
threading  # Built-in Python module
queue  # Built-in Python module
```

## Risk Mitigation

### Technical Risks
- **Parakeet model integration complexity**: Create abstraction layer early
- **Large file handling**: Implement streaming and chunking
- **Memory usage**: Profile early and implement proper cleanup
- **Python runtime management**: Robust process management and error handling

### User Experience Risks
- **Long processing times**: Clear progress indication and time estimates
- **Complex configuration**: Smart defaults and guided setup
- **Error scenarios**: Comprehensive error handling and recovery options

## Success Metrics

### Functionality
- Successfully transcribe 95%+ of supported audio formats
- Handle feeds with 1000+ episodes efficiently
- Export quality matches manual transcription accuracy

### Performance
- App startup time < 2 seconds
- RSS feed parsing < 5 seconds for typical feeds
- Memory usage < 1GB during normal operation
- Transcription speed competitive with real-time

### User Experience
- Intuitive workflow requiring minimal user intervention
- Clear progress indication and accurate time estimates
- Robust error recovery without data loss
- Professional-quality export formats

This development plan provides a solid foundation for building a robust, extensible podcast transcription app that meets all specified requirements while maintaining simplicity and elegance.