"""Helper utilities for formatting and download metadata."""

import re
import uuid
from pathlib import Path
from urllib.parse import unquote, urlparse


def _format_number(value: float) -> str:
    """Return a compact numeric string with up to one decimal place."""
    formatted = f"{value:.1f}"
    return formatted[:-2] if formatted.endswith(".0") else formatted


def format_bytes(size: int) -> str:
    """Format a byte size into a human-readable string."""
    if size <= 0:
        return "0 B"

    units = ["B", "KB", "MB", "GB", "TB"]
    size_value = float(size)
    unit_index = 0
    while size_value >= 1024 and unit_index < len(units) - 1:
        size_value /= 1024
        unit_index += 1
    return f"{_format_number(size_value)} {units[unit_index]}"


def format_speed(bytes_per_sec: float) -> str:
    """Format a speed in bytes per second as a human-readable string."""
    if bytes_per_sec <= 0:
        return "0 B/s"
    return f"{format_bytes(int(bytes_per_sec))}/s"


def format_eta(seconds: int) -> str:
    """Format ETA seconds into a short human-readable duration."""
    if seconds <= 0:
        return "0s"

    hours, remainder = divmod(seconds, 3600)
    minutes, remaining_seconds = divmod(remainder, 60)

    if hours > 0:
        return f"{hours}h {minutes}m"
    if minutes > 0:
        return f"{minutes}m {remaining_seconds}s"
    return f"{remaining_seconds}s"


def get_filename_from_url(url: str) -> str:
    """Extract filename from URL or return a fallback name."""
    parsed_url = urlparse(url)
    filename = Path(unquote(parsed_url.path)).name
    return filename or "download"


def sanitize_filename(name: str) -> str:
    """Sanitize filename by removing illegal Windows and Linux characters."""
    cleaned_name = re.sub(r'[<>:"/\\|?*\x00-\x1F]', "_", name).strip().strip(".")
    return cleaned_name or "download"


def generate_id() -> str:
    """Generate and return a UUID4 string identifier."""
    return str(uuid.uuid4())


# END OF FILE
