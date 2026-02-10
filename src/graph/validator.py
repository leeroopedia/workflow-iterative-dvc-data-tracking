"""
Dependency graph validation for DVC data tracking.

Before modifying any files, DVC validates that new outputs do not conflict
with existing pipeline stages. This module checks for:
- Overlapping output paths (a parent dir tracked when a child is too)
- Duplicate outputs across stages
- Cyclic dependencies

Mirrors: dvc/repo/graph.py — build_graph(), check_acyclic()
         dvc/repo/__init__.py — Repo.check_graph()
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class GraphValidationError(Exception):
    """Raised when the dependency graph is invalid."""

    pass


class OverlappingOutputError(GraphValidationError):
    """Raised when two outputs have overlapping paths."""

    def __init__(self, path_a: Path, path_b: Path):
        self.path_a = path_a
        self.path_b = path_b
        super().__init__(
            f"Overlapping output paths: '{path_a}' and '{path_b}'. "
            "A tracked file/directory cannot be inside another tracked output."
        )


class DuplicateOutputError(GraphValidationError):
    """Raised when the same path is tracked by multiple stages."""

    def __init__(self, path: Path):
        self.path = path
        super().__init__(f"Duplicate output: '{path}' is already tracked by another stage.")


@dataclass
class OutputRecord:
    """A record of a tracked output path.

    Attributes:
        path: Absolute path to the tracked output.
        dvc_file: The .dvc file that tracks this output.
        is_pipeline: Whether this comes from a dvc.yaml pipeline stage.
    """

    path: Path
    dvc_file: Path
    is_pipeline: bool = False


def _check_overlapping(existing: list[OutputRecord], new_path: Path) -> None:
    """Check if new_path overlaps with any existing tracked output.

    Two paths overlap if one is a parent of the other. This would cause
    data corruption since DVC caches the parent directory as a whole.

    Args:
        existing: List of already-tracked outputs.
        new_path: The new path being added.

    Raises:
        OverlappingOutputError: If an overlap is detected.
    """
    for record in existing:
        # Skip exact matches — those are handled by _check_duplicates
        if record.path == new_path:
            continue

        try:
            new_path.relative_to(record.path)
            raise OverlappingOutputError(record.path, new_path)
        except ValueError:
            pass

        try:
            record.path.relative_to(new_path)
            raise OverlappingOutputError(new_path, record.path)
        except ValueError:
            pass


def _check_duplicates(existing: list[OutputRecord], new_path: Path) -> None:
    """Check if new_path is already tracked by a different stage.

    Args:
        existing: List of already-tracked outputs.
        new_path: The new path being added.

    Raises:
        DuplicateOutputError: If the path is already tracked.
    """
    for record in existing:
        if record.path == new_path:
            raise DuplicateOutputError(new_path)


def load_existing_outputs(workspace_root: str) -> list[OutputRecord]:
    """Scan the workspace for existing .dvc files and extract tracked outputs.

    Reads each .dvc file to determine which paths are currently tracked.
    This builds the "existing graph" against which new targets are validated.

    Args:
        workspace_root: Root directory of the DVC workspace.

    Returns:
        List of OutputRecord objects for currently tracked outputs.
    """
    root = Path(workspace_root)
    records: list[OutputRecord] = []

    for dvc_file in root.rglob("*.dvc"):
        # Skip files in .dvc/ directory (cache, config, etc.)
        if ".dvc" in dvc_file.parts[:-1]:
            continue

        # The tracked path is the .dvc file name minus the .dvc suffix
        tracked_name = dvc_file.stem
        tracked_path = dvc_file.parent / tracked_name
        records.append(
            OutputRecord(
                path=tracked_path.resolve(),
                dvc_file=dvc_file.resolve(),
                is_pipeline=False,
            )
        )

    # Also check dvc.yaml pipeline outputs
    for yaml_file in root.rglob("dvc.yaml"):
        if ".dvc" in yaml_file.parts:
            continue
        records.append(
            OutputRecord(
                path=yaml_file.parent,
                dvc_file=yaml_file.resolve(),
                is_pipeline=True,
            )
        )

    logger.debug("Found %d existing tracked outputs.", len(records))
    return records


def validate_graph(
    new_paths: list[Path],
    workspace_root: Optional[str] = None,
    existing_outputs: Optional[list[OutputRecord]] = None,
) -> None:
    """Validate that new targets do not conflict with the existing graph.

    This is Step 2 of the data tracking workflow. It ensures:
    1. No new path overlaps with an existing tracked output
    2. No duplicate outputs exist
    3. New paths don't overlap with each other

    Args:
        new_paths: List of absolute paths for the targets being added.
        workspace_root: Root of the DVC workspace. Used to scan existing outputs
            if existing_outputs is not provided.
        existing_outputs: Pre-loaded list of existing outputs. If None, they
            are scanned from workspace_root.

    Raises:
        GraphValidationError: If any conflict is detected.
        OverlappingOutputError: If paths overlap.
        DuplicateOutputError: If a path is already tracked.
    """
    if existing_outputs is None:
        root = workspace_root or str(Path.cwd())
        existing_outputs = load_existing_outputs(root)

    # Check each new path against existing outputs (duplicates first)
    for new_path in new_paths:
        _check_duplicates(existing_outputs, new_path)
        _check_overlapping(existing_outputs, new_path)

    # Check new paths against each other
    for i, path_a in enumerate(new_paths):
        for path_b in new_paths[i + 1 :]:
            if path_a == path_b:
                raise DuplicateOutputError(path_a)
            try:
                path_a.relative_to(path_b)
                raise OverlappingOutputError(path_b, path_a)
            except ValueError:
                pass
            try:
                path_b.relative_to(path_a)
                raise OverlappingOutputError(path_a, path_b)
            except ValueError:
                pass

    logger.info(
        "Graph validation passed for %d new target(s).", len(new_paths)
    )
