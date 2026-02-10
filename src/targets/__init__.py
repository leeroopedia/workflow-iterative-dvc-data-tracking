"""Step 1: Resolve Targets — identify files and directories to track."""

from .resolver import find_targets, resolve_target, TargetInfo
from .glob_expander import expand_globs

__all__ = ["find_targets", "resolve_target", "TargetInfo", "expand_globs"]
