"""
Git staging automation for DVC data tracking.

After creating or updating .dvc files and .gitignore entries, this module
stages those changes for the next Git commit. It implements the SCM context
pattern: batch tracking of changed files and auto-staging via git add.

Mirrors: dvc/repo/scm_context.py — SCMContext, track_changed_files()
"""

import logging
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class StagingResult:
    """Result of a Git staging operation.

    Attributes:
        files_staged: List of files staged via git add.
        autostage: Whether auto-staging was enabled.
        message: User-facing message about what to do next.
    """

    files_staged: list[str] = field(default_factory=list)
    autostage: bool = False
    message: str = ""


class GitStager:
    """Manages Git staging of DVC-related files.

    Collects files that need to be staged (.dvc files, .gitignore) and
    either auto-stages them or prompts the user with the appropriate
    git add command.

    Args:
        workspace_root: Root of the Git/DVC workspace.
        autostage: If True, automatically run git add. If False, print
            instructions for the user.
    """

    def __init__(self, workspace_root: str, autostage: bool = False):
        self.workspace_root = Path(workspace_root)
        self.autostage = autostage
        self._files_to_track: set[str] = set()

    def track_file(self, path: str) -> None:
        """Register a file for Git staging.

        Args:
            path: Path to a file that needs to be staged.
        """
        self._files_to_track.add(str(Path(path).resolve()))

    def track_files(self, paths: list[str]) -> None:
        """Register multiple files for Git staging.

        Args:
            paths: List of file paths to stage.
        """
        for p in paths:
            self.track_file(p)

    def _is_git_repo(self) -> bool:
        """Check if the workspace is a Git repository."""
        try:
            subprocess.run(
                ["git", "rev-parse", "--git-dir"],
                cwd=str(self.workspace_root),
                capture_output=True,
                check=True,
            )
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            return False

    def _git_add(self, files: list[str]) -> bool:
        """Run git add on the specified files.

        Args:
            files: List of absolute file paths to stage.

        Returns:
            True if git add succeeded, False otherwise.
        """
        if not files:
            return True

        try:
            subprocess.run(
                ["git", "add"] + files,
                cwd=str(self.workspace_root),
                capture_output=True,
                check=True,
            )
            return True
        except subprocess.CalledProcessError as e:
            logger.warning("git add failed: %s", e.stderr.decode().strip())
            return False

    def stage(self) -> StagingResult:
        """Stage all tracked files.

        If autostage is enabled, runs git add on all tracked files.
        Otherwise, returns a message with the git add command for
        the user to run manually.

        Returns:
            StagingResult with details of the operation.
        """
        if not self._files_to_track:
            return StagingResult(message="No files to stage.")

        files = sorted(self._files_to_track)

        if not self._is_git_repo():
            logger.info("Not a Git repository. Skipping Git staging.")
            return StagingResult(
                files_staged=[],
                autostage=False,
                message="Not a Git repository. No files were staged.",
            )

        if self.autostage:
            success = self._git_add(files)
            if success:
                logger.info("Auto-staged %d file(s).", len(files))
                self._files_to_track.clear()
                return StagingResult(
                    files_staged=files,
                    autostage=True,
                    message=f"Auto-staged {len(files)} file(s).",
                )
            else:
                # Build manual command as fallback
                rel_paths = [
                    str(Path(f).relative_to(self.workspace_root))
                    for f in files
                ]
                cmd = "git add " + " ".join(rel_paths)
                return StagingResult(
                    files_staged=[],
                    autostage=True,
                    message=f"Auto-staging failed. Run manually:\n\t{cmd}",
                )
        else:
            rel_paths = []
            for f in files:
                try:
                    rel_paths.append(
                        str(Path(f).relative_to(self.workspace_root))
                    )
                except ValueError:
                    rel_paths.append(f)

            cmd = "git add " + " ".join(rel_paths)
            message = (
                f"To track the changes with git, run:\n\n\t{cmd}\n\n"
                "To enable auto staging, run:\n\n"
                "\tdvc config core.autostage true"
            )
            logger.info(message)
            self._files_to_track.clear()
            return StagingResult(
                files_staged=[],
                autostage=False,
                message=message,
            )
