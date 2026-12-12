# Prompt Budget

Pack **whole files** into a token limit for an AI code review. Put the important
files first. See what fits before copying anything into a chat.

[中文快速開始](README.zh.md) · [Download a wheel](https://github.com/gal111111/files-to-prompt-budget/releases/latest) · [Tests](https://github.com/gal111111/files-to-prompt-budget/actions/workflows/test.yml)

An independent fork of Simon Willison’s [files-to-prompt 0.6](https://github.com/simonw/files-to-prompt/tree/1b234ff6dccb2ca3e56b5c256696558fb85306dc),
modified by gal111111. The original tool combines files. This fork adds
token-aware selection, focus patterns, JSON previews and directory-scoped ignore
rules. It has its own command and package so you can install both.

## Try it on this repository

Use Python 3.10 or newer. The first measured run downloads the selected
[tiktoken](https://github.com/openai/tiktoken) vocabulary. Counting then runs locally.
No API key is needed and no source files are uploaded.

```sh
git clone https://github.com/gal111111/files-to-prompt-budget.git
cd files-to-prompt-budget
python -m venv .venv
. .venv/bin/activate
python -m pip install .
prompt-budget files_to_prompt_budget -e py -m --focus 'packing.py' --max-tokens 1400 --dry-run
```

Preview the plan on stdout as JSON. Drop `--dry-run` to create the files.

```sh
prompt-budget files_to_prompt_budget -e py -m --focus 'packing.py' --max-tokens 1400 \
  -o review.md --manifest plan.json
```

Example measured on this checkout with `o200k_base`:

| Candidate | Tokens in its formatted block | Decision |
| --- | ---: | --- |
| packing.py | 716 | Included first by focus |
| \_\_init\_\_.py | 14 | Included |
| \_\_main\_\_.py | 31 | Included |
| cli.py | 1,853 | Skipped |
| discovery.py | 1,020 | Skipped |

The prompt uses **761 / 1,400 tokens**. Paths, wrappers, line numbers and even
filenames change the count. File bytes and individual block counts appear in
`plan.json`. Use the final `tokens` field for the serialized total.

## Recipes

**Start with the failing test**, then try implementation files and everything else.
Quote globs so the shell passes them through unchanged.

```sh
prompt-budget tests src --focus 'test_login.py' --focus 'auth*.py' -e py -n -m \
  --max-tokens 8000 -o review.md --manifest plan.json
```

**Review just the staged files**, including names with spaces.

```sh
git diff --cached --name-only -z --diff-filter=ACMR | prompt-budget -0 -m --max-tokens 6000
```

This reads current working-tree contents for those paths. Check for unstaged edits.

**Estimate a directory** without emitting its text.

```sh
prompt-budget . -e py --encoding cl100k_base --dry-run
```

## What the limit means

- `--focus GLOB` prioritizes a full path or basename. The first matching pattern
  wins. Order is stable within each priority. Unmatched paths are tried last.
- `--max-tokens N` admits complete blocks in order. Oversized files are skipped
  and smaller files can still fit later. This greedy selection can leave room
  unused. If none fit, a normal run fails and leaves an existing output intact.
- `--dry-run` writes JSON to stdout without creating or replacing the prompt or
  manifest. `--manifest FILE` saves a separate report during a normal run.
  Reports include paths, sizes and decisions, without source contents.
- `--encoding` supports `o200k_base` (default) and `cl100k_base`. The final text is
  counted as ordinary text including the closing wrapper. Reserve extra space
  for questions, chat framing, tools and replies. Other tokenizers can differ.
- Output is UTF-8. The original plain text, `-m` Markdown and `-c` XML-style
  formats support `-n` line numbers. XML-style output contains raw file contents.
  Use `-o` for a file or leave it out for stdout. Diagnostics go to stderr.

## Choosing files

Repeat `-e py -e md` for extensions, `--ignore '*.log'` for name filters, or
`--ignore-files-only` to limit those patterns to files. Hidden entries and
Git-ignored paths are skipped by default in directory scans. The immediate
parent's and nested ignore files are applied with
[pathspec](https://github.com/cpburnz/python-pathspec). Use `--include-hidden`
or `--ignore-gitignore` deliberately. Symlinks, .git entries, repeated files
and specified destinations are skipped. Explicit file paths, including stdin,
bypass directory filters. Review the plan and resulting text before sharing.
Only use manageable text inputs as files are read into memory.

## Development and attribution

```sh
python -m pip install -e '.[test]'
python -m pytest
```

The changes address the use cases in upstream [issue #65](https://github.com/simonw/files-to-prompt/issues/65)
and [issue #48](https://github.com/simonw/files-to-prompt/issues/48) through local
counting and user-defined priority. There is no model call or automatic relevance
ranking. See [NOTICE](NOTICE) and the original [Apache 2.0 license](LICENSE).
