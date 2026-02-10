"""
DVC metafile (.dvc file) creation and updating.

Writes .dvc pointer files that record the content hash, file size, and
relative path for tracked data. These lightweight YAML files are committed
to Git while the actual data lives in the cache.

A .dvc file looks like:
    outs:
    - md5: d8e8fca2dc0f896fd7cb4cb0031ba249
      size: 12345
      hash: md5
      path: data.csv

Mirrors: dvc/dvcfile.py — SingleStageFile.dump()
         dvc/stage/serialize.py — to_single_stage_file()
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

# DVC metafile schema version
SCHEMA_VERSION = "2.0"


@dataclass
class DvcMetafile:
    """Represents a .dvc pointer file.

    Attributes:
        path: Path to the .dvc file.
        outs: List of output definitions (hash, size, path).
        md5: Hash of the .dvc file content itself (for change detection).
    """

    path: Path
    outs: list[dict[str, Any]] = field(default_factory=list)
    md5: Optional[str] = None


def _format_output_entry(
    rel_path: str,
    hash_value: str,
    size: int,
    nfiles: Optional[int] = None,
    hash_algorithm: str = "md5",
    is_directory: bool = False,
) -> dict[str, Any]:
    """Format a single output entry for the .dvc file.

    Args:
        rel_path: Relative path to the tracked file/directory.
        hash_value: Content hash hex digest.
        size: Total size in bytes.
        nfiles: Number of files (for directories).
        hash_algorithm: Hash algorithm used.
        is_directory: Whether this output is a directory.

    Returns:
        Dictionary representing the output entry in .dvc format.
    """
    entry: dict[str, Any] = {}
    entry[hash_algorithm] = hash_value
    entry["size"] = size
    if is_directory and nfiles is not None:
        entry["nfiles"] = nfiles
    entry["hash"] = hash_algorithm
    entry["path"] = rel_path
    return entry


class DvcMetafileWriter:
    """Writes and updates .dvc metafiles.

    The writer creates YAML .dvc files that serve as pointers from Git
    to the cached data. It also manages .gitignore entries to prevent
    Git from tracking the raw data.

    Args:
        workspace_root: Root of the DVC workspace.
    """

    def __init__(self, workspace_root: str):
        self.workspace_root = Path(workspace_root)

    def _to_yaml_string(self, data: dict[str, Any]) -> str:
        """Serialize a dictionary to YAML string.

        Uses a simple YAML serializer to avoid external dependencies.
        Output follows DVC's YAML conventions.

        Args:
            data: Dictionary to serialize.

        Returns:
            YAML-formatted string.
        """
        lines: list[str] = []
        for key, value in data.items():
            if isinstance(value, list):
                lines.append(f"{key}:")
                for item in value:
                    if isinstance(item, dict):
                        first = True
                        for k, v in item.items():
                            prefix = "- " if first else "  "
                            first = False
                            lines.append(f"  {prefix}{k}: {v}")
                    else:
                        lines.append(f"  - {item}")
            else:
                lines.append(f"{key}: {value}")
        return "\n".join(lines) + "\n"

    def write(
        self,
        target_path: str,
        hash_value: str,
        size: int,
        hash_algorithm: str = "md5",
        nfiles: Optional[int] = None,
        is_directory: bool = False,
    ) -> DvcMetafile:
        """Write a .dvc metafile for a tracked target.

        Creates or updates the .dvc file alongside the tracked file.
        Also updates .gitignore to exclude the tracked file from Git.

        Args:
            target_path: Absolute path to the tracked file or directory.
            hash_value: Content hash hex digest.
            size: Total size in bytes.
            hash_algorithm: Hash algorithm used.
            nfiles: Number of files (for directories).
            is_directory: Whether the target is a directory.

        Returns:
            DvcMetafile object representing the written file.
        """
        target = Path(target_path)
        dvc_file_path = target.parent / (target.name + ".dvc")
        rel_path = target.name

        out_entry = _format_output_entry(
            rel_path=rel_path,
            hash_value=hash_value,
            size=size,
            nfiles=nfiles,
            hash_algorithm=hash_algorithm,
            is_directory=is_directory,
        )

        dvc_data: dict[str, Any] = {"outs": [out_entry]}

        yaml_content = self._to_yaml_string(dvc_data)
        dvc_file_path.write_text(yaml_content)

        logger.info("Wrote metafile: %s", dvc_file_path)

        # Update .gitignore
        self._update_gitignore(target)

        return DvcMetafile(path=dvc_file_path, outs=[out_entry])

    def _update_gitignore(self, target: Path) -> None:
        """Add the tracked file to .gitignore.

        Prevents Git from tracking the raw data file. The .gitignore
        entry uses a path relative to the .gitignore file's directory.

        Args:
            target: Path to the tracked file or directory.
        """
        gitignore_path = target.parent / ".gitignore"
        entry = "/" + target.name

        existing_entries: set[str] = set()
        if gitignore_path.exists():
            existing_entries = set(gitignore_path.read_text().strip().splitlines())

        if entry not in existing_entries:
            with open(gitignore_path, "a") as f:
                if existing_entries and not gitignore_path.read_text().endswith("\n"):
                    f.write("\n")
                f.write(entry + "\n")
            logger.info("Updated .gitignore: added %s", entry)
