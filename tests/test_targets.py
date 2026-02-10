"""Tests for the target resolution module."""

import os
import tempfile
from pathlib import Path

import pytest

from src.targets.resolver import find_targets, resolve_target, TargetInfo
from src.targets.glob_expander import expand_globs


@pytest.fixture
def workspace(tmp_path):
    """Create a workspace with sample files."""
    (tmp_path / "data.csv").write_text("a,b\n1,2\n")
    (tmp_path / "model.pkl").write_bytes(b"\x00\x01\x02")
    data_dir = tmp_path / "images"
    data_dir.mkdir()
    (data_dir / "img1.png").write_bytes(b"PNG")
    (data_dir / "img2.png").write_bytes(b"PNG")
    return tmp_path


class TestResolveTarget:
    def test_resolve_file(self, workspace):
        info = resolve_target("data.csv", workspace_root=str(workspace))
        assert isinstance(info, TargetInfo)
        assert info.is_directory is False
        assert info.already_tracked is False
        assert info.size_bytes > 0

    def test_resolve_directory(self, workspace):
        info = resolve_target("images", workspace_root=str(workspace))
        assert info.is_directory is True

    def test_already_tracked(self, workspace):
        # Create a .dvc file
        (workspace / "data.csv.dvc").write_text("outs:\n- path: data.csv\n")
        info = resolve_target("data.csv", workspace_root=str(workspace))
        assert info.already_tracked is True

    def test_not_found(self, workspace):
        with pytest.raises(FileNotFoundError):
            resolve_target("nonexistent.csv", workspace_root=str(workspace))


class TestFindTargets:
    def test_single_target(self, workspace):
        results = find_targets("data.csv", workspace_root=str(workspace))
        assert len(results) == 1

    def test_multiple_targets(self, workspace):
        results = find_targets(
            ["data.csv", "model.pkl"], workspace_root=str(workspace)
        )
        assert len(results) == 2

    def test_glob_expansion(self, workspace):
        results = find_targets("*.csv", glob=True, workspace_root=str(workspace))
        assert len(results) == 1
        assert results[0].path.name == "data.csv"

    def test_empty_after_expansion(self, workspace):
        with pytest.raises(ValueError):
            find_targets("*.xyz", glob=True, workspace_root=str(workspace))


class TestExpandGlobs:
    def test_no_wildcards(self, workspace):
        result = expand_globs(["data.csv"], workspace_root=str(workspace))
        assert result == ["data.csv"]

    def test_with_wildcards(self, workspace):
        result = expand_globs(["*.csv"], workspace_root=str(workspace))
        assert len(result) == 1
        assert result[0].endswith("data.csv")

    def test_deduplication(self, workspace):
        result = expand_globs(
            ["data.csv", "data.csv"], workspace_root=str(workspace)
        )
        assert len(result) == 1
