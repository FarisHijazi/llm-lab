# ccmv - Claude Code Move

A CLI tool for moving and renaming Claude Code projects while preserving conversation history, sessions, and all associated Claude Code data.

Unlike regular `mv`, ccmv updates all Claude Code internal references to ensure your conversation history and sessions continue working after the move.

## The Problem

When you rename or move a project directory, Claude Code loses track of your conversation history because it stores sessions based on the directory path. For example:

```bash
# This breaks Claude Code's --continue functionality:
mv ~/projects/my-app ~/projects/my-awesome-app

# Your conversation history is now orphaned at:
# ~/.claude/projects/-home-user-projects-my-app/

# But Claude Code looks for it at:
# ~/.claude/projects/-home-user-projects-my-awesome-app/
```

## The Solution

`ccmv` handles both the directory move AND updates all Claude Code data:

```bash
# This preserves your conversation history:
ccmv move ~/projects/my-app ~/projects/my-awesome-app
```

## Installation

### Using uvx (recommended)

Run directly from GitHub without installing:

```bash
uvx --from git+https://github.com/FarisHijazi/llm-lab.git#subdirectory=ccmv ccmv --help
```

### Using pip

```bash
pip install git+https://github.com/FarisHijazi/llm-lab.git#subdirectory=ccmv
```

### Using uv

```bash
uv pip install git+https://github.com/FarisHijazi/llm-lab.git#subdirectory=ccmv
```

## Usage

### Move a project

Move a directory and update all Claude Code references:

```bash
ccmv move ~/projects/old-name ~/projects/new-name
```

### Dry run

See what would be changed without making any modifications:

```bash
ccmv move --dry-run ~/projects/old-name ~/projects/new-name
```

### Retroactive migration

If you've already moved a directory with regular `mv`, you can retroactively update Claude Code's data:

```bash
# You already did: mv ~/projects/old-name ~/projects/new-name
# Now run:
ccmv migrate ~/projects/old-name ~/projects/new-name
```

### List known projects

See all directories that have Claude Code history:

```bash
ccmv list
```

### Get info about a directory

Check Claude Code data for a specific directory:

```bash
ccmv info ~/projects/my-app
```

### Show encoded path

See how Claude Code encodes a directory path:

```bash
ccmv encode ~/projects/my-app
# Output: -home-user-projects-my-app
```

## Options

### Global options

- `-v, --verbose`: Show detailed progress information
- `--version`: Show version number

### Move command options

- `-n, --dry-run`: Show what would be done without making changes
- `--conflict`: How to handle conflicts when destination has Claude data
  - `abort` (default): Stop and report the conflict
  - `clean`: Remove destination Claude data before moving
  - `merge`: Combine sessions from both locations
  - `skip`: Only move directory, don't update Claude data
- `--no-move-dir`: Only update Claude data, don't move the actual directory

### Migrate command options

- `-n, --dry-run`: Show what would be done without making changes
- `--conflict`: Same options as move command

## How It Works

Claude Code stores conversation history in `~/.claude/projects/` using encoded directory paths. The encoding replaces `/` and `.` with `-`:

| Original Path | Encoded Path |
|--------------|--------------|
| `/home/user/projects/myapp` | `-home-user-projects-myapp` |
| `/Users/dev/my.project` | `-Users-dev-my-project` |

When you use `ccmv`, it:

1. **Checks for conflicts** - Sees if the destination already has Claude data
2. **Moves Claude data directories** - Renames folders in:
   - `~/.claude/projects/` (conversation history)
   - `~/.claude/file-history/` (file change history)
   - `~/.claude/todos/` (todo lists)
   - `~/.claude/shell-snapshots/` (shell state)
   - `~/.claude/session-env/` (session environment)
   - `~/.claude/debug/` (debug logs)
3. **Updates session files** - Rewrites path references inside `.jsonl` files
4. **Updates history index** - Patches `~/.claude/history.jsonl`
5. **Moves the directory** - Renames your actual project folder

## Examples

### Basic move

```bash
$ ccmv move ~/code/my-api ~/code/awesome-api

╭─────────────────── ccmv ───────────────────╮
│ Moving project                              │
│ From: /home/user/code/my-api               │
│ To:   /home/user/code/awesome-api          │
╰─────────────────────────────────────────────╯

✓ Move completed successfully

Directories moved:
  • projects/-home-user-code-my-api
  • todos/-home-user-code-my-api

Files updated:
  • history.jsonl
  • projects/-home-user-code-awesome-api/abc123.jsonl

Sessions updated: 3
```

### Handling conflicts

```bash
$ ccmv move --conflict=merge ~/project-a ~/project-b

⚠ Destination has 2 existing sessions
  Merging with 5 sessions from source...

✓ Move completed successfully
```

### Verbose mode

```bash
$ ccmv move -v --dry-run ~/old ~/new

DRY RUN - No changes were made

ℹ Source: /home/user/old
ℹ Destination: /home/user/new
ℹ Old encoded: -home-user-old
ℹ New encoded: -home-user-new
ℹ Source has Claude data: True
ℹ Source sessions: 7
ℹ Moving projects/-home-user-old -> projects/-home-user-new
ℹ Updating session file: abc123.jsonl
ℹ Updating history.jsonl index
```

## Requirements

- Python 3.9+
- Claude Code must be installed and have been run at least once (to create `~/.claude/`)

## Related Tools

- [claude-conversation-extractor](https://github.com/ZeroSumQuant/claude-conversation-extractor) - Extract conversation logs
- [claude-code-history-viewer](https://github.com/jhlee0409/claude-code-history-viewer) - UI for browsing history

## License

MIT

## Contributing

Contributions are welcome! Please feel free to submit issues and pull requests.

## Acknowledgments

- Inspired by the [claude-mv gist](https://gist.github.com/gwpl/e0b78a711b4a6b2fc4b594c9b9fa2c4c) by gwpl
- [curiouslychase's claude-mv script](https://www.curiouslychase.com/posts/rescuing-your-claude-conversations-when-you-rename-projects)
