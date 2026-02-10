#!/usr/bin/env python3
"""
Inspect the DVC cache contents.

Utility script to examine what's stored in the content-addressed cache,
verify cache integrity, and display storage statistics.

Usage:
    python scripts/inspect_cache.py
    python scripts/inspect_cache.py --cache-dir .dvc/cache
    python scripts/inspect_cache.py --verify
    python scripts/inspect_cache.py --help
"""

import argparse
import hashlib
import logging
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("cache-inspector")


def inspect_cache(cache_dir: str, verify: bool = False) -> None:
    """Inspect cache contents and optionally verify integrity.

    Args:
        cache_dir: Path to the cache directory.
        verify: If True, re-hash each cached file to verify integrity.
    """
    cache_path = Path(cache_dir)
    files_dir = cache_path / "files" / "md5"

    if not files_dir.exists():
        print(f"Cache directory not found: {files_dir}")
        print("No data has been cached yet.")
        return

    total_files = 0
    total_bytes = 0
    corrupted = 0

    print(f"\nCache location: {cache_path.resolve()}")
    print("-" * 50)

    for prefix_dir in sorted(files_dir.iterdir()):
        if not prefix_dir.is_dir():
            continue
        for cached_file in sorted(prefix_dir.iterdir()):
            if not cached_file.is_file():
                continue

            total_files += 1
            size = cached_file.stat().st_size
            total_bytes += size

            expected_hash = prefix_dir.name + cached_file.name
            status = "OK"

            if verify:
                h = hashlib.md5()
                with open(cached_file, "rb") as f:
                    while True:
                        chunk = f.read(2**20)
                        if not chunk:
                            break
                        h.update(chunk)
                actual_hash = h.hexdigest()
                if actual_hash != expected_hash:
                    status = "CORRUPTED"
                    corrupted += 1

            print(f"  {expected_hash}  {size:>12,} bytes  {status}")

    print("-" * 50)
    print(f"Total: {total_files} file(s), {total_bytes:,} bytes")

    if verify:
        if corrupted:
            print(f"\nWARNING: {corrupted} corrupted file(s) detected!")
        else:
            print("\nAll cache entries verified OK.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--cache-dir",
        default=".dvc/cache",
        help="Path to the cache directory (default: .dvc/cache).",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        default=False,
        help="Re-hash cached files to verify integrity.",
    )

    args = parser.parse_args()
    inspect_cache(args.cache_dir, verify=args.verify)
    return 0


if __name__ == "__main__":
    sys.exit(main())
