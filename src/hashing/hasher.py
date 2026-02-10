"""
Content hashing for DVC data tracking.

Computes content-addressable hashes for files and directories. Files are
hashed individually using MD5. Directories are hashed by computing a manifest
of all contained files and their individual hashes, then hashing that manifest.

Mirrors: dvc/output.py — Output.save(), Output._build(), Output._get_hash_meta()
         Uses dvc_data.hashfile.build.build and dvc_data.hashfile.hash under the hood.
"""

import hashlib
import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# Default hash algorithm matches DVC's default
DEFAULT_ALGORITHM = "md5"
CHUNK_SIZE = 2**20  # 1 MiB read chunks


@dataclass
class FileHashEntry:
    """Hash information for a single file within a directory.

    Attributes:
        relpath: Relative path within the directory.
        hash_value: Hex digest of the file content.
        size: File size in bytes.
    """

    relpath: str
    hash_value: str
    size: int


@dataclass
class HashResult:
    """Result of a content hash computation.

    Attributes:
        hash_value: The hex digest of the content.
        hash_algorithm: Algorithm used (e.g. 'md5').
        size: Total size in bytes.
        nfiles: Number of files (1 for single files, N for directories).
        is_directory: Whether this hash represents a directory.
        entries: Individual file entries (populated only for directories).
    """

    hash_value: str
    hash_algorithm: str = DEFAULT_ALGORITHM
    size: int = 0
    nfiles: int = 1
    is_directory: bool = False
    entries: list[FileHashEntry] = field(default_factory=list)


def _hash_file_content(path: Path, algorithm: str = DEFAULT_ALGORITHM) -> tuple[str, int]:
    """Compute the hash of a single file's content.

    Reads the file in chunks to handle large files without excessive memory use.

    Args:
        path: Path to the file.
        algorithm: Hash algorithm name (default: md5).

    Returns:
        Tuple of (hex_digest, file_size_bytes).
    """
    h = hashlib.new(algorithm)
    size = 0
    with open(path, "rb") as f:
        while True:
            chunk = f.read(CHUNK_SIZE)
            if not chunk:
                break
            h.update(chunk)
            size += len(chunk)
    return h.hexdigest(), size


def compute_file_hash(
    path: str, algorithm: str = DEFAULT_ALGORITHM
) -> HashResult:
    """Compute the content hash for a single file.

    Args:
        path: Path to the file to hash.
        algorithm: Hash algorithm to use.

    Returns:
        HashResult with the computed hash and metadata.

    Raises:
        FileNotFoundError: If the file does not exist.
        IsADirectoryError: If the path points to a directory.
    """
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {path}")
    if file_path.is_dir():
        raise IsADirectoryError(
            f"Expected a file but got a directory: {path}. "
            "Use compute_directory_hash() for directories."
        )

    hash_value, size = _hash_file_content(file_path, algorithm)
    logger.info("Hashed file: %s -> %s (%d bytes)", path, hash_value, size)

    return HashResult(
        hash_value=hash_value,
        hash_algorithm=algorithm,
        size=size,
        nfiles=1,
        is_directory=False,
    )


def compute_directory_hash(
    path: str,
    algorithm: str = DEFAULT_ALGORITHM,
    ignore_patterns: Optional[list[str]] = None,
) -> HashResult:
    """Compute the content hash for a directory.

    Recursively hashes all files in the directory, then computes a manifest
    hash from the sorted list of (relative_path, hash) pairs. This matches
    DVC's approach where a directory hash is the hash of its file manifest.

    Files matching ignore_patterns (from .dvcignore) are excluded.

    Args:
        path: Path to the directory to hash.
        algorithm: Hash algorithm to use.
        ignore_patterns: List of glob patterns to exclude.

    Returns:
        HashResult with the computed hash and per-file entries.

    Raises:
        FileNotFoundError: If the directory does not exist.
        NotADirectoryError: If the path is not a directory.
    """
    dir_path = Path(path)
    if not dir_path.exists():
        raise FileNotFoundError(f"Directory not found: {path}")
    if not dir_path.is_dir():
        raise NotADirectoryError(f"Expected a directory: {path}")

    ignore_patterns = ignore_patterns or []
    entries: list[FileHashEntry] = []
    total_size = 0

    for root, _dirs, files in os.walk(dir_path):
        for fname in sorted(files):
            file_path = Path(root) / fname
            relpath = str(file_path.relative_to(dir_path))

            # Skip ignored patterns
            if _should_ignore(relpath, ignore_patterns):
                logger.debug("Ignoring file: %s", relpath)
                continue

            hash_value, size = _hash_file_content(file_path, algorithm)
            entries.append(FileHashEntry(relpath=relpath, hash_value=hash_value, size=size))
            total_size += size

    # Sort entries by relative path for deterministic manifest
    entries.sort(key=lambda e: e.relpath)

    # Compute manifest hash: hash of the JSON-serialized entries
    manifest = json.dumps(
        [{"relpath": e.relpath, "md5": e.hash_value, "size": e.size} for e in entries],
        sort_keys=True,
    )
    manifest_hash = hashlib.new(algorithm, manifest.encode()).hexdigest()

    logger.info(
        "Hashed directory: %s -> %s (%d files, %d bytes)",
        path,
        manifest_hash,
        len(entries),
        total_size,
    )

    return HashResult(
        hash_value=manifest_hash,
        hash_algorithm=algorithm,
        size=total_size,
        nfiles=len(entries),
        is_directory=True,
        entries=entries,
    )


def _should_ignore(relpath: str, patterns: list[str]) -> bool:
    """Check if a relative path matches any ignore pattern.

    Args:
        relpath: Relative path to check.
        patterns: List of glob-style patterns.

    Returns:
        True if the path should be ignored.
    """
    import fnmatch

    for pattern in patterns:
        if fnmatch.fnmatch(relpath, pattern):
            return True
    return False
