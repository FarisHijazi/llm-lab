"""
Path encoding/decoding utilities for Claude Code.

Claude Code encodes directory paths by replacing certain characters:
- Forward slashes (/) are replaced with hyphens (-)
- Periods (.) are replaced with hyphens (-)

This creates a flat namespace for storing session data in ~/.claude/projects/
"""

import os
from pathlib import Path


def encode_path(path: str | Path) -> str:
    """
    Encode a filesystem path to Claude Code's internal format.

    Claude Code replaces both '/' and '.' with '-' when creating
    directory names for storing session data.

    Args:
        path: Absolute filesystem path to encode

    Returns:
        Encoded path string suitable for ~/.claude/projects/ directory names

    Examples:
        >>> encode_path("/home/user/projects/myapp")
        '-home-user-projects-myapp'

        >>> encode_path("/Users/dev/my.project")
        '-Users-dev-my-project'
    """
    # Resolve to absolute path and normalize
    abs_path = str(Path(path).resolve())

    # Replace forward slashes and periods with hyphens
    encoded = abs_path.replace("/", "-").replace(".", "-")

    return encoded


def decode_path(encoded: str) -> str:
    """
    Attempt to decode a Claude Code encoded path back to filesystem path.

    Note: This is a heuristic operation since both '/' and '.' map to '-',
    making the transformation non-reversible in the general case.
    This attempts to restore the path assuming standard filesystem conventions.

    Args:
        encoded: Encoded path string from Claude Code

    Returns:
        Best-effort decoded filesystem path

    Examples:
        >>> decode_path('-home-user-projects-myapp')
        '/home/user/projects/myapp'
    """
    # The encoded path starts with '-' which represents the root '/'
    if encoded.startswith("-"):
        decoded = "/" + encoded[1:]
    else:
        decoded = encoded

    # Replace remaining hyphens with slashes (best effort)
    # This won't perfectly restore periods in filenames
    decoded = decoded.replace("-", "/")

    return decoded


def get_encoded_path_for_directory(directory: str | Path) -> str:
    """
    Get the encoded path that Claude Code would use for a given directory.

    Args:
        directory: Directory path to get encoded version of

    Returns:
        Encoded directory name as used in ~/.claude/projects/
    """
    abs_path = Path(directory).resolve()
    return encode_path(abs_path)


def find_claude_data_dir() -> Path:
    """
    Find the Claude Code data directory.

    Returns:
        Path to ~/.claude/ directory

    Raises:
        FileNotFoundError: If ~/.claude/ doesn't exist
    """
    claude_dir = Path.home() / ".claude"

    if not claude_dir.exists():
        raise FileNotFoundError(
            f"Claude Code data directory not found at {claude_dir}. "
            "Make sure Claude Code is installed and has been run at least once."
        )

    return claude_dir


def list_known_directories() -> list[tuple[str, Path]]:
    """
    List all directories known to Claude Code.

    Returns:
        List of tuples (encoded_path, decoded_path_guess) for all known projects
    """
    try:
        claude_dir = find_claude_data_dir()
    except FileNotFoundError:
        return []

    projects_dir = claude_dir / "projects"
    if not projects_dir.exists():
        return []

    result = []
    for item in projects_dir.iterdir():
        if item.is_dir():
            encoded = item.name
            decoded = decode_path(encoded)
            result.append((encoded, Path(decoded)))

    return result
