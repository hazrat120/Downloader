"""Application-wide constants for SwiftGet."""

from pathlib import Path

APP_NAME = "SwiftGet"
APP_VERSION = "1.0.0"
DB_PATH = "swiftget.db"
DEFAULT_SAVE_PATH = Path.home() / "Downloads"
DEFAULT_CHUNK_SIZE = 1024 * 1024  # 1MB
MAX_THREADS = 8
PROGRESS_UPDATE_INTERVAL = 500  # milliseconds
DB_SAVE_INTERVAL = 2  # seconds

STATUS_QUEUED = "queued"
STATUS_DOWNLOADING = "downloading"
STATUS_PAUSED = "paused"
STATUS_COMPLETED = "completed"
STATUS_FAILED = "failed"

# END OF FILE
