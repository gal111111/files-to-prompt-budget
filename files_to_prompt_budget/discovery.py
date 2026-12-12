"""Deterministic, read-only file discovery shared by all prompt formats."""

import os
from fnmatch import fnmatch
from pathlib import Path

import click
from pathspec import GitIgnoreSpec


def _identity(path):
    """Coalesce different spellings, case aliases and hard links."""
    info = os.stat(path)
    if info.st_ino:
        return info.st_dev, info.st_ino
    return os.path.normcase(os.path.realpath(path))


def _scope(directory, rules, excluded_ids):
    path = os.path.join(directory, ".gitignore")
    if (
        os.path.islink(path)
        or not os.path.isfile(path)
        or _identity(path) in excluded_ids
    ):
        return rules
    try:
        with open(path, encoding="utf-8", errors="surrogateescape") as lines:
            spec = GitIgnoreSpec.from_lines(lines)
    except ValueError as exc:
        raise click.UsageError(f"Invalid ignore rule in {path}: {exc}") from exc
    return (*rules, (directory, spec))


def _ignored(path, is_dir, rules):
    # The nearest matching rule wins. A negation is different from no match.
    for base, spec in reversed(rules):
        relative = os.path.relpath(path, base).replace(os.sep, "/")
        match = spec.check_file(relative + ("/" if is_dir else "")).include
        if match is not None:
            return match
    return False


def discover(
    paths,
    *,
    extensions,
    include_hidden,
    ignore_files_only,
    ignore_gitignore,
    ignore_patterns,
    excluded,
):
    """Yield each regular file once, preserving the first input's spelling.

    As in upstream, explicitly named files bypass directory filters. Destinations
    are excluded from traversal and cannot also be named as explicit inputs.
    """
    suffixes = tuple("." + ext.lstrip(".") for ext in extensions)
    outputs = [os.fspath(path) for path in excluded or () if path]
    output_names = {os.path.normcase(os.path.realpath(name)) for name in outputs}
    output_ids = {_identity(name) for name in outputs if os.path.exists(name)}
    seen = set()
    roots = []

    # Check all explicit paths before the first yield, even with a small budget.
    for raw in paths:
        path = os.fspath(raw)
        if output_names and (
            os.path.normcase(os.path.realpath(path)) in output_names
            or (output_ids and os.path.exists(path) and _identity(path) in output_ids)
        ):
            raise click.UsageError(f"Input path is also an output or manifest: {path}")
        explicit = Path(path)
        if explicit.is_symlink():
            continue
        if not os.path.exists(path):
            raise click.BadArgumentUsage(f"Path does not exist: {path}")
        if ".git" in explicit.parts or any(p.is_symlink() for p in explicit.parents):
            continue
        roots.append(path)

    def walk(directory, rules):
        if not ignore_gitignore:
            rules = _scope(directory, rules, output_ids)
        # Files first, followed by sorted subtrees, in the same order on each run.
        subdirs = []
        with os.scandir(directory) as entries:
            ordered = sorted(entries, key=lambda entry: entry.name)
        for entry in ordered:
            name = entry.name
            if entry.is_symlink() or name == ".git":
                continue
            if not include_hidden and name.startswith("."):
                continue
            is_dir = entry.is_dir(follow_symlinks=False)
            if (not is_dir or not ignore_files_only) and any(
                fnmatch(name, pattern) for pattern in ignore_patterns
            ):
                continue
            if _ignored(entry.path, is_dir, rules):
                continue
            if is_dir:
                subdirs.append(entry.path)
            elif entry.is_file(follow_symlinks=False) and (
                not suffixes or name.endswith(suffixes)
            ):
                yield entry.path
        for child in subdirs:
            yield from walk(child, rules)

    for path in roots:
        if os.path.isdir(path):
            rules = ()
            # Respect the immediate parent's .gitignore for a named directory.
            parent = os.path.dirname(os.path.normpath(path)) or "."
            if not ignore_gitignore and os.path.normpath(path) != parent:
                rules = _scope(parent, rules, output_ids)
            candidates = walk(path, rules)
        elif os.path.isfile(path):
            candidates = (path,)
        else:
            continue

        for candidate in candidates:
            identity = _identity(candidate)
            if identity not in output_ids and identity not in seen:
                seen.add(identity)
                yield candidate
