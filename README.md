# Pod2Pub

macOS Podcast Transcription App using NVIDIA Parakeet MLX

## Description

Pod2Pub is a macOS application that transcribes podcast archives using NVIDIA's Parakeet MLX model. It allows users to input RSS feeds, select download ranges, and export transcriptions to Markdown, PDF, or EPUB formats.

## Features

- RSS feed parsing for podcast discovery
- Audio downloading with progress tracking
- AI-powered transcription using Parakeet MLX
- Export to multiple formats (Markdown, PDF, EPUB)
- Modern web-based UI with NiceGUI
- Background job processing

## Installation

```bash
pdm install
```

## Usage

```bash
pdm run pod2pub
```

## Development

This project uses PDM for dependency management and follows the development plan outlined in `DEVELOPMENT_PLAN.md`.

## License

MIT License