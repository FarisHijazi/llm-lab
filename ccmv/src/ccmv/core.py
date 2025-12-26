"""
Core functionality for moving Claude Code projects.

This module handles:
- Moving/renaming directories in ~/.claude/ that correspond to projects
- Updating path references inside session JSONL files
- Updating the history.jsonl index file
- Handling conflicts when destination already has Claude data
"""

import json
import os
import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Callable

from ccmv.encoder import encode_path, find_claude_data_dir


class ConflictResolution(Enum):
    """How to handle conflicts when destination already has Claude data."""

    ABORT = "abort"
    CLEAN = "clean"  # Remove destination data
    MERGE = "merge"  # Merge sessions from both
    SKIP = "skip"  # Skip Claude data, only move directory


@dataclass
class MoveResult:
    """Result of a move operation."""

    success: bool
    source: Path
    destination: Path
    directories_moved: list[str] = field(default_factory=list)
    files_updated: list[str] = field(default_factory=list)
    sessions_updated: int = 0
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    dry_run: bool = False


@dataclass
class ClaudeDataInfo:
    """Information about Claude Code data for a directory."""

    encoded_path: str
    exists: bool
    session_count: int = 0
    total_size: int = 0
    subdirectories: dict[str, Path] = field(default_factory=dict)


class ClaudeCodeMover:
    """
    Handles moving Claude Code projects while preserving all data.

    This class moves both the actual project directory and updates all
    Claude Code internal data structures to reflect the new location.
    """

    # Claude Code subdirectories that may contain path-encoded data
    CLAUDE_SUBDIRS = [
        "projects",      # Conversation history (JSONL files)
        "file-history",  # File change history
        "todos",         # Todo lists per session
        "shell-snapshots",  # Shell state snapshots
        "debug",         # Debug logs
        "session-env",   # Session environment data
    ]

    def __init__(
        self,
        dry_run: bool = False,
        verbose: bool = False,
        log_callback: Callable[[str], None] | None = None,
    ):
        """
        Initialize the mover.

        Args:
            dry_run: If True, don't actually make changes
            verbose: If True, output detailed progress information
            log_callback: Optional callback for log messages
        """
        self.dry_run = dry_run
        self.verbose = verbose
        self._log_callback = log_callback or print
        self._claude_dir: Path | None = None

    def log(self, message: str, level: str = "info") -> None:
        """Log a message."""
        if self.verbose or level in ("warning", "error"):
            prefix = {"info": "ℹ", "warning": "⚠", "error": "✗", "success": "✓"}.get(
                level, "•"
            )
            self._log_callback(f"{prefix} {message}")

    @property
    def claude_dir(self) -> Path:
        """Get the Claude Code data directory."""
        if self._claude_dir is None:
            self._claude_dir = find_claude_data_dir()
        return self._claude_dir

    def get_claude_data_info(self, directory: Path) -> ClaudeDataInfo:
        """
        Get information about Claude Code data for a directory.

        Args:
            directory: The directory to check

        Returns:
            ClaudeDataInfo with details about existing Claude data
        """
        encoded = encode_path(directory)
        info = ClaudeDataInfo(encoded_path=encoded, exists=False)

        for subdir in self.CLAUDE_SUBDIRS:
            path = self.claude_dir / subdir / encoded
            if path.exists():
                info.exists = True
                info.subdirectories[subdir] = path

                # Count sessions in projects directory
                if subdir == "projects":
                    for item in path.iterdir():
                        if item.suffix == ".jsonl":
                            info.session_count += 1
                            info.total_size += item.stat().st_size

        return info

    def check_conflicts(
        self, source: Path, destination: Path
    ) -> tuple[ClaudeDataInfo, ClaudeDataInfo]:
        """
        Check for conflicts between source and destination Claude data.

        Args:
            source: Source directory path
            destination: Destination directory path

        Returns:
            Tuple of (source_info, dest_info)
        """
        source_info = self.get_claude_data_info(source)
        dest_info = self.get_claude_data_info(destination)
        return source_info, dest_info

    def _backup_file(self, file_path: Path) -> Path:
        """Create a backup of a file."""
        backup_path = file_path.with_suffix(
            f"{file_path.suffix}.backup.{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        )
        if not self.dry_run:
            shutil.copy2(file_path, backup_path)
        return backup_path

    def _move_claude_subdir(
        self,
        subdir: str,
        old_encoded: str,
        new_encoded: str,
        result: MoveResult,
    ) -> None:
        """Move a Claude subdirectory from old to new encoded path."""
        old_path = self.claude_dir / subdir / old_encoded
        new_path = self.claude_dir / subdir / new_encoded

        if not old_path.exists():
            return

        self.log(f"Moving {subdir}/{old_encoded} -> {subdir}/{new_encoded}")

        if new_path.exists():
            result.warnings.append(
                f"Destination {new_path} already exists, merging contents"
            )
            if not self.dry_run:
                # Merge: move files that don't exist in destination
                for item in old_path.iterdir():
                    dest_item = new_path / item.name
                    if not dest_item.exists():
                        shutil.move(str(item), str(dest_item))
                    else:
                        result.warnings.append(f"Skipping existing file: {item.name}")
                # Remove old directory if empty
                try:
                    old_path.rmdir()
                except OSError:
                    pass
        else:
            if not self.dry_run:
                new_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(old_path), str(new_path))

        result.directories_moved.append(f"{subdir}/{old_encoded}")

    def _update_session_file(
        self,
        file_path: Path,
        old_path: str,
        new_path: str,
        old_encoded: str,
        new_encoded: str,
    ) -> int:
        """
        Update path references inside a session JSONL file.

        Returns the number of lines updated.
        """
        if not file_path.exists():
            return 0

        updated_lines = 0
        lines: list[str] = []

        with open(file_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.rstrip("\n")
                if not line:
                    lines.append(line)
                    continue

                original = line
                # Update both the actual path and encoded path references
                line = line.replace(old_path, new_path)
                line = line.replace(old_encoded, new_encoded)

                # Also handle JSON-escaped paths (with escaped slashes)
                old_escaped = old_path.replace("/", "\\/")
                new_escaped = new_path.replace("/", "\\/")
                line = line.replace(old_escaped, new_escaped)

                if line != original:
                    updated_lines += 1

                lines.append(line)

        if updated_lines > 0 and not self.dry_run:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
                if lines:
                    f.write("\n")

        return updated_lines

    def _update_history_index(
        self,
        old_path: str,
        new_path: str,
        old_encoded: str,
        new_encoded: str,
        result: MoveResult,
    ) -> None:
        """Update the history.jsonl index file with new paths."""
        history_file = self.claude_dir / "history.jsonl"

        if not history_file.exists():
            return

        self.log("Updating history.jsonl index")

        # Backup the history file
        backup = self._backup_file(history_file)
        if not self.dry_run:
            self.log(f"Created backup: {backup.name}")

        lines: list[str] = []
        updated = False

        with open(history_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.rstrip("\n")
                if not line:
                    lines.append(line)
                    continue

                try:
                    data = json.loads(line)

                    # Update directory/path fields
                    for field in ["directory", "path", "cwd", "workingDirectory"]:
                        if field in data and isinstance(data[field], str):
                            if old_path in data[field]:
                                data[field] = data[field].replace(old_path, new_path)
                                updated = True

                    lines.append(json.dumps(data, ensure_ascii=False))
                except json.JSONDecodeError:
                    # If we can't parse it, do string replacement
                    original = line
                    line = line.replace(old_path, new_path)
                    line = line.replace(old_encoded, new_encoded)
                    if line != original:
                        updated = True
                    lines.append(line)

        if updated:
            result.files_updated.append("history.jsonl")
            if not self.dry_run:
                with open(history_file, "w", encoding="utf-8") as f:
                    f.write("\n".join(lines))
                    if lines:
                        f.write("\n")

    def _update_session_files(
        self,
        new_encoded: str,
        old_path: str,
        new_path: str,
        old_encoded: str,
        result: MoveResult,
    ) -> None:
        """Update path references in all session files."""
        projects_dir = self.claude_dir / "projects" / new_encoded

        if not projects_dir.exists():
            return

        for session_file in projects_dir.glob("*.jsonl"):
            self.log(f"Updating session file: {session_file.name}")
            updated = self._update_session_file(
                session_file, old_path, new_path, old_encoded, new_encoded
            )
            if updated > 0:
                result.files_updated.append(f"projects/{new_encoded}/{session_file.name}")
                result.sessions_updated += 1

    def move(
        self,
        source: str | Path,
        destination: str | Path,
        conflict_resolution: ConflictResolution = ConflictResolution.ABORT,
        move_directory: bool = True,
    ) -> MoveResult:
        """
        Move a project directory and update all Claude Code references.

        Args:
            source: Source directory path
            destination: Destination directory path
            conflict_resolution: How to handle conflicts
            move_directory: Whether to also move the actual filesystem directory

        Returns:
            MoveResult with details of what was done
        """
        source = Path(source).resolve()
        destination = Path(destination).resolve()

        result = MoveResult(
            success=False,
            source=source,
            destination=destination,
            dry_run=self.dry_run,
        )

        # Validate paths
        if source == destination:
            result.errors.append("Source and destination are the same")
            return result

        # Check if source has Claude data (it should for a move to be useful)
        source_info = self.get_claude_data_info(source)
        dest_info = self.get_claude_data_info(destination)

        old_encoded = source_info.encoded_path
        new_encoded = dest_info.encoded_path
        old_path = str(source)
        new_path = str(destination)

        self.log(f"Source: {source}")
        self.log(f"Destination: {destination}")
        self.log(f"Old encoded: {old_encoded}")
        self.log(f"New encoded: {new_encoded}")
        self.log(f"Source has Claude data: {source_info.exists}")
        self.log(f"Destination has Claude data: {dest_info.exists}")

        if source_info.exists:
            self.log(f"Source sessions: {source_info.session_count}")

        # Handle destination conflicts
        if dest_info.exists:
            if conflict_resolution == ConflictResolution.ABORT:
                result.errors.append(
                    f"Destination already has Claude data ({dest_info.session_count} sessions). "
                    f"Use --conflict=clean to remove, --conflict=merge to combine, "
                    f"or --conflict=skip to only move the directory."
                )
                return result

            elif conflict_resolution == ConflictResolution.CLEAN:
                self.log("Cleaning destination Claude data", level="warning")
                for subdir, path in dest_info.subdirectories.items():
                    if not self.dry_run:
                        shutil.rmtree(path)
                    self.log(f"Removed: {subdir}/{new_encoded}")

            elif conflict_resolution == ConflictResolution.SKIP:
                result.warnings.append("Skipping Claude data update due to conflict")
                # Only move the directory if requested
                if move_directory and source.exists():
                    if destination.exists():
                        result.errors.append(f"Destination directory already exists: {destination}")
                        return result
                    if not self.dry_run:
                        shutil.move(str(source), str(destination))
                    result.success = True
                return result

            # MERGE is handled in _move_claude_subdir

        # Move Claude subdirectories
        if source_info.exists:
            for subdir in self.CLAUDE_SUBDIRS:
                self._move_claude_subdir(subdir, old_encoded, new_encoded, result)

            # Update session files with new paths
            self._update_session_files(new_encoded, old_path, new_path, old_encoded, result)

        # Update history.jsonl
        self._update_history_index(old_path, new_path, old_encoded, new_encoded, result)

        # Move the actual directory
        if move_directory:
            if source.exists():
                if destination.exists():
                    result.errors.append(f"Destination directory already exists: {destination}")
                    return result

                self.log(f"Moving directory: {source} -> {destination}")
                if not self.dry_run:
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(source), str(destination))
                result.directories_moved.append(str(source))
            else:
                # Source doesn't exist - this is a retroactive move
                # (user already moved the directory, just updating Claude data)
                result.warnings.append(
                    f"Source directory {source} does not exist. "
                    "This is a retroactive Claude data migration."
                )

        result.success = True
        return result

    def retroactive_migrate(
        self,
        old_path: str | Path,
        new_path: str | Path,
        conflict_resolution: ConflictResolution = ConflictResolution.ABORT,
    ) -> MoveResult:
        """
        Migrate Claude data after a directory has already been moved.

        This is useful when you've already used `mv` to move a directory
        and want to update Claude Code's data to match.

        Args:
            old_path: The original directory path (before the move)
            new_path: The new directory path (after the move)
            conflict_resolution: How to handle conflicts

        Returns:
            MoveResult with details of what was done
        """
        return self.move(
            old_path,
            new_path,
            conflict_resolution=conflict_resolution,
            move_directory=False,
        )
