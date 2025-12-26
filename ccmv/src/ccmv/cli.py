"""
Command-line interface for ccmv.

Usage:
    ccmv SOURCE DESTINATION [OPTIONS]
    ccmv --migrate OLD_PATH NEW_PATH [OPTIONS]
    ccmv --list
"""

import sys
from pathlib import Path

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.tree import Tree

from ccmv import __version__
from ccmv.core import ClaudeCodeMover, ConflictResolution, MoveResult
from ccmv.encoder import (
    encode_path,
    find_claude_data_dir,
    list_known_directories,
)


console = Console()


def print_result(result: MoveResult) -> None:
    """Print a formatted result."""
    if result.dry_run:
        console.print("\n[yellow]DRY RUN - No changes were made[/yellow]\n")

    if result.success:
        console.print(f"[green]✓[/green] Move completed successfully")
    else:
        console.print(f"[red]✗[/red] Move failed")

    if result.directories_moved:
        console.print(f"\n[bold]Directories moved:[/bold]")
        for d in result.directories_moved:
            console.print(f"  • {d}")

    if result.files_updated:
        console.print(f"\n[bold]Files updated:[/bold]")
        for f in result.files_updated:
            console.print(f"  • {f}")

    if result.sessions_updated:
        console.print(f"\n[bold]Sessions updated:[/bold] {result.sessions_updated}")

    if result.warnings:
        console.print(f"\n[yellow]Warnings:[/yellow]")
        for w in result.warnings:
            console.print(f"  ⚠ {w}")

    if result.errors:
        console.print(f"\n[red]Errors:[/red]")
        for e in result.errors:
            console.print(f"  ✗ {e}")


@click.group(invoke_without_command=True)
@click.pass_context
@click.version_option(version=__version__, prog_name="ccmv")
@click.option(
    "-v", "--verbose",
    is_flag=True,
    help="Show detailed progress information",
)
def main(ctx: click.Context, verbose: bool) -> None:
    """
    Claude Code Move - Move projects while preserving Claude Code history.

    Unlike regular `mv`, ccmv updates all Claude Code internal references
    to ensure your conversation history and sessions continue working.

    \b
    Examples:
        # Move a project directory
        ccmv move ~/projects/old-name ~/projects/new-name

        # Retroactive migration (after already using mv)
        ccmv migrate ~/old/path ~/new/path

        # List all known Claude Code projects
        ccmv list

        # Show what would be moved without making changes
        ccmv move --dry-run ~/projects/old ~/projects/new
    """
    ctx.ensure_object(dict)
    ctx.obj["verbose"] = verbose

    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())


@main.command()
@click.argument("source", type=click.Path())
@click.argument("destination", type=click.Path())
@click.option(
    "-n", "--dry-run",
    is_flag=True,
    help="Show what would be done without making changes",
)
@click.option(
    "--conflict",
    type=click.Choice(["abort", "clean", "merge", "skip"]),
    default="abort",
    help="How to handle conflicts when destination has Claude data",
)
@click.option(
    "--no-move-dir",
    is_flag=True,
    help="Only update Claude data, don't move the actual directory",
)
@click.pass_context
def move(
    ctx: click.Context,
    source: str,
    destination: str,
    dry_run: bool,
    conflict: str,
    no_move_dir: bool,
) -> None:
    """
    Move a project directory and update Claude Code references.

    SOURCE is the current path to your project directory.
    DESTINATION is where you want to move it.

    This command will:
    1. Check for conflicts with existing Claude data at destination
    2. Move Claude data directories in ~/.claude/
    3. Update path references in session files
    4. Update the history.jsonl index
    5. Move the actual project directory (unless --no-move-dir)

    \b
    Examples:
        ccmv move ~/projects/my-app ~/projects/my-awesome-app
        ccmv move --dry-run ~/old ~/new
        ccmv move --conflict=merge ~/project-a ~/project-b
    """
    verbose = ctx.obj.get("verbose", False)

    console.print(Panel(
        f"[bold]Moving project[/bold]\n"
        f"From: {source}\n"
        f"To:   {destination}",
        title="ccmv",
        border_style="blue",
    ))

    try:
        mover = ClaudeCodeMover(
            dry_run=dry_run,
            verbose=verbose,
            log_callback=lambda msg: console.print(f"  {msg}") if verbose else None,
        )

        result = mover.move(
            source=source,
            destination=destination,
            conflict_resolution=ConflictResolution(conflict),
            move_directory=not no_move_dir,
        )

        print_result(result)

        if not result.success:
            sys.exit(1)

    except FileNotFoundError as e:
        console.print(f"[red]Error:[/red] {e}")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]Error:[/red] {e}")
        if verbose:
            raise
        sys.exit(1)


