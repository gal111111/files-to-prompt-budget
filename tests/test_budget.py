import json
from pathlib import Path

import pytest
import tiktoken
from click.testing import CliRunner

from files_to_prompt_budget.cli import cli


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def run(*args, stdin=""):
    return CliRunner().invoke(cli, args, input=stdin, catch_exceptions=False)


@pytest.mark.parametrize("fmt", [[], ["-c"], ["-m"]])
@pytest.mark.parametrize("encoding", ["o200k_base", "cl100k_base"])
def test_exact_boundary_with_whole_file_overhead(fmt, encoding):
    Path("讀我.md").write_text("獎學金\n```\n<|endoftext|>\n", encoding="utf-8")
    args = ["讀我.md", "-n", "--encoding", encoding, *fmt]
    original = run(*args)
    size = len(tiktoken.get_encoding(encoding).encode_ordinary(original.stdout))
    assert size > 1
    exact = run(*args, "--max-tokens", str(size), "--manifest", "plan.json")
    assert exact.exit_code == 0
    assert exact.stdout == original.stdout
    assert json.loads(Path("plan.json").read_text())["tokens"] == size
    assert f"{size}/{size}" in exact.stderr
    too_small = run(*args, "--max-tokens", str(size - 1))
    assert too_small.exit_code == 1
    assert too_small.stdout == ""
    assert "No file fits" in too_small.stderr


def test_focus_then_skip_oversize_without_clipping_or_number_gaps():
    Path("a.txt").write_text("word " * 2000)
    Path("b.txt").write_text("useful")
    Path("z.txt").write_text("focus")
    cmd = [
        ".",
        "-c",
        "--focus",
        "z.*",
        "--max-tokens",
        "100",
        "--manifest",
        "plan.json",
        "-o",
        "out.xml",
    ]
    result = run(*cmd)
    assert result.exit_code == 0
    assert result.stdout == ""
    text = Path("out.xml").read_text()
    assert text.count("<documents>") == text.count("</documents>") == 1
    assert '<document index="1">\n<source>./z.txt' in text
    assert '<document index="2">\n<source>./b.txt' in text
    assert "word" not in text
    report = json.loads(Path("plan.json").read_text())
    assert (
        report["tokens"]
        == len(tiktoken.get_encoding("o200k_base").encode_ordinary(text))
        <= 100
    )
    assert [f["status"] for f in report["files"]] == [
        "included",
        "over_budget",
        "included",
    ]
    assert run(*cmd).exit_code == 0
    assert Path("out.xml").read_text() == text


def test_dry_run_reports_sizes_without_file_contents_or_writes():
    Path("a.txt").write_text("example-text-only", encoding="utf-8")
    Path("b.txt").write_bytes(b"\x00hello")
    Path("c.txt").write_bytes(b"\xff")
    result = run(
        ".", "--dry-run", "--manifest", "plan.json", "-o", "out", "--max-tokens", "80"
    )
    assert result.exit_code == 0
    assert "example-text-only" not in result.stdout
    assert not Path("out").exists() and not Path("plan.json").exists()
    report = json.loads(result.stdout)
    assert [r["status"] for r in report["files"]] == ["included", "binary", "non_utf8"]
    assert report["files"][0]["bytes"] == 17


def test_preserve_existing_output_on_bad_input_or_empty_budget():
    out = Path("out")
    out.write_text("existing")
    Path("new.txt").write_text("content")
    for args, stdin in [
        (["new.txt"], "absent.txt"),
        (["new.txt", "--max-tokens", "1"], ""),
        (["new.txt", "--manifest", "./out"], ""),
        (["out"], ""),
        (["new.txt", "--max-tokens", "0"], ""),
    ]:
        assert run(*args, "-o", "out", stdin=stdin).exit_code != 0
        assert out.read_text() == "existing"


def test_ordinary_run_does_not_load_tokenizer(monkeypatch):
    def unexpected(*_):
        raise AssertionError("unmetered calls should not load a vocabulary")

    monkeypatch.setattr(tiktoken, "get_encoding", unexpected)
    Path("test").write_text("hello")
    result = run("test", "test", "-c")
    assert result.exit_code == 0
    assert (
        result.stdout.count("<documents>")
        == result.stdout.count("<document index=")
        == 1
    )


def test_first_matching_focus_pattern_wins_with_stable_ties():
    for f in ["a.py", "b.txt", "c.py", "d.txt"]:
        Path(f).write_text(f)
    result = run(".", "--focus", "d.*", "--focus", "*.py", "--dry-run")
    paths = [row["path"] for row in json.loads(result.stdout)["files"]]
    assert paths == ["./d.txt", "./a.py", "./c.py", "./b.txt"]
