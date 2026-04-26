"""Video metadata and download manager powered by yt-dlp."""

from __future__ import annotations

import logging
import re
import shutil
from pathlib import Path
from typing import Any

import yt_dlp
from PyQt6.QtCore import QObject, QThread, pyqtSignal
from yt_dlp.utils import DownloadError

from db.database import DatabaseManager
from utils.constants import DB_PATH

logger = logging.getLogger(__name__)

PLATFORM_PATTERNS = {
    "youtube": r"(youtube\.com|youtu\.be)",
    "facebook": r"(facebook\.com|fb\.watch|fb\.com)",
    "instagram": r"(instagram\.com|instagr\.am)",
    "tiktok": r"(tiktok\.com|vm\.tiktok\.com)",
    "twitter": r"(twitter\.com|x\.com|t\.co)",
    "vimeo": r"vimeo\.com",
    "dailymotion": r"dailymotion\.com",
    "twitch": r"twitch\.tv",
    "reddit": r"(reddit\.com|v\.redd\.it)",
    "linkedin": r"linkedin\.com",
    "pinterest": r"pinterest\.com",
    "soundcloud": r"soundcloud\.com",
    "bandcamp": r"bandcamp\.com",
    "rumble": r"rumble\.com",
    "odysee": r"odysee\.com",
    "bilibili": r"bilibili\.com",
    "generic": r".*",
}

YDL_INFO_OPTIONS = {
    "quiet": True,
    "no_warnings": True,
    "extract_flat": "in_playlist",
    "skip_download": True,
}


def detect_platform(url: str) -> str:
    """Detect which platform a URL belongs to."""
    for platform, pattern in PLATFORM_PATTERNS.items():
        if re.search(pattern, url, re.IGNORECASE):
            return platform
    return "generic"


def get_ffmpeg_executable() -> str | None:
    """Return ffmpeg executable path from PATH or common winget location."""
    direct_path = shutil.which("ffmpeg")
    if direct_path:
        return direct_path

    local_app_data = Path.home() / "AppData" / "Local"
    package_root = local_app_data / "Microsoft" / "WinGet" / "Packages"
    if not package_root.exists():
        return None

    for package_dir in package_root.glob("Gyan.FFmpeg_*"):
        binary_path = package_dir / "ffmpeg-8.1-full_build" / "bin" / "ffmpeg.exe"
        if binary_path.exists():
            return str(binary_path)
        for fallback in package_dir.rglob("ffmpeg.exe"):
            return str(fallback)
    return None


class _InfoFetchWorker(QThread):
    """Background metadata worker for video/playlist URL inspection."""

    info_ready = pyqtSignal(dict)
    fetch_error = pyqtSignal(str)

    def __init__(self, url: str) -> None:
        """Store URL and initialize worker thread."""
        super().__init__()
        self.url = url

    def run(self) -> None:
        """Fetch metadata and emit normalized payload."""
        try:
            payload = self._fetch_payload(self.url)
            self.info_ready.emit(payload)
        except DownloadError as error:
            self.fetch_error.emit(str(error))
        except Exception as error:  # noqa: BLE001
            self.fetch_error.emit(f"Failed to fetch video info: {error}")

    def _fetch_payload(self, url: str) -> dict[str, Any]:
        """Build dialog-ready payload for video or playlist."""
        with yt_dlp.YoutubeDL(YDL_INFO_OPTIONS) as ydl:
            info = ydl.extract_info(url, download=False)
        if info is None:
            raise DownloadError("Could not fetch video info. Check the URL.")
        if not isinstance(info, dict):
            raise DownloadError("Invalid URL or unsupported content.")

        if info.get("_type") == "playlist":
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
                "url": str(info.get("webpage_url") or url),
                "entries": entries,
            }

        formats: list[dict[str, Any]] = []
        for fmt in info.get("formats", []) or []:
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
            "title": str(info.get("title", "Unknown video")),
            "url": str(info.get("webpage_url") or url),
            "entries": [],
            "duration": int(info.get("duration") or 0),
            "thumbnail": str(info.get("thumbnail") or ""),
            "formats": formats,
        }