@main.command()
@click.argument("old_path", type=click.Path())
@click.argument("new_path", type=click.Path())
@click.option(
    "-n", "--dry-run",
    is_flag=True,
    help="Show what would be done without making changes",
)
@click.option(
    "--conflict",
    type=click.Choice(["abort", "clean", "merge", "skip"]),
    default="abort",
    help="How to handle conflicts when destination has Claude data",
)
@click.pass_context
def migrate(
    ctx: click.Context,
    old_path: str,
    new_path: str,
    dry_run: bool,
    conflict: str,
) -> None:
    """
    Retroactively migrate Claude data after a directory move.

    Use this when you've already moved a directory with regular `mv`
    and want to update Claude Code's data to match.

    OLD_PATH is the original path (before you moved it).
    NEW_PATH is the current path (where it is now).

    \b
    Examples:
        # You did: mv ~/projects/old-name ~/projects/new-name
        # Now run: ccmv migrate ~/projects/old-name ~/projects/new-name
    """
    verbose = ctx.obj.get("verbose", False)

    console.print(Panel(
        f"[bold]Retroactive migration[/bold]\n"
        f"Old path: {old_path}\n"
        f"New path: {new_path}",
        title="ccmv migrate",
        border_style="yellow",
    ))

    try:
        mover = ClaudeCodeMover(
            dry_run=dry_run,
            verbose=verbose,
            log_callback=lambda msg: console.print(f"  {msg}") if verbose else None,
        )

        result = mover.retroactive_migrate(
            old_path=old_path,
            new_path=new_path,
            conflict_resolution=ConflictResolution(conflict),
        )

        print_result(result)

        if not result.success:
            sys.exit(1)

    except FileNotFoundError as e:
        console.print(f"[red]Error:[/red] {e}")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]Error:[/red] {e}")
        if verbose:
            raise
        sys.exit(1)


@main.command("list")
@click.option(
    "--json",
    "as_json",
    is_flag=True,
    help="Output as JSON",
)
@click.pass_context
def list_projects(ctx: click.Context, as_json: bool) -> None:
    """
    List all directories known to Claude Code.

    Shows all projects that have Claude Code conversation history.
    """
    try:
        claude_dir = find_claude_data_dir()
        projects = list_known_directories()

        if as_json:
            import json
            data = [
                {"encoded": enc, "decoded": str(dec), "exists": dec.exists()}
                for enc, dec in projects
            ]
            click.echo(json.dumps(data, indent=2))
            return

        if not projects:
            console.print("[yellow]No Claude Code projects found.[/yellow]")
            return

        console.print(Panel(
            f"Found [bold]{len(projects)}[/bold] projects with Claude Code history",
            title="Claude Code Projects",
            border_style="blue",
        ))

        table = Table(show_header=True)
        table.add_column("Path", style="cyan")
        table.add_column("Exists", justify="center")
        table.add_column("Encoded", style="dim")

        for encoded, decoded in sorted(projects, key=lambda x: str(x[1])):
            exists = "✓" if decoded.exists() else "[red]✗[/red]"
            table.add_row(str(decoded), exists, encoded[:50] + "..." if len(encoded) > 50 else encoded)

        console.print(table)

    except FileNotFoundError as e:
        console.print(f"[red]Error:[/red] {e}")
        sys.exit(1)


@main.command()
@click.argument("directory", type=click.Path(exists=True))
@click.pass_context
def info(ctx: click.Context, directory: str) -> None:
    """
    Show Claude Code data information for a directory.

    Displays what Claude data exists for the specified directory,
    including session count, data locations, and encoded path.
    """
    path = Path(directory).resolve()

    try:
        mover = ClaudeCodeMover(verbose=ctx.obj.get("verbose", False))
        info = mover.get_claude_data_info(path)

        console.print(Panel(
            f"[bold]Directory:[/bold] {path}",
            title="Claude Code Info",
            border_style="blue",
        ))

        console.print(f"\n[bold]Encoded path:[/bold] {info.encoded_path}")
        console.print(f"[bold]Has Claude data:[/bold] {'Yes' if info.exists else 'No'}")

        if info.exists:
            console.print(f"[bold]Session count:[/bold] {info.session_count}")
            console.print(f"[bold]Total size:[/bold] {info.total_size / 1024:.1f} KB")

            console.print(f"\n[bold]Data locations:[/bold]")
            for subdir, subdir_path in info.subdirectories.items():
                console.print(f"  • {subdir}: {subdir_path}")
        else:
            console.print("\n[yellow]No Claude Code data found for this directory.[/yellow]")

    except FileNotFoundError as e:
        console.print(f"[red]Error:[/red] {e}")
        sys.exit(1)


@main.command()
@click.argument("path", type=click.Path())
def encode(path: str) -> None:
    """
    Show the encoded path that Claude Code uses for a directory.

    Useful for manually inspecting Claude Code data directories.

    \b
    Example:
        ccmv encode ~/projects/my-app
        # Output: -home-user-projects-my-app
    """
    abs_path = Path(path).resolve()
    encoded = encode_path(abs_path)

    console.print(f"[bold]Path:[/bold]    {abs_path}")
    console.print(f"[bold]Encoded:[/bold] {encoded}")


if __name__ == "__main__":
    main()
