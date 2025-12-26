"""Tests for core ClaudeCodeMover functionality."""

import json
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from ccmv.core import ClaudeCodeMover, ConflictResolution, MoveResult


class TestClaudeCodeMover:
    """Tests for ClaudeCodeMover class."""

    @pytest.fixture
    def temp_claude_dir(self, tmp_path):
        """Create a temporary Claude directory structure."""
        claude_dir = tmp_path / ".claude"
        claude_dir.mkdir()

        # Create subdirectories
        (claude_dir / "projects").mkdir()
        (claude_dir / "todos").mkdir()
        (claude_dir / "file-history").mkdir()

        # Create history.jsonl
        history_file = claude_dir / "history.jsonl"
        history_file.write_text("")

        return claude_dir

    @pytest.fixture
    def mover_with_mock_dir(self, temp_claude_dir):
        """Create a mover with mocked Claude directory."""
        mover = ClaudeCodeMover(dry_run=False, verbose=False)
        mover._claude_dir = temp_claude_dir
        return mover

    def test_init_defaults(self):
        """Test default initialization."""
        mover = ClaudeCodeMover()
        assert mover.dry_run is False
        assert mover.verbose is False

    def test_init_with_options(self):
        """Test initialization with options."""
        mover = ClaudeCodeMover(dry_run=True, verbose=True)
        assert mover.dry_run is True
        assert mover.verbose is True

    def test_get_claude_data_info_no_data(self, mover_with_mock_dir, tmp_path):
        """Test getting info for a directory with no Claude data."""
        test_dir = tmp_path / "test-project"
        test_dir.mkdir()

        info = mover_with_mock_dir.get_claude_data_info(test_dir)

        assert info.exists is False
        assert info.session_count == 0
        assert info.total_size == 0

    def test_get_claude_data_info_with_data(self, mover_with_mock_dir, tmp_path):
        """Test getting info for a directory with Claude data."""
        test_dir = tmp_path / "test-project"
        test_dir.mkdir()

        # Create mock Claude data
        encoded_path = f"-{str(test_dir).replace('/', '-').lstrip('-')}"
        projects_dir = mover_with_mock_dir._claude_dir / "projects" / encoded_path
        projects_dir.mkdir(parents=True)

        # Create a session file
        session_file = projects_dir / "test-session.jsonl"
        session_file.write_text('{"type": "user", "message": "hello"}\n')

        info = mover_with_mock_dir.get_claude_data_info(test_dir)

        assert info.exists is True
        assert info.session_count == 1
        assert info.total_size > 0

    def test_move_same_source_and_dest(self, mover_with_mock_dir, tmp_path):
        """Test that moving to same location fails."""
        test_dir = tmp_path / "test-project"
        test_dir.mkdir()

        result = mover_with_mock_dir.move(test_dir, test_dir)

        assert result.success is False
        assert "same" in result.errors[0].lower()

    def test_move_creates_result(self, mover_with_mock_dir, tmp_path):
        """Test that move creates a proper result object."""
        source = tmp_path / "source-project"
        source.mkdir()
        dest = tmp_path / "dest-project"

        result = mover_with_mock_dir.move(source, dest)

        assert isinstance(result, MoveResult)
        assert result.source == source.resolve()
        assert result.destination == dest.resolve()

    def test_dry_run_no_changes(self, mover_with_mock_dir, tmp_path):
        """Test that dry run doesn't make actual changes."""
        mover_with_mock_dir.dry_run = True

        source = tmp_path / "source"
        source.mkdir()
        dest = tmp_path / "dest"

        # Create some Claude data for source
        encoded = f"-{str(source.resolve()).replace('/', '-').lstrip('-')}"
        projects_dir = mover_with_mock_dir._claude_dir / "projects" / encoded
        projects_dir.mkdir(parents=True)
        (projects_dir / "session.jsonl").write_text('{"test": true}\n')

        result = mover_with_mock_dir.move(source, dest)

        assert result.dry_run is True
        # Source directory should still exist
        assert source.exists()
        # Destination should not be created
        assert not dest.exists()
        # Original Claude data should still exist at old location
        assert projects_dir.exists()


class TestConflictResolution:
    """Tests for conflict resolution options."""

    def test_conflict_resolution_values(self):
        """Test that all conflict resolution options are available."""
        assert ConflictResolution.ABORT.value == "abort"
        assert ConflictResolution.CLEAN.value == "clean"
        assert ConflictResolution.MERGE.value == "merge"
        assert ConflictResolution.SKIP.value == "skip"


class TestMoveResult:
    """Tests for MoveResult dataclass."""

    def test_move_result_defaults(self):
        """Test MoveResult default values."""
        result = MoveResult(
            success=True,
            source=Path("/source"),
            destination=Path("/dest"),
        )

        assert result.success is True
        assert result.directories_moved == []
        assert result.files_updated == []
        assert result.sessions_updated == 0
        assert result.warnings == []
        assert result.errors == []
        assert result.dry_run is False

    def test_move_result_with_data(self):
        """Test MoveResult with populated data."""
        result = MoveResult(
            success=True,
            source=Path("/source"),
            destination=Path("/dest"),
            directories_moved=["projects/old"],
            files_updated=["history.jsonl"],
            sessions_updated=5,
            warnings=["test warning"],
            errors=[],
            dry_run=True,
        )

        assert result.directories_moved == ["projects/old"]
        assert result.sessions_updated == 5
        assert result.dry_run is True
