"""
Target resolution for DVC data tracking.

Resolves user-provided file/directory paths into absolute workspace locations.
For each target, determines whether it already has an existing .dvc tracking
file or needs a new one created.

Mirrors: dvc/repo/add.py — find_targets(), get_or_create_stage()
"""

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Union

from .glob_expander import expand_globs

logger = logging.getLogger(__name__)


@dataclass
class TargetInfo:
    """Information about a resolved tracking target.

    Attributes:
        path: Absolute path to the file or directory being tracked.
        dvc_file: Path to the associated .dvc metafile.
        is_directory: Whether the target is a directory.
        already_tracked: Whether a .dvc file already exists for this target.
        size_bytes: Size of the target in bytes (0 for directories until computed).
    """

    path: Path
    dvc_file: Path
    is_directory: bool
    already_tracked: bool
    size_bytes: int = 0


def _compute_dvc_file_path(target: Path) -> Path:
    """Compute the .dvc metafile path for a given target.

    The .dvc file lives alongside the target with a .dvc extension appended.
    For example: data/train.csv -> data/train.csv.dvc

    Args:
        target: Absolute path to the target file or directory.

    Returns:
        Path to the corresponding .dvc file.
    """
    return target.parent / (target.name + ".dvc")


def resolve_target(
    target_path: str, workspace_root: Optional[str] = None
) -> TargetInfo:
    """Resolve a single target path into a TargetInfo.

    Takes a user-provided path (relative or absolute) and resolves it against
    the workspace root. Checks whether the target already has a .dvc file.

    Args:
        target_path: File or directory path provided by the user.
        workspace_root: Root of the DVC workspace. Defaults to cwd.

    Returns:
        TargetInfo with resolved paths and tracking status.

    Raises:
        FileNotFoundError: If the target does not exist on disk.
    """
    root = Path(workspace_root) if workspace_root else Path.cwd()
    absolute = Path(target_path)
    if not absolute.is_absolute():
        absolute = (root / target_path).resolve()

    if not absolute.exists():
        raise FileNotFoundError(f"Target does not exist: {absolute}")

    dvc_file = _compute_dvc_file_path(absolute)
    is_dir = absolute.is_dir()
    already_tracked = dvc_file.exists()

    size = 0
    if not is_dir:
        size = absolute.stat().st_size

    logger.info(
        "Resolved target: %s (dir=%s, tracked=%s)", absolute, is_dir, already_tracked
    )

    return TargetInfo(
        path=absolute,
        dvc_file=dvc_file,
        is_directory=is_dir,
        already_tracked=already_tracked,
        size_bytes=size,
    )


def find_targets(
    targets: Union[str, list[str]],
    glob: bool = False,
    workspace_root: Optional[str] = None,
) -> list[TargetInfo]:
    """Resolve multiple targets, optionally expanding glob patterns.

    This is the main entry point for Step 1 of the data tracking workflow.
    It normalises the target list, optionally expands glob patterns, and
    resolves each target into a TargetInfo.

    Args:
        targets: A single path or list of paths to track.
        glob: If True, expand shell-style wildcard patterns.
        workspace_root: Root of the DVC workspace. Defaults to cwd.

    Returns:
        List of TargetInfo objects for each resolved target.

    Raises:
        ValueError: If no targets remain after expansion.
        FileNotFoundError: If any target does not exist.
    """
    if isinstance(targets, str):
        targets = [targets]

    if glob:
        targets = expand_globs(targets, workspace_root=workspace_root)

    if not targets:
        raise ValueError("No targets found after expansion.")

    resolved = []
    for t in targets:
        info = resolve_target(t, workspace_root=workspace_root)
        resolved.append(info)

    logger.info("Resolved %d target(s) for tracking.", len(resolved))
    return resolved
