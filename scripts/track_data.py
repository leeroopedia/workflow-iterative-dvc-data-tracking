#!/usr/bin/env python3
"""
Track data files and directories with DVC-style content-addressed caching.

This script implements the DVC data tracking workflow — the process behind
`dvc add`. It hashes files, stores them in a content-addressed cache, and
creates lightweight .dvc pointer files suitable for Git version control.

Usage:
    python scripts/track_data.py data/train.csv
    python scripts/track_data.py data/images/ --link-type symlink
    python scripts/track_data.py "data/*.csv" --glob
    python scripts/track_data.py data.csv --no-commit
    python scripts/track_data.py --help

Examples:
    # Track a single file
    python scripts/track_data.py model.pkl

    # Track a directory of images
    python scripts/track_data.py data/images/

    # Track multiple files with glob
    python scripts/track_data.py "data/*.parquet" --glob

    # Track without caching (hash only)
    python scripts/track_data.py large_file.bin --no-commit

    # Auto-stage .dvc files for git commit
    python scripts/track_data.py data.csv --autostage
"""

import argparse
import logging
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.pipeline import run_pipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("dvc-data-tracking")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "targets",
        nargs="+",
        help="File or directory paths to track. Supports glob patterns with --glob.",
    )
    parser.add_argument(
        "--workspace",
        "-w",
        default=None,
        help="Root of the DVC workspace (default: current directory).",
    )
    parser.add_argument(
        "--glob",
        action="store_true",
        default=False,
        help="Expand shell-style wildcard patterns in targets.",
    )
    parser.add_argument(
        "--no-commit",
        action="store_true",
        default=False,
        help="Compute hash but skip transferring to cache.",
    )
    parser.add_argument(
        "--autostage",
        action="store_true",
        default=False,
        help="Automatically run git add on .dvc and .gitignore files.",
    )
    parser.add_argument(
        "--cache-dir",
        default=None,
        help="Override the cache directory path (default: .dvc/cache).",
    )
    parser.add_argument(
        "--link-type",
        choices=["copy", "symlink", "hardlink", "reflink"],
        default="copy",
        help="Link type for workspace files after caching (default: copy).",
    )
    parser.add_argument(
        "--ignore",
        nargs="*",
        default=None,
        help="Glob patterns to exclude from directory hashing.",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        default=False,
        help="Enable debug-level logging.",
    )

    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    try:
        result = run_pipeline(
            targets=args.targets,
            workspace_root=args.workspace,
            glob=args.glob,
            no_commit=args.no_commit,
            autostage=args.autostage,
            cache_dir=args.cache_dir,
            link_type=args.link_type,
            ignore_patterns=args.ignore,
        )
    except FileNotFoundError as e:
        logger.error("Target not found: %s", e)
        return 1
    except ValueError as e:
        logger.error("Invalid input: %s", e)
        return 1
    except Exception as e:
        logger.error("Pipeline failed: %s", e)
        return 1

    # Print summary
    print("\n" + "=" * 60)
    print("Data Tracking Summary")
    print("=" * 60)

    for tr in result.tracked:
        status = "updated" if tr.target.already_tracked else "added"
        kind = "directory" if tr.target.is_directory else "file"
        print(
            f"  [{status}] {tr.target.path.name} ({kind})"
            f"  hash={tr.hash_result.hash_value[:12]}..."
            f"  size={tr.hash_result.size:,} bytes"
        )
        if tr.target.is_directory:
            print(f"           {tr.hash_result.nfiles} file(s)")

    print(f"\nTotal: {result.total_files} file(s), {result.total_bytes:,} bytes")

    if result.staging:
        print(f"\n{result.staging.message}")

    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
