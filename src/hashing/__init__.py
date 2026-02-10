"""Step 3: Compute Content Hash — hash files/directories for content-addressed storage."""

from .hasher import compute_file_hash, compute_directory_hash, HashResult

__all__ = ["compute_file_hash", "compute_directory_hash", "HashResult"]
