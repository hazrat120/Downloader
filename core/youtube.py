"""YouTube metadata and queue integration manager."""

from __future__ import annotations

import logging
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import yt_dlp
from PyQt6.QtCore import QObject, QThread, pyqtSignal
from yt_dlp.utils import DownloadError

from db.database import DatabaseManager
from utils.constants import DB_PATH, STATUS_QUEUED
from utils.helpers import generate_id, get_filename_from_url

logger = logging.getLogger(__name__)

YDL_BASE_OPTIONS = {
    "quiet": True,
    "no_warnings": True,
}

YDL_INFO_OPTIONS = {
    "quiet": True,
    "no_warnings": True,
    "extract_flat": "in_playlist",
    "skip_download": True,
}


class _InfoFetchWorker(QThread):
    """Background worker thread for yt-dlp metadata extraction."""

    info_ready = pyqtSignal(dict)
    fetch_error = pyqtSignal(str)

    def __init__(self, url: str) -> None:
        """Initialize worker with target YouTube URL."""
        super().__init__()
        self.url = url

    def run(self) -> None:
        """Fetch info in worker thread and emit normalized payload."""
        try:
            payload = self._fetch_payload(self.url)
            self.info_ready.emit(payload)
        except DownloadError as error:
            self.fetch_error.emit(self._map_error_message(str(error)))
        except Exception as error:  # noqa: BLE001
            logger.error("Unexpected YouTube info fetch error: %s", error)
            self.fetch_error.emit(f"Failed to fetch YouTube info: {error}")

    def _fetch_payload(self, url: str) -> dict[str, Any]:
        """Fetch raw yt-dlp metadata and normalize into UI payload format."""
        with yt_dlp.YoutubeDL(YDL_INFO_OPTIONS) as ydl:
            info = ydl.extract_info(url, download=False)

        if info is None:
            raise DownloadError("Could not fetch video info. Check the URL.")
        if not isinstance(info, dict):
            raise DownloadError("Invalid URL or unsupported content.")

        info_type = info.get("_type")
        if info_type == "playlist":
            return self._build_playlist_payload(info)
        return self._build_video_payload(url, info)

    def _build_playlist_payload(self, info: dict[str, Any]) -> dict[str, Any]:
        """Build standardized playlist info payload."""
        entries: list[dict[str, Any]] = []
        for entry in info.get("entries", []) or []:
            if not isinstance(entry, dict):
                continue
            entries.append(
                {
                    "id": str(entry.get("id", "")),
                    "title": str(entry.get("title", "Unknown title")),
                    "url": str(entry.get("url", "")),
                    "duration": int(entry.get("duration") or 0),
                    "thumbnail": str(entry.get("thumbnail") or ""),
                }
            )

        return {
            "type": "playlist",
            "title": str(info.get("title", "Unknown playlist")),
            "url": str(info.get("webpage_url") or info.get("original_url") or ""),
            "entries": entries,
        }

    def _build_video_payload(self, url: str, flat_info: dict[str, Any]) -> dict[str, Any]:
        """Build standardized single-video info payload with format list."""
        with yt_dlp.YoutubeDL(YDL_BASE_OPTIONS) as ydl:
            detailed_info = ydl.extract_info(url, download=False)

        if not isinstance(detailed_info, dict):
            raise DownloadError("Could not parse video info.")

        formats: list[dict[str, Any]] = []
        for fmt in detailed_info.get("formats", []) or []:
            if not isinstance(fmt, dict):
                continue
            formats.append(
                {
                    "format_id": str(fmt.get("format_id", "")),
                    "ext": str(fmt.get("ext", "")),
                    "quality": str(fmt.get("format_note") or fmt.get("resolution") or ""),
                    "filesize": int(fmt.get("filesize") or 0),
                }
            )

        return {
            "type": "video",
            "title": str(detailed_info.get("title", flat_info.get("title", "Unknown video"))),
            "url": str(detailed_info.get("webpage_url") or url),
            "entries": [],
            "duration": int(detailed_info.get("duration") or 0),
            "formats": formats,
        }

    def _map_error_message(self, raw_error: str) -> str:
        """Map yt-dlp errors into user-friendly failure messages."""
        message = raw_error.lower()
        if "private video" in message or "private" in message:
            return "This video is private and cannot be accessed."
        if "sign in to confirm your age" in message or "age-restricted" in message:
            return "This video is age-restricted and cannot be fetched."
        if "unsupported url" in message or "invalid url" in message:
            return "Invalid YouTube URL."
        if "unable to download webpage" in message or "network" in message:
            return "Network error while contacting YouTube."
        return raw_error


class YouTubeManager(QObject):
    """Manage YouTube info fetching and queue entry creation."""

    info_fetched = pyqtSignal(dict)
    fetch_failed = pyqtSignal(str)
    download_progress = pyqtSignal(str, int, float)

    def __init__(
        self,
        queue_manager: Any | None = None,
        db_path: str = DB_PATH,
    ) -> None:
        """Initialize manager with optional queue integration and DB access."""
        super().__init__()
        self._queue_manager = queue_manager
        self._db_manager = DatabaseManager(db_path)
        self._info_worker: _InfoFetchWorker | None = None

    def fetch_info(self, url: str) -> None:
        """Fetch video or playlist metadata in a background QThread."""
        normalized_url = url.strip()
        if not normalized_url:
            self.fetch_failed.emit("Invalid YouTube URL.")
            return

        if self._info_worker is not None and self._info_worker.isRunning():
            self._info_worker.quit()
            self._info_worker.wait(1000)

        worker = _InfoFetchWorker(normalized_url)
        worker.info_ready.connect(self.info_fetched)
        worker.fetch_error.connect(self.fetch_failed)
        worker.finished.connect(worker.deleteLater)
        self._info_worker = worker
        worker.start()

    def download_video(self, url: str, save_path: str, format_id: str = "best") -> str:
        """Create a queue-compatible YouTube download entry and return its id."""
        normalized_url = url.strip()
        if not normalized_url:
            raise ValueError("Invalid YouTube URL.")

        filename = get_filename_from_url(normalized_url)
        if self._queue_manager is not None and hasattr(self._queue_manager, "add"):
            download_id = self._queue_manager.add(
                url=normalized_url,
                save_path=save_path,
                filename=filename,
                category="Video",
            )
            self._db_manager.update_download(
                download_id,
                {
                    "is_youtube": 1,
                    "youtube_title": filename,
                    "updated_at": datetime.now().isoformat(),
                },
            )
            return str(download_id)

        download_id = generate_id()
        created_at = datetime.now().isoformat()
        entry = {
            "id": download_id,
            "url": normalized_url,
            "filename": filename,
            "save_path": str(Path(save_path)),
            "status": STATUS_QUEUED,
            "speed": 0.0,
            "created_at": created_at,
            "updated_at": created_at,
            "category": "Video",
            "is_youtube": 1,
            "youtube_title": filename,
            "error_msg": f"Queued with format: {format_id}",
        }
        self._db_manager.add_download(entry)
        return download_id

    def _build_download_options(self, save_path: str) -> dict[str, Any]:
        """Build yt-dlp download options with ffmpeg-aware fallback."""
        options: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best[ext=webm]/best",
            "merge_output_format": "mp4",
            "outtmpl": str(Path(save_path) / "%(title)s.%(ext)s"),
        }
        if not shutil.which("ffmpeg"):
            options["format"] = "best[ext=mp4]/best"
            logger.warning("ffmpeg not found — falling back to single-stream format")
        return options


# END OF FILE
