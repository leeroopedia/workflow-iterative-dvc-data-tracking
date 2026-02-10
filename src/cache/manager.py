"""
Cache management for DVC data tracking.

Transfers data from the workspace into the local cache directory using
content-addressed storage. Files are stored at paths derived from their
content hash, enabling deduplication and efficient version switching.

The transfer mechanism depends on the configured link type:
- reflink (copy-on-write, preferred where supported)
- hardlink
- symlink
- copy (fallback)

Mirrors: dvc/cachemgr.py — CacheManager
         dvc/output.py — Output.add(), Output.commit(), Output.checkout()
"""

import logging
import os
import shutil
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

from ..hashing.hasher import HashResult, FileHashEntry

logger = logging.getLogger(__name__)


class LinkType(str, Enum):
    """Supported link types for cache-to-workspace connections."""

    REFLINK = "reflink"
    HARDLINK = "hardlink"
    SYMLINK = "symlink"
    COPY = "copy"


@dataclass
class CacheConfig:
    """Configuration for the cache manager.

    Attributes:
        cache_dir: Path to the cache directory (default: .dvc/cache).
        link_type: Preferred link type for workspace files.
        files_subdir: Subdirectory within cache for content-addressed files.
    """

    cache_dir: str = ".dvc/cache"
    link_type: LinkType = LinkType.COPY
    files_subdir: str = "files/md5"


@dataclass
class TransferResult:
    """Result of a cache transfer operation.

    Attributes:
        hash_value: Content hash of the transferred data.
        cache_path: Path where data is stored in cache.
        files_transferred: Number of files transferred.
        bytes_transferred: Total bytes transferred.
        link_type_used: Actual link type used for workspace restoration.
    """

    hash_value: str
    cache_path: Path
    files_transferred: int = 0
    bytes_transferred: int = 0
    link_type_used: LinkType = LinkType.COPY


