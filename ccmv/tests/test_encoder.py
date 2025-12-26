"""Tests for path encoding/decoding utilities."""

import pytest
from ccmv.encoder import encode_path, decode_path


class TestEncodePath:
    """Tests for encode_path function."""

    def test_encode_simple_path(self):
        """Test encoding a simple absolute path."""
        assert encode_path("/home/user/projects/myapp") == "-home-user-projects-myapp"

    def test_encode_path_with_dots(self):
        """Test encoding a path containing periods."""
        assert encode_path("/home/user/my.project") == "-home-user-my-project"

    def test_encode_macos_path(self):
        """Test encoding a macOS-style path."""
        assert encode_path("/Users/dev/code/app") == "-Users-dev-code-app"

    def test_encode_windows_style_path(self):
        """Test encoding handles various path styles."""
        # Note: On Unix, this would be treated as a relative path
        result = encode_path("/mnt/c/Users/dev/project")
        assert result == "-mnt-c-Users-dev-project"

    def test_encode_path_with_multiple_dots(self):
        """Test path with multiple periods (like file extensions)."""
        assert encode_path("/home/user/file.test.txt") == "-home-user-file-test-txt"

    def test_encode_root_path(self):
        """Test encoding the root path."""
        assert encode_path("/") == "-"

    def test_encode_single_directory(self):
        """Test encoding a single directory."""
        assert encode_path("/home") == "-home"


class TestDecodePath:
    """Tests for decode_path function."""

    def test_decode_simple_path(self):
        """Test decoding a simple encoded path."""
        # Note: decode_path uses heuristics, so it restores to slashes
        result = decode_path("-home-user-projects-myapp")
        assert result == "/home/user/projects/myapp"

    def test_decode_without_leading_dash(self):
        """Test decoding when there's no leading dash."""
        result = decode_path("home-user-projects")
        assert result == "home/user/projects"

    def test_decode_root(self):
        """Test decoding root."""
        assert decode_path("-") == "/"


class TestRoundTrip:
    """Test encode/decode round trips."""

    def test_roundtrip_loses_dots(self):
        """Encoding then decoding doesn't preserve dots (they become slashes)."""
        original = "/home/user/my.project"
        encoded = encode_path(original)
        decoded = decode_path(encoded)
        # This is expected behavior - dots cannot be distinguished from slashes
        assert decoded != original
        assert decoded == "/home/user/my/project"

    def test_roundtrip_simple_path(self):
        """Simple paths without dots should round-trip correctly."""
        original = "/home/user/projects/myapp"
        encoded = encode_path(original)
        decoded = decode_path(encoded)
        assert decoded == original
