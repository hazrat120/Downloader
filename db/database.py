"""SQLite database manager for downloads and settings."""

from __future__ import annotations

import logging
import sqlite3
from typing import Any

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Manage all SQLite operations for the application."""

    def __init__(self, db_path: str) -> None:
        """Initialize manager and create tables if they do not exist."""
        self.db_path = db_path
        self._create_tables()

    def _create_tables(self) -> None:
        """Create required database tables if they do not exist."""
        create_downloads_sql = """
            CREATE TABLE IF NOT EXISTS downloads (
                id TEXT PRIMARY KEY,
                url TEXT NOT NULL,
                filename TEXT NOT NULL,
                save_path TEXT NOT NULL,
                total_size INTEGER DEFAULT 0,
                downloaded INTEGER DEFAULT 0,
                status TEXT DEFAULT 'queued',
                speed REAL DEFAULT 0.0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                category TEXT DEFAULT 'General',
                is_youtube INTEGER DEFAULT 0,
                youtube_title TEXT,
                error_msg TEXT
            );
        """
        create_settings_sql = """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
        """

        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                conn.execute(create_downloads_sql)
                conn.execute(create_settings_sql)
                logger.info("Database tables ensured at path: %s", self.db_path)
        except sqlite3.Error as error:
            logger.error("Failed to create database tables: %s", error)

    def add_download(self, data: dict[str, Any]) -> bool:
        """Insert a new download record into the database."""
        query = """
            INSERT INTO downloads (
                id, url, filename, save_path, total_size, downloaded, status, speed,
                created_at, updated_at, category, is_youtube, youtube_title, error_msg
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        values = (
            data.get("id"),
            data.get("url"),
            data.get("filename"),
            data.get("save_path"),
            data.get("total_size", 0),
            data.get("downloaded", 0),
            data.get("status", "queued"),
            data.get("speed", 0.0),
            data.get("created_at"),
            data.get("updated_at"),
            data.get("category", "General"),
            data.get("is_youtube", 0),
            data.get("youtube_title"),
            data.get("error_msg"),
        )

        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                conn.execute(query, values)
                logger.debug("Added download record: %s", data.get("id"))
                return True
        except sqlite3.Error as error:
            logger.error("Failed to add download record: %s", error)
            return False

    def get_download(self, download_id: str) -> dict[str, Any] | None:
        """Fetch one download record by its identifier."""
        query = "SELECT * FROM downloads WHERE id = ?"
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(query, (download_id,))
                row = cursor.fetchone()
                return dict(row) if row else None
        except sqlite3.Error as error:
            logger.error("Failed to fetch download %s: %s", download_id, error)
            return None

    def get_all_downloads(self) -> list[dict[str, Any]]:
        """Fetch all download records ordered by creation time descending."""
        query = "SELECT * FROM downloads ORDER BY created_at DESC"
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(query)
                rows = cursor.fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as error:
            logger.error("Failed to fetch all downloads: %s", error)
            return []

    def update_download(self, download_id: str, updates: dict[str, Any]) -> bool:
        """Update one download record with provided field values."""
        if not updates:
            logger.warning("No updates provided for download: %s", download_id)
            return False

        columns = ", ".join(f"{key} = ?" for key in updates.keys())
        values = tuple(updates.values()) + (download_id,)
        query = f"UPDATE downloads SET {columns} WHERE id = ?"

        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(query, values)
                updated = cursor.rowcount > 0
                if not updated:
                    logger.warning("No download found to update: %s", download_id)
                return updated
        except sqlite3.Error as error:
            logger.error("Failed to update download %s: %s", download_id, error)
            return False

    def delete_download(self, download_id: str) -> bool:
        """Delete one download record by its identifier."""
        query = "DELETE FROM downloads WHERE id = ?"
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(query, (download_id,))
                deleted = cursor.rowcount > 0
                if deleted:
                    logger.debug("Deleted download record: %s", download_id)
                else:
                    logger.warning("No download found to delete: %s", download_id)
                return deleted
        except sqlite3.Error as error:
            logger.error("Failed to delete download %s: %s", download_id, error)
            return False

    def get_setting(self, key: str, default: str = "") -> str:
        """Fetch one setting value by key, returning default when missing."""
        query = "SELECT value FROM settings WHERE key = ?"
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(query, (key,))
                row = cursor.fetchone()
                return str(row["value"]) if row else default
        except sqlite3.Error as error:
            logger.error("Failed to fetch setting %s: %s", key, error)
            return default

    def set_setting(self, key: str, value: str) -> bool:
        """Insert or update one setting key-value pair."""
        query = """
            INSERT INTO settings (key, value)
            VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                conn.execute(query, (key, value))
                logger.debug("Set setting key: %s", key)
                return True
        except sqlite3.Error as error:
            logger.error("Failed to set setting %s: %s", key, error)
            return False

    def get_downloads_by_status(self, status: str) -> list[dict[str, Any]]:
        """Fetch all downloads that match a specific status value."""
        query = "SELECT * FROM downloads WHERE status = ? ORDER BY created_at DESC"
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(query, (status,))
                rows = cursor.fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as error:
            logger.error("Failed to fetch downloads by status %s: %s", status, error)
            return []


# END OF FILE
