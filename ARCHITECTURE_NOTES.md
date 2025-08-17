# Architecture Notes

## Framework Decision: CustomTkinter vs NiceGUI

### Current Implementation
The application is currently implemented using **CustomTkinter** instead of the originally planned **NiceGUI** framework.

### Rationale for CustomTkinter

1. **Native Desktop Experience**: CustomTkinter provides a more native desktop application feel, which is appropriate for a macOS podcast transcription tool.

2. **Simpler Deployment**: No need for web server components or browser dependencies - the app runs as a standalone desktop application.

3. **Better File System Integration**: Direct access to file dialogs, drag-and-drop, and native OS integration without browser security restrictions.

4. **Performance**: Lower memory footprint and faster startup compared to web-based solutions.

5. **Offline Operation**: Completely offline operation without any web server dependencies.

### Current Architecture

```
pod2pub/
├── main.py                    # Application entry point
├── config/
│   └── settings.py           # Configuration management
├── models/
│   └── database.py           # SQLAlchemy models and database management
├── services/
│   ├── rss_parser.py         # RSS feed parsing
│   ├── audio_downloader.py   # Audio file downloading
│   └── transcription_engine.py # Parakeet MLX transcription
├── ui/
│   └── main_window.py        # CustomTkinter main window
└── utils/
    └── logger.py             # Logging utilities
```

### Key Features Implemented

- ✅ RSS feed parsing and episode listing
- ✅ Audio file downloading with progress tracking
- ✅ Parakeet MLX transcription with local model caching
- ✅ SQLite database storage for episodes and transcriptions
- ✅ Export functionality to text files
- ✅ Comprehensive error handling and user feedback
- ✅ Episode selection with range selection support
- ✅ Real-time progress tracking for all operations

### Migration Considerations

If a future migration to NiceGUI is desired:

1. **Service Layer**: The entire service layer (RSS parser, downloader, transcription engine) can be reused without changes.

2. **Database Models**: SQLAlchemy models are framework-agnostic and can be reused.

3. **Configuration**: Settings management is independent of UI framework.

4. **UI Logic**: The main window logic would need to be rewritten, but the underlying business logic remains the same.

### Conclusion

The CustomTkinter implementation successfully delivers all required functionality with a clean, native desktop experience. The framework choice aligns well with the application's purpose as a local, offline podcast transcription tool.