# Media Renamer

Desktop application for automatically renaming media files (movies, TV shows, and anime) using TMDB API for metadata enrichment.

## Features

- **Automatic detection**: Uses GuessIt to parse filenames and identify media type
- **TMDB Integration**: Fetches accurate metadata (titles, years, episodes) from The Movie Database
- **Template-based renaming**: Customizable naming templates for movies, series, and anime
- **Watch folder**: Monitors directories for new files and renames automatically
- **Manual search**: Override automatic detection with manual search
- **Undo support**: Revert renames if needed
- **Brazilian Portuguese interface**

## Requirements

- Python 3.10+
- TMDB API key (free at https://www.themoviedb.org/settings/api)

## Installation

```bash
# Clone the repository
git clone https://github.com/YOUR_USERNAME/media-renamer.git
cd media-renamer

# Create virtual environment
python -m venv .venv

# Activate virtual environment
# Windows:
.venv\Scripts\activate
# Linux/Mac:
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

## Configuration

1. Get your free TMDB API key from https://www.themoviedb.org/settings/api
2. Open the application and go to Settings (Configurações)
3. Enter your API key
4. Customize naming templates if desired

## Usage

```bash
python main.py
```

### Basic Workflow

1. Select source folder (Pasta de origem)
2. Review detected files and metadata in the table
3. Click "Renomear" to rename files
4. Use "Desfazer" to revert if needed

### Watch Mode

1. Configure watch folder in Settings
2. Enable "Modo monitoramento"
3. New files are automatically renamed

## Project Structure

```
media-renamer/
├── main.py              # Entry point
├── requirements.txt     # Dependencies
├── config/              # Configuration files
│   └── settings.json    # User settings (not tracked)
├── core/                # Core business logic
│   ├── api_client.py    # TMDB API integration
│   ├── cache.py         # Caching system
│   ├── parser.py        # Filename parsing
│   └── renamer.py       # File renaming logic
├── ui/                  # User interface
│   ├── main_window.py   # Main window
│   ├── settings_dialog.py
│   ├── manual_search_dialog.py
│   └── components/
└── utils/               # Utilities
    ├── helpers.py
    ├── logger.py
    └── undo_manager.py
```

## License

MIT License
