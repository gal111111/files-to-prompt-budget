"""Exercise discovery without ever writing a prompt or manifest."""

import os
from pathlib import Path

import click
import pytest

from files_to_prompt_budget.discovery import discover


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def write(path, text="example"):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def files(*paths, **options):
    defaults = {
        "extensions": (),
        "include_hidden": False,
        "ignore_files_only": False,
        "ignore_gitignore": False,
        "ignore_patterns": (),
        "excluded": (),
    }
    return discover(paths, **{**defaults, **options})


def test_deterministic_files_first_with_first_path_spelling():
    for name in ["z/a", "aa/z", "aa/a", "z.txt", "aa.txt"]:
        write("src/" + name)
    expected = ["./src/aa.txt", "./src/z.txt", "./src/aa/a", "./src/aa/z", "./src/z/a"]
    assert list(files("./src", "src/aa", Path("src").absolute())) == expected
    assert list(files("src/aa/z", "./src")) == ["src/aa/z", *expected[:3], expected[-1]]


def test_nested_gitignore_scope_and_anchoring():
    write("src/.gitignore", "/root.txt\n*.tmp\nbuild/\na/**/skip.py\n")
    write("src/a/.gitignore", "!keep.tmp\nlocal.txt\n/only-here.txt\n")
    for name in [
        "root.txt",
        "build/ignored",
        "a/root.txt",
        "a/keep.tmp",
        "a/discard.tmp",
        "a/local.txt",
        "a/only-here.txt",
        "a/deep/only-here.txt",
        "a/deep/skip.py",
        "b/root.txt",
        "b/local.txt",
        "b/keep.tmp",
        "b/build/ignored",
    ]:
        write("src/" + name)
    write("other/keep.tmp")
    assert list(files("src", "other")) == [
        "src/a/keep.tmp",
        "src/a/root.txt",
        "src/a/deep/only-here.txt",
        "src/b/local.txt",
        "src/b/root.txt",
        "other/keep.tmp",
    ]
    assert len(list(files("src", ignore_gitignore=True))) == 13


def test_parent_rules_are_relative_to_parent_directory():
    write(".gitignore", "/src/drop.txt\n/root.txt\n")
    write("src/drop.txt")
    write("src/root.txt")
    assert list(files("./src/")) == ["./src/root.txt"]


def test_explicit_file_bypasses_directory_filters():
    write("src/.gitignore", "*.txt")
    write("src/.note.txt")
    assert list(
        files("src", "./src/.note.txt", extensions=("py",), ignore_patterns=("*.txt",))
    ) == ["./src/.note.txt"]


def test_exact_extensions_and_directory_filters():
    for name in [
        "happy",
        "file.py",
        "cli.pyi",
        "x.test.js",
        "lib.js",
        "copy.py",
        "tmp/a.py",
    ]:
        write("src/" + name)
    filters = {"extensions": ("py", ".test.js"), "ignore_patterns": ("tmp*", "copy*")}
    assert list(files("src", **filters)) == ["src/file.py", "src/x.test.js"]
    assert list(files("src", ignore_files_only=True, **filters)) == [
        "src/file.py",
        "src/x.test.js",
        "src/tmp/a.py",
    ]


def test_hidden_files_and_git_metadata():
    write("repo/.git/config")
    write("repo/deep/.git/HEAD")
    write("repo/.notes/example")
    write("repo/.example")
    assert list(files("repo")) == []
    assert list(
        files("repo", "repo/.git", "repo/.git/config", include_hidden=True)
    ) == ["repo/.example", "repo/.notes/example"]


def test_does_not_follow_links_or_read_linked_ignore_file():
    write("rules", "*.txt")
    write("repo/visible.txt")
    write("elsewhere/out.txt")
    Path("repo/link.txt").symlink_to("../elsewhere/out.txt")
    Path("repo/link_dir").symlink_to("../elsewhere", target_is_directory=True)
    Path("repo/.gitignore").symlink_to("../rules")
    Path("repo/cycle").symlink_to(".", target_is_directory=True)
    assert list(
        files(
            "repo",
            "repo/link.txt",
            "repo/link_dir/",
            "repo/link_dir/out.txt",
            include_hidden=True,
        )
    ) == ["repo/visible.txt"]


def test_output_exclusion_is_by_file_not_basename():
    write("src/prompt.txt")
    write("src/nested/manifest.json")
    write("src/nested/prompt.txt")
    write("src/a.py")
    out = Path("src/prompt.txt").absolute()
    assert list(files("./src", excluded=(out, "src/nested/manifest.json", None))) == [
        "./src/a.py",
        "./src/nested/prompt.txt",
    ]
    assert out.read_text(encoding="utf-8") == "example"


def test_hard_link_deduplication_and_output_collision():
    original = write("src/a.py")
    os.link(original, "src/b.py")
    assert list(files("src")) == ["src/a.py"]
    assert list(files("src", excluded=("src/b.py",))) == []
    with pytest.raises(click.UsageError, match="src/a.py"):
        next(files("src/a.py", excluded=("src/b.py",)))


def test_validate_all_arguments_before_yielding():
    write("src/first.txt")
    target = write("src/target.txt", "untouched")
    with pytest.raises(click.UsageError, match="target.txt"):
        next(files("src/first.txt", "./src/target.txt", excluded=(target.absolute(),)))
    with pytest.raises(click.BadArgumentUsage, match="not-found"):
        next(files("src/first.txt", "not-found"))
    assert target.read_text(encoding="utf-8") == "untouched"
