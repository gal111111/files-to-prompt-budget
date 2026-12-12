"""Whole-file selection with an exact final check of the serialized prompt."""

from pathlib import Path

import click


def _counter(name):
    # No vocabulary download on the original, unmetered CLI path.
    import tiktoken

    try:
        encoder = tiktoken.get_encoding(name)
    except Exception as exc:
        raise click.ClickException(
            f"Cannot load {name}. Cache its vocabulary online first."
        ) from exc

    def count(text):
        return len(encoder.encode_ordinary(text))

    return count


def pack(files, render, *, xml, encoding, limit, measure):
    """Greedy, stable first fit. Keep scanning after an oversized file."""
    count = _counter(encoding) if measure else None
    start, end = ("<documents>\n", "</documents>\n") if xml else ("", "")
    records, blocks = [], []
    accepted = []
    subtotal = count(start) + count(end) if count else 0
    trailing_cost = 0

    for path in files:
        try:
            data = Path(path).read_bytes()
            content = data.decode("utf-8")
        except UnicodeDecodeError:
            click.echo(
                f"Warning: Skipping file {path} due to UnicodeDecodeError", err=True
            )
            records.append({"path": path, "status": "non_utf8", "bytes": len(data)})
            continue
        if "\x00" in content:
            records.append({"path": path, "status": "binary", "bytes": len(data)})
            click.echo(f"Warning: Skipping binary file {path}", err=True)
            continue
        block = render(path, content, len(blocks) + 1)
        cost = count(block) if count else 0
        row = {
            "path": path,
            "bytes": len(data),
            "block_tokens": cost,
            "status": "included",
        }
        records.append(row)
        if limit is not None:
            # Each format closes with a non-space marker and a newline.
            # Resolve BPE merges at the new boundary without re-encoding the
            # entire accumulated prompt. The first block includes the wrapper.
            if not blocks:
                candidate = count(start + block + end)
            else:
                boundary = blocks[-1].rsplit("\n", 2)[-2] + "\n"
                candidate = subtotal - trailing_cost + count(boundary + block + end)
            if candidate > limit:
                row["status"] = "over_budget"
                continue
            subtotal = candidate
            trailing_cost = count(block.rsplit("\n", 2)[-2] + "\n" + end)
        blocks.append(block)
        accepted.append(row)

    # Never rely on a sum of fragment costs for the hard output limit.
    while True:
        text = start + "".join(blocks) + end if blocks else ""
        tokens = count(text) if count else None
        if limit is None or tokens <= limit:
            break
        blocks.pop()
        accepted.pop()["status"] = "over_budget"

    return text, {
        "encoding": encoding,
        "max_tokens": limit,
        "tokens": tokens,
        "included": len(blocks),
        "skipped": len(records) - len(blocks),
        "files": records,
    }
