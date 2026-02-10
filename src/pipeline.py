"""
Data Tracking Pipeline Orchestrator

Orchestrates the complete 6-step DVC data tracking workflow:
1. Resolve Targets — identify files/directories to track
2. Validate Dependency Graph — ensure no conflicts
3. Compute Content Hash — hash file contents
4. Transfer to Cache — move data to content-addressed storage
5. Create/Update DVC Metafile — write .dvc pointer files
6. Stage Git Changes — auto-stage for git commit

This module ties together all individual steps into a cohesive pipeline.

Mirrors: dvc/repo/add.py — add()
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .targets import find_targets, TargetInfo
from .graph import validate_graph
from .hashing import compute_file_hash, compute_directory_hash, HashResult
from .cache import CacheManager, CacheConfig, TransferResult
from .metafile import DvcMetafileWriter, DvcMetafile
from .scm import GitStager, StagingResult

logger = logging.getLogger(__name__)


@dataclass
class TrackingResult:
    """Result of tracking a single target through the full pipeline.

    Attributes:
        target: The resolved target information.
        hash_result: Content hash computation result.
        transfer_result: Cache transfer result.
        metafile: The written .dvc metafile.
    """

    target: TargetInfo
    hash_result: HashResult
    transfer_result: TransferResult
    metafile: DvcMetafile


@dataclass
class PipelineResult:
    """Result of the complete data tracking pipeline.

    Attributes:
        tracked: List of per-target tracking results.
        staging: Git staging result.
        total_files: Total number of files transferred to cache.
        total_bytes: Total bytes transferred.
    """

    tracked: list[TrackingResult] = field(default_factory=list)
    staging: Optional[StagingResult] = None
    total_files: int = 0
    total_bytes: int = 0


def run_pipeline(
    targets: list[str],
    workspace_root: Optional[str] = None,
    glob: bool = False,
    no_commit: bool = False,
    autostage: bool = False,
    cache_dir: Optional[str] = None,
    link_type: str = "copy",
    ignore_patterns: Optional[list[str]] = None,
) -> PipelineResult:
    """Execute the complete DVC data tracking pipeline.

    This is the main entry point that orchestrates all 6 steps of the
    data tracking workflow.

    Args:
        targets: List of file/directory paths to track.
        workspace_root: Root of the DVC workspace. Defaults to cwd.
        glob: If True, expand shell-style wildcard patterns in targets.
        no_commit: If True, skip the cache transfer step (Step 4).
        autostage: If True, automatically run git add on .dvc files.
        cache_dir: Override the default cache directory path.
        link_type: Cache link type: "copy", "symlink", "hardlink", or "reflink".
        ignore_patterns: Glob patterns to exclude from directory hashing.

    Returns:
        PipelineResult with details of all operations performed.

    Raises:
        FileNotFoundError: If any target does not exist.
        ValueError: If no targets are provided.
        GraphValidationError: If targets conflict with existing outputs.
    """
    from .cache.manager import LinkType

    root = workspace_root or str(Path.cwd())
    result = PipelineResult()

    # ── Step 1: Resolve Targets ──────────────────────────────────────
    logger.info("Step 1/6: Resolving targets...")
    resolved_targets = find_targets(targets, glob=glob, workspace_root=root)
    logger.info("Resolved %d target(s).", len(resolved_targets))

    # ── Step 2: Validate Dependency Graph ────────────────────────────
    logger.info("Step 2/6: Validating dependency graph...")
    new_paths = [t.path for t in resolved_targets]
    validate_graph(new_paths, workspace_root=root)
    logger.info("Graph validation passed.")

    # ── Setup cache manager and metafile writer ──────────────────────
    cache_config = CacheConfig(
        cache_dir=cache_dir or ".dvc/cache",
        link_type=LinkType(link_type),
    )
    cache_manager = CacheManager(root, config=cache_config)
    metafile_writer = DvcMetafileWriter(root)
    git_stager = GitStager(root, autostage=autostage)

    # ── Process each target through Steps 3-5 ────────────────────────
    for target in resolved_targets:
        # Step 3: Compute Content Hash
        logger.info("Step 3/6: Computing hash for %s...", target.path.name)
        if target.is_directory:
            hash_result = compute_directory_hash(
                str(target.path), ignore_patterns=ignore_patterns
            )
        else:
            hash_result = compute_file_hash(str(target.path))

        # Step 4: Transfer to Cache
        if no_commit:
            logger.info("Step 4/6: Skipped (--no-commit).")
            transfer_result = TransferResult(
                hash_value=hash_result.hash_value,
                cache_path=Path(""),
            )
        else:
            logger.info("Step 4/6: Transferring to cache...")
            if target.is_directory:
                transfer_result = cache_manager.transfer_directory(
                    str(target.path), hash_result
                )
            else:
                transfer_result = cache_manager.transfer_file(
                    str(target.path), hash_result
                )

        result.total_files += transfer_result.files_transferred
        result.total_bytes += transfer_result.bytes_transferred

        # Step 5: Create/Update DVC Metafile
        logger.info("Step 5/6: Writing metafile for %s...", target.path.name)
        metafile = metafile_writer.write(
            target_path=str(target.path),
            hash_value=hash_result.hash_value,
            size=hash_result.size,
            hash_algorithm=hash_result.hash_algorithm,
            nfiles=hash_result.nfiles if target.is_directory else None,
            is_directory=target.is_directory,
        )

        # Register files for git staging
        git_stager.track_file(str(metafile.path))
        gitignore = target.path.parent / ".gitignore"
        if gitignore.exists():
            git_stager.track_file(str(gitignore))

        result.tracked.append(
            TrackingResult(
                target=target,
                hash_result=hash_result,
                transfer_result=transfer_result,
                metafile=metafile,
            )
        )

    # ── Step 6: Stage Git Changes ────────────────────────────────────
    logger.info("Step 6/6: Staging git changes...")
    result.staging = git_stager.stage()

    logger.info(
        "Data tracking complete: %d target(s), %d file(s), %d bytes.",
        len(result.tracked),
        result.total_files,
        result.total_bytes,
    )

    return result
