"""
ccmv - Claude Code Move

A CLI tool for moving and renaming Claude Code projects while preserving
conversation history, sessions, and all associated Claude Code data.

Unlike regular `mv`, ccmv updates all Claude Code internal references to
ensure your conversation history and sessions continue working after the move.
"""

__version__ = "0.1.0"
__author__ = "FarisHijazi"

from ccmv.core import ClaudeCodeMover
from ccmv.encoder import encode_path, decode_path

__all__ = ["ClaudeCodeMover", "encode_path", "decode_path", "__version__"]