class VideoDownloadManager(QObject):
    """Manage metadata fetch and direct yt-dlp downloads."""

    info_fetched = pyqtSignal(dict)
    fetch_failed = pyqtSignal(str)
    download_progress = pyqtSignal(str, int, float)

    def __init__(self) -> None:
        """Initialize manager state and dependency status."""
        super().__init__()
        self.current_video_id = ""
        self.ffmpeg_path = get_ffmpeg_executable()
        self.ffmpeg_available = self.ffmpeg_path is not None
        if not self.ffmpeg_available:
            logger.warning(
                "ffmpeg not found. High-quality merged downloads disabled. "
                "Install ffmpeg from https://ffmpeg.org/download.html"
            )
        self.db = DatabaseManager(DB_PATH)
        self._info_worker: _InfoFetchWorker | None = None

    def fetch_info(self, url: str) -> None:
        """Fetch URL metadata in a background worker thread."""
        if self._info_worker is not None and self._info_worker.isRunning():
            self._info_worker.quit()
            self._info_worker.wait(1000)
        self._info_worker = _InfoFetchWorker(url.strip())
        self._info_worker.info_ready.connect(self.info_fetched)
        self._info_worker.fetch_error.connect(self.fetch_failed)
        self._info_worker.finished.connect(self._info_worker.deleteLater)
        self._info_worker.start()

    def download_video(self, url: str, save_path: Path, format_choice: str, video_id: str) -> None:
        """Download a single video with the specified format."""
        self.current_video_id = video_id
        ydl_opts = self._get_ydl_opts(format_choice, save_path, self._progress_hook, url)
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
        except yt_dlp.utils.DownloadError as error:
            self._handle_download_error(str(error))

    def _get_ydl_opts(
        self,
        format_choice: str,
        save_path: Path,
        progress_hook: Any,
        url: str = "",
    ) -> dict[str, Any]:
        """Build yt-dlp options based on selected format and system capabilities."""
        has_ffmpeg = self.ffmpeg_available
        format_map = {
            "best_mp4": (
                "bestvideo[ext=mp4][vcodec^=avc]+bestaudio[ext=m4a]/bestvideo[ext=mp4]+bestaudio/"
                "best[ext=mp4]/best"
                if has_ffmpeg
                else "best[ext=mp4]/best"
            ),
            "1080p": (
                "bestvideo[height<=1080][ext=mp4][vcodec^=avc]+bestaudio[ext=m4a]/"
                "bestvideo[height<=1080]+bestaudio/best[height<=1080]"
                if has_ffmpeg
                else "best[height<=1080][ext=mp4]/best[height<=1080]/best"
            ),
            "720p": (
                "bestvideo[height<=720][ext=mp4][vcodec^=avc]+bestaudio[ext=m4a]/"
                "bestvideo[height<=720]+bestaudio/best[height<=720]"
                if has_ffmpeg
                else "best[height<=720][ext=mp4]/best[height<=720]/best"
            ),
            "480p": (
                "bestvideo[height<=480][ext=mp4][vcodec^=avc]+bestaudio[ext=m4a]/"
                "bestvideo[height<=480]+bestaudio/best[height<=480]"
                if has_ffmpeg
                else "best[height<=480][ext=mp4]/best[height<=480]/best"
            ),
            "360p": "best[height<=360][ext=mp4]/best[height<=360]/best",
            "mp3": "bestaudio/best",
            "m4a": "bestaudio[ext=m4a]/bestaudio/best",
            "wav": "bestaudio/best",
            "webm": "bestvideo[ext=webm]+bestaudio[ext=webm]/best[ext=webm]/best",
        }
        fmt = format_map.get(format_choice, format_map["best_mp4"])
        options: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "format": fmt,
            "outtmpl": str(save_path / "%(title)s.%(ext)s"),
            "progress_hooks": [progress_hook],
            "retries": 5,
            "fragment_retries": 5,
            "ignoreerrors": False,
            "nocheckcertificate": False,
            "geo_bypass": True,
            "http_headers": {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
            },
        }
        if format_choice == "mp3":
            options["postprocessors"] = [
                {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "320"}
            ]
        elif format_choice == "m4a":
            options["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "m4a"}]
        elif format_choice == "wav":
            options["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "wav"}]

        if has_ffmpeg and format_choice not in {"mp3", "m4a", "wav"}:
            options["merge_output_format"] = "mp4"

        cookies_path = self.db.get_setting("cookies_path", "")
        if cookies_path and Path(cookies_path).exists():
            options["cookiefile"] = cookies_path
        options = self._apply_platform_overrides(options, detect_platform(url), url)
        return options

    def _apply_platform_overrides(
        self,
        options: dict[str, Any],
        platform: str,
        _url: str,
    ) -> dict[str, Any]:
        """Apply platform-specific yt-dlp options."""
        if platform == "facebook":
            options["http_headers"].update({"Cookie": "", "Referer": "https://www.facebook.com/"})
            options["format"] = "best[ext=mp4]/best"
        elif platform == "instagram":
            options["http_headers"].update({"Cookie": "", "Referer": "https://www.instagram.com/"})
        elif platform == "tiktok":
            options["http_headers"].update(
                {"User-Agent": "TikTok 26.2.0 rv:262018 (iPhone; iOS 14.4.2; en_US) Cronet"}
            )
        elif platform == "twitter":
            options["format"] = "best[ext=mp4]/best"
        elif platform == "reddit":
            options["format"] = "bestvideo[ext=mp4]+bestaudio/best[ext=mp4]/best"
        elif platform == "twitch":
            options["format"] = "best"
        elif platform == "soundcloud":
            options["format"] = "bestaudio/best"
            options["postprocessors"] = [
                {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "320"}
            ]
        return options

    def _progress_hook(self, data: dict[str, Any]) -> None:
        """Emit progress updates to UI subscribers."""
        if data.get("status") == "downloading":
            downloaded = int(data.get("downloaded_bytes") or 0)
            total = int(data.get("total_bytes") or data.get("total_bytes_estimate") or 0)
            speed = float(data.get("speed") or 0.0)
            percent = int((downloaded / total) * 100) if total > 0 else 0
            self.download_progress.emit(self.current_video_id, percent, speed)
        elif data.get("status") == "finished":
            self.download_progress.emit(self.current_video_id, 100, 0.0)

    def _handle_download_error(self, error_msg: str) -> None:
        """Map download errors to user-friendly fetch_failed signal."""
        lowered = error_msg.lower()
        if "sign in" in lowered or "age" in lowered:
            self.fetch_failed.emit("This video is age-restricted or requires login.")
        elif "private" in lowered:
            self.fetch_failed.emit("This video is private.")
        else:
            self.fetch_failed.emit(f"Download failed: {error_msg}")


# END OF FILE