class CacheManager:
    """Manages the DVC content-addressed cache.

    The cache stores files at paths derived from their content hash:
        .dvc/cache/files/md5/ab/cd1234...

    This enables deduplication — identical files across versions share
    the same cache entry.

    Args:
        workspace_root: Root of the DVC workspace.
        config: Cache configuration. Defaults to standard DVC layout.
    """

    def __init__(
        self,
        workspace_root: str,
        config: Optional[CacheConfig] = None,
    ):
        self.workspace_root = Path(workspace_root)
        self.config = config or CacheConfig()
        self.cache_dir = self.workspace_root / self.config.cache_dir
        self.files_dir = self.cache_dir / self.config.files_subdir

    def _get_cache_path(self, hash_value: str) -> Path:
        """Compute the cache storage path for a given hash.

        DVC uses a two-level directory structure: the first two characters
        of the hash form a subdirectory.

        Args:
            hash_value: Content hash hex digest.

        Returns:
            Full path where the content should be stored in cache.
        """
        return self.files_dir / hash_value[:2] / hash_value[2:]

    def _ensure_cache_dir(self, cache_path: Path) -> None:
        """Create cache directories as needed."""
        cache_path.parent.mkdir(parents=True, exist_ok=True)

    def _link_to_workspace(
        self, cache_path: Path, workspace_path: Path, link_type: LinkType
    ) -> LinkType:
        """Create a link from cache to workspace.

        Tries the preferred link type and falls back to copy on failure.

        Args:
            cache_path: Source path in the cache.
            workspace_path: Destination path in the workspace.
            link_type: Preferred link type.

        Returns:
            The actual link type used.
        """
        if workspace_path.exists() or workspace_path.is_symlink():
            workspace_path.unlink()

        workspace_path.parent.mkdir(parents=True, exist_ok=True)

        if link_type == LinkType.REFLINK:
            try:
                import subprocess

                subprocess.check_call(
                    ["cp", "--reflink=always", str(cache_path), str(workspace_path)],
                    stderr=subprocess.DEVNULL,
                )
                return LinkType.REFLINK
            except (subprocess.CalledProcessError, FileNotFoundError):
                logger.debug("Reflink not supported, falling back to copy.")

        if link_type == LinkType.HARDLINK:
            try:
                os.link(str(cache_path), str(workspace_path))
                return LinkType.HARDLINK
            except OSError:
                logger.debug("Hardlink failed, falling back to copy.")

        if link_type == LinkType.SYMLINK:
            try:
                os.symlink(str(cache_path), str(workspace_path))
                return LinkType.SYMLINK
            except OSError:
                logger.debug("Symlink failed, falling back to copy.")

        # Fallback: copy
        shutil.copy2(str(cache_path), str(workspace_path))
        return LinkType.COPY

    def transfer_file(
        self, source_path: str, hash_result: HashResult
    ) -> TransferResult:
        """Transfer a single file from workspace to cache.

        Copies the file content into the cache at its hash-derived path,
        then replaces the workspace file with a link to the cache.

        Args:
            source_path: Current path of the file in workspace.
            hash_result: Pre-computed hash result for this file.

        Returns:
            TransferResult with details of the operation.
        """
        source = Path(source_path)
        cache_path = self._get_cache_path(hash_result.hash_value)

        if not cache_path.exists():
            self._ensure_cache_dir(cache_path)
            shutil.copy2(str(source), str(cache_path))
            # Make cache file read-only
            os.chmod(str(cache_path), 0o444)
            logger.info("Cached: %s -> %s", source_path, cache_path)
        else:
            logger.info("Already in cache: %s", hash_result.hash_value)

        # Replace workspace file with link
        link_used = self._link_to_workspace(
            cache_path, source, self.config.link_type
        )

        return TransferResult(
            hash_value=hash_result.hash_value,
            cache_path=cache_path,
            files_transferred=1,
            bytes_transferred=hash_result.size,
            link_type_used=link_used,
        )

    def transfer_directory(
        self, source_path: str, hash_result: HashResult
    ) -> TransferResult:
        """Transfer a directory's contents from workspace to cache.

        Each file within the directory is individually cached at its own
        hash-derived path. The directory structure in the workspace is
        then recreated with links to cached files.

        Args:
            source_path: Current path of the directory in workspace.
            hash_result: Pre-computed hash result with per-file entries.

        Returns:
            TransferResult with aggregate transfer details.
        """
        source = Path(source_path)
        total_bytes = 0
        total_files = 0

        for entry in hash_result.entries:
            file_source = source / entry.relpath
            file_cache_path = self._get_cache_path(entry.hash_value)

            if not file_cache_path.exists():
                self._ensure_cache_dir(file_cache_path)
                shutil.copy2(str(file_source), str(file_cache_path))
                os.chmod(str(file_cache_path), 0o444)

            total_bytes += entry.size
            total_files += 1

        # Relink directory files from cache
        link_used = self.config.link_type
        for entry in hash_result.entries:
            file_workspace = source / entry.relpath
            file_cache = self._get_cache_path(entry.hash_value)
            link_used = self._link_to_workspace(
                file_cache, file_workspace, self.config.link_type
            )

        logger.info(
            "Cached directory: %s (%d files, %d bytes)",
            source_path,
            total_files,
            total_bytes,
        )

        # Also cache the manifest hash (the directory object)
        manifest_cache = self._get_cache_path(hash_result.hash_value)
        if not manifest_cache.exists():
            self._ensure_cache_dir(manifest_cache)
            import json

            manifest_data = json.dumps(
                [
                    {"relpath": e.relpath, "md5": e.hash_value, "size": e.size}
                    for e in hash_result.entries
                ],
                sort_keys=True,
                indent=2,
            )
            manifest_cache.write_text(manifest_data)
            os.chmod(str(manifest_cache), 0o444)

        return TransferResult(
            hash_value=hash_result.hash_value,
            cache_path=self.files_dir,
            files_transferred=total_files,
            bytes_transferred=total_bytes,
            link_type_used=link_used,
        )
