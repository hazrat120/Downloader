# SwiftGet

SwiftGet is a local desktop download manager built with Python and PyQt6.  
It supports standard HTTP downloads with queue management, progress tracking, pause/resume controls, and YouTube download workflows.

## 1) What The App Does

- Downloads files from direct URLs with queue-based management.
- Shows per-download progress, speed, ETA, and status.
- Supports pausing, resuming, retrying, and cancelling downloads.
- Provides YouTube video and playlist download integration.
- Runs fully locally as a desktop GUI app.

## 2) Requirements

- Python `3.11+`
- `pip`
- Python packages from `requirements.txt` (for example, PyQt6, requests, yt-dlp)

Install dependencies:

```bash
pip install -r requirements.txt
```

## 3) Run From Source

From the project root:

```bash
python main.py
```

## 4) Build The Executable

Use PyInstaller directly:

```bash
pyinstaller \
  --onefile \
  --windowed \
  --name "SwiftGet" \
  --icon "assets/icons/app.ico" \
  --add-data "assets:assets" \
  main.py
```

### PyInstaller Flags Explained

- `--onefile`: Packages everything into one executable file.
- `--windowed`: Prevents opening a console window for this GUI app.
- `--name "SwiftGet"`: Sets the executable output name.
- `--icon "assets/icons/app.ico"`: Uses the specified icon for the executable.
- `--add-data "assets:assets"`: Copies the local `assets` folder into the bundled app data.
- `main.py`: Entry-point script for building the app.

Or run the helper script:

```bash
python build.py
```

## 5) Folder Structure Overview

```text
downloader/
├── main.py
├── build.py
├── core/
├── ui/
├── db/
├── utils/
├── assets/
│   └── icons/
├── requirements.txt
└── README.md
```

# END OF FILE
