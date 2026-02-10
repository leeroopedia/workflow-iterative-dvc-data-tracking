"""Step 6: Stage Git Changes — auto-stage .dvc files and .gitignore for commit."""

from .git_staging import GitStager, StagingResult

__all__ = ["GitStager", "StagingResult"]
