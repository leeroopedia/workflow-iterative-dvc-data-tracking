"""Tests for the content hashing module."""

import hashlib
import os
import tempfile
from pathlib import Path

import pytest

from src.hashing.hasher import compute_file_hash, compute_directory_hash, HashResult


@pytest.fixture
def temp_dir():
    """Create a temporary directory with test files."""
    with tempfile.TemporaryDirectory() as d:
        yield Path(d)


@pytest.fixture
def sample_file(temp_dir):
    """Create a sample file with known content."""
    path = temp_dir / "test.txt"
    path.write_text("hello world\n")
    return path


@pytest.fixture
def sample_dir(temp_dir):
    """Create a sample directory with multiple files."""
    data_dir = temp_dir / "data"
    data_dir.mkdir()
    (data_dir / "a.txt").write_text("file a\n")
    (data_dir / "b.txt").write_text("file b\n")
    sub = data_dir / "sub"
    sub.mkdir()
    (sub / "c.txt").write_text("file c\n")
    return data_dir


class TestComputeFileHash:
    def test_basic_hash(self, sample_file):
        result = compute_file_hash(str(sample_file))
        assert isinstance(result, HashResult)
        assert result.hash_algorithm == "md5"
        assert result.is_directory is False
        assert result.nfiles == 1
        assert result.size > 0

        # Verify the hash is correct
        expected = hashlib.md5(b"hello world\n").hexdigest()
        assert result.hash_value == expected

    def test_file_not_found(self):
        with pytest.raises(FileNotFoundError):
            compute_file_hash("/nonexistent/file.txt")

    def test_directory_raises(self, temp_dir):
        with pytest.raises(IsADirectoryError):
            compute_file_hash(str(temp_dir))

    def test_deterministic(self, sample_file):
        r1 = compute_file_hash(str(sample_file))
        r2 = compute_file_hash(str(sample_file))
        assert r1.hash_value == r2.hash_value


class TestComputeDirectoryHash:
    def test_basic_directory(self, sample_dir):
        result = compute_directory_hash(str(sample_dir))
        assert isinstance(result, HashResult)
        assert result.is_directory is True
        assert result.nfiles == 3
        assert result.size > 0
        assert len(result.entries) == 3

    def test_entries_sorted(self, sample_dir):
        result = compute_directory_hash(str(sample_dir))
        relpaths = [e.relpath for e in result.entries]
        assert relpaths == sorted(relpaths)

    def test_deterministic(self, sample_dir):
        r1 = compute_directory_hash(str(sample_dir))
        r2 = compute_directory_hash(str(sample_dir))
        assert r1.hash_value == r2.hash_value

    def test_ignore_patterns(self, sample_dir):
        result = compute_directory_hash(str(sample_dir), ignore_patterns=["*.txt"])
        # sub/c.txt also matches *.txt
        assert result.nfiles == 0

    def test_not_found(self):
        with pytest.raises(FileNotFoundError):
            compute_directory_hash("/nonexistent/dir")

    def test_not_a_directory(self, sample_file):
        with pytest.raises(NotADirectoryError):
            compute_directory_hash(str(sample_file))
