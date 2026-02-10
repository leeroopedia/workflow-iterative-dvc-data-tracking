"""Tests for the dependency graph validation module."""

from pathlib import Path

import pytest

from src.graph.validator import (
    validate_graph,
    OverlappingOutputError,
    DuplicateOutputError,
    OutputRecord,
)


class TestValidateGraph:
    def test_no_conflicts(self, tmp_path):
        paths = [tmp_path / "a.csv", tmp_path / "b.csv"]
        # No existing outputs, should pass
        validate_graph(paths, existing_outputs=[])

    def test_duplicate_new_paths(self, tmp_path):
        path = tmp_path / "a.csv"
        with pytest.raises(DuplicateOutputError):
            validate_graph([path, path], existing_outputs=[])

    def test_overlapping_new_paths(self, tmp_path):
        parent = tmp_path / "data"
        child = tmp_path / "data" / "sub"
        with pytest.raises(OverlappingOutputError):
            validate_graph([parent, child], existing_outputs=[])

    def test_conflict_with_existing(self, tmp_path):
        existing = [
            OutputRecord(
                path=tmp_path / "data.csv",
                dvc_file=tmp_path / "data.csv.dvc",
            )
        ]
        with pytest.raises(DuplicateOutputError):
            validate_graph([tmp_path / "data.csv"], existing_outputs=existing)

    def test_overlapping_with_existing(self, tmp_path):
        existing = [
            OutputRecord(
                path=tmp_path / "data",
                dvc_file=tmp_path / "data.dvc",
            )
        ]
        with pytest.raises(OverlappingOutputError):
            validate_graph([tmp_path / "data" / "sub"], existing_outputs=existing)
