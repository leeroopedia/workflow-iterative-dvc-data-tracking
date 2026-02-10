"""
Glob pattern expansion for target resolution.

Expands shell-style wildcard patterns (*, ?, []) into matching file paths.
This is the first sub-step of target resolution: the user may specify
patterns like "data/*.csv" which need to be expanded before resolution.

Mirrors: dvc/utils/glob_targets
"""

import glob as stdlib_glob
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


def expand_globs(
    patterns: list[str], workspace_root: Optional[str] = None
) -> list[str]:
    """Expand a list of glob patterns into matching file paths.

    Non-glob patterns (no wildcards) are passed through unchanged.
    Glob patterns are expanded relative to the workspace root.

    Args:
        patterns: List of file paths or glob patterns.
        workspace_root: Base directory for relative glob expansion.
            Defaults to the current working directory.

    Returns:
        List of expanded, deduplicated file paths.
    """
    root = Path(workspace_root) if workspace_root else Path.cwd()
    expanded: list[str] = []
    seen: set[str] = set()

    for pattern in patterns:
        if any(c in pattern for c in ("*", "?", "[")):
            search_pattern = pattern
            if not Path(pattern).is_absolute():
                search_pattern = str(root / pattern)

            matches = sorted(stdlib_glob.glob(search_pattern, recursive=True))
            if not matches:
                logger.warning("Glob pattern matched no files: %s", pattern)

            for match in matches:
                if match not in seen:
                    seen.add(match)
                    expanded.append(match)
        else:
            if pattern not in seen:
                seen.add(pattern)
                expanded.append(pattern)

    logger.debug("Expanded %d patterns into %d paths.", len(patterns), len(expanded))
    return expanded
