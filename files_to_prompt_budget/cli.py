"""Modified by gal111111 from Simon Willison's files-to-prompt 0.6."""

import json
import sys
from fnmatch import fnmatchcase
from pathlib import Path

import click

from .discovery import discover
from .packing import pack

EXT_TO_LANG = {
    "py": "python",
    "c": "c",
    "cpp": "cpp",
    "java": "java",
    "js": "javascript",
    "ts": "typescript",
    "html": "html",
    "css": "css",
    "xml": "xml",
    "json": "json",
    "yaml": "yaml",
    "yml": "yaml",
    "sh": "bash",
    "rb": "ruby",
}


def add_line_numbers(content):
    lines = content.splitlines()

    padding = len(str(len(lines)))

    numbered_lines = [f"{i + 1:{padding}}  {line}" for i, line in enumerate(lines)]
    return "\n".join(numbered_lines)


def print_path(writer, path, content, cxml, markdown, line_numbers, index):
    if cxml:
        print_as_xml(writer, path, content, line_numbers, index)
    elif markdown:
        print_as_markdown(writer, path, content, line_numbers)
    else:
        print_default(writer, path, content, line_numbers)


def print_default(writer, path, content, line_numbers):
    writer(path)
    writer("---")
    if line_numbers:
        content = add_line_numbers(content)
    writer(content)
    writer("")
    writer("---")


def print_as_xml(writer, path, content, line_numbers, index):
    writer(f'<document index="{index}">')
    writer(f"<source>{path}</source>")
    writer("<document_content>")
    if line_numbers:
        content = add_line_numbers(content)
    writer(content)
    writer("</document_content>")
    writer("</document>")


def print_as_markdown(writer, path, content, line_numbers):
    lang = EXT_TO_LANG.get(path.split(".")[-1], "")
    # Figure out how many backticks to use
    backticks = "```"
    while backticks in content:
        backticks += "`"
    writer(path)
    writer(f"{backticks}{lang}")
    if line_numbers:
        content = add_line_numbers(content)
    writer(content)
    writer(f"{backticks}")


def read_paths_from_stdin(use_null_separator):
    if sys.stdin.isatty():
        # No ready input from stdin, don't block for input
        return []

    stdin_content = sys.stdin.read()
    if use_null_separator:
        paths = stdin_content.split("\0")
    else:
        paths = stdin_content.split()  # split on whitespace
    return [p for p in paths if p]


@click.command()
@click.argument("paths", nargs=-1, type=click.Path(exists=True))
@click.option("extensions", "-e", "--extension", multiple=True)
@click.option(
    "--include-hidden",
    is_flag=True,
    help="Include files and folders starting with .",
)
@click.option(
    "--ignore-files-only",
    is_flag=True,
    help="--ignore option only ignores files",
)
@click.option(
    "--ignore-gitignore",
    is_flag=True,
    help="Ignore .gitignore files and include all files",
)
@click.option(
    "ignore_patterns",
    "--ignore",
    multiple=True,
    default=[],
    help="List of patterns to ignore",
)
@click.option(
    "output_file",
    "-o",
    "--output",
    type=click.Path(writable=True, dir_okay=False),
    help="Output to a file instead of stdout",
)
@click.option(
    "claude_xml",
    "-c",
    "--cxml",
    is_flag=True,
    help="Output in XML-ish format suitable for Claude's long context window.",
)
@click.option(
    "markdown",
    "-m",
    "--markdown",
    is_flag=True,
    help="Output Markdown with fenced code blocks",
)
@click.option(
    "line_numbers",
    "-n",
    "--line-numbers",
    is_flag=True,
    help="Add line numbers to the output",
)
@click.option(
    "--null",
    "-0",
    is_flag=True,
    help="Use NUL character as separator when reading from stdin",
)
@click.option(
    "--max-tokens",
    type=click.IntRange(min=1),
    help="Hard limit for the rendered prompt.",
)
@click.option(
    "--encoding",
    type=click.Choice(["o200k_base", "cl100k_base"]),
    default="o200k_base",
    show_default=True,
)
@click.option(
    "--focus",
    multiple=True,
    metavar="GLOB",
    help="Prioritize matching paths or basenames. May be repeated in priority order.",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Preview the JSON plan on stdout without writing files.",
)
@click.option(
    "--manifest",
    type=click.Path(writable=True, dir_okay=False),
    help="Save a JSON report separately from the prompt.",
)
@click.version_option(package_name="files-to-prompt-budget")
def cli(
    paths,
    extensions,
    include_hidden,
    ignore_files_only,
    ignore_gitignore,
    ignore_patterns,
    output_file,
    claude_xml,
    markdown,
    line_numbers,
    null,
    max_tokens,
    encoding,
    focus,
    dry_run,
    manifest,
):
    """Pack complete UTF-8 files in priority order. Keep diagnostics off stdout.

    Example: prompt-budget src tests -e py -m --focus '*api*' --max-tokens 8000 --dry-run
    """
    if markdown and claude_xml:
        raise click.UsageError("Choose one output format.")
    paths = [*paths, *read_paths_from_stdin(null)]
    if not paths:
        raise click.UsageError("Provide paths as arguments or on stdin.")
    if manifest and output_file:
        out, report = Path(output_file), Path(manifest)
        if out.resolve() == report.resolve() or (
            out.exists() and report.exists() and out.samefile(report)
        ):
            raise click.UsageError("Output and manifest must be separate files.")
    for dest in (output_file, manifest):
        if dest and (dest == "-" or Path(dest).is_symlink()):
            raise click.UsageError(
                "Use a regular destination file, not '-' or a symlink."
            )

    def priority(path):
        name = Path(path)
        return next(
            (
                i
                for i, glob in enumerate(focus)
                if fnmatchcase(name.as_posix(), glob) or fnmatchcase(name.name, glob)
            ),
            len(focus),
        )

    def render(path, content, index):
        lines = []
        print_path(
            lines.append, path, content, claude_xml, markdown, line_numbers, index
        )
        return "\n".join(lines) + "\n"

    try:
        files = list(
            discover(
                paths,
                extensions=extensions,
                include_hidden=include_hidden,
                ignore_files_only=ignore_files_only,
                ignore_gitignore=ignore_gitignore,
                ignore_patterns=ignore_patterns,
                excluded=(output_file, manifest),
            )
        )
        if focus:
            files.sort(key=priority)
        text, report = pack(
            files,
            render,
            xml=claude_xml,
            encoding=encoding,
            limit=max_tokens,
            measure=dry_run or manifest is not None or max_tokens is not None,
        )
        if dry_run:
            click.echo(json.dumps(report, indent=2, ensure_ascii=False))
            return
        if not report["included"] and output_file and max_tokens is None:
            raise click.ClickException("No readable files. Output left untouched.")
        if max_tokens is not None and not report["included"]:
            raise click.ClickException(
                "No file fits. Inspect --dry-run or increase --max-tokens."
            )
        if manifest:
            save(manifest, json.dumps(report, indent=2, ensure_ascii=False) + "\n")
        if output_file:
            save(output_file, text)
        else:
            sys.stdout.buffer.write(text.encode("utf-8"))
        if max_tokens is not None:
            click.echo(
                f"{report['tokens']}/{max_tokens} tokens · {report['included']} included · "
                f"{report['skipped']} skipped",
                err=True,
            )
    except OSError as exc:
        raise click.ClickException(str(exc)) from exc


def save(path, text):
    with click.open_file(path, "wb", atomic=True) as target:
        target.write(text.encode("utf-8"))
