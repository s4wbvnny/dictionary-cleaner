#!/usr/bin/env python3
"""Remove duplicate lines from one or more wordlists.

The previous implementation cleared its in-memory set every 10,000 words and
never read the spill file back, so duplicates that reappeared after a batch
boundary were kept. This version uses a temporary SQLite database as an exact,
disk-backed set: memory stays flat while deduplication remains global for the
whole file.

The rewrite is atomic (write to a sibling temp file, then os.replace) and keeps
the original file permissions.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import stat
import sys
import tempfile

try:
    from tqdm import tqdm
except ImportError:  # progress bars are optional
    tqdm = None

BATCH_SIZE = 10_000


def clean_file(path: str, keep_empty: bool, show_progress: bool, db_dir: str | None = None) -> tuple[int, int]:
    """Deduplicate path in place. Returns (lines_read, lines_written)."""
    directory = os.path.dirname(os.path.abspath(path))
    input_size = os.path.getsize(path)
    original_mode = stat.S_IMODE(os.stat(path).st_mode)

    out_fd, out_path = tempfile.mkstemp(prefix=os.path.basename(path) + ".", suffix=".tmp", dir=directory)
    os.close(out_fd)

    db_fd, scratch_db = tempfile.mkstemp(prefix="wordlist-", suffix=".sqlite3", dir=db_dir)
    os.close(db_fd)
    os.unlink(scratch_db)  # let SQLite create it itself

    lines_read = 0
    lines_written = 0

    connection = sqlite3.connect(scratch_db)
    try:
        # The database is disposable, so durability does not matter.
        connection.execute("PRAGMA journal_mode = OFF")
        connection.execute("PRAGMA synchronous = OFF")
        connection.execute("PRAGMA temp_store = MEMORY")
        connection.execute("CREATE TABLE seen (word BLOB PRIMARY KEY) WITHOUT ROWID")

        progress = None
        if show_progress and tqdm is not None and input_size:
            progress = tqdm(total=input_size, unit="B", unit_scale=True, desc=f"[+] {os.path.basename(path)}")

        with open(path, "rb") as infile, open(out_path, "wb") as outfile:
            for raw_line in infile:
                lines_read += 1
                word = raw_line.strip()
                if not word and not keep_empty:
                    if progress is not None:
                        progress.update(len(raw_line))
                    continue

                cursor = connection.execute("INSERT OR IGNORE INTO seen (word) VALUES (?)", (word,))
                if cursor.rowcount:
                    outfile.write(word + b"\n")
                    lines_written += 1

                if lines_read % BATCH_SIZE == 0:
                    connection.commit()
                if progress is not None:
                    progress.update(len(raw_line))

        connection.commit()
        if progress is not None:
            progress.close()

        os.chmod(out_path, original_mode)
        os.replace(out_path, path)
    except BaseException:
        # Leave the original file untouched if anything fails mid-run.
        try:
            os.unlink(out_path)
        except FileNotFoundError:
            pass
        raise
    finally:
        connection.close()
        try:
            os.unlink(scratch_db)
        except FileNotFoundError:
            pass

    return lines_read, lines_written


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Remove duplicate lines from wordlists using a disk-backed set.",
    )
    parser.add_argument("files", nargs="+", help="wordlist files to clean in place")
    parser.add_argument("--keep-empty", action="store_true", help="keep blank lines (still deduplicated)")
    parser.add_argument("--no-progress", action="store_true", help="disable the progress bar")
    parser.add_argument(
        "--db-dir",
        default=None,
        help="directory for the temporary SQLite scratch database (default: system temp)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    failures = 0

    for path in args.files:
        if not os.path.isfile(path):
            print(f"[-] File not found: {path}", file=sys.stderr)
            failures += 1
            continue

        print(f"[+] Processing file: {path}")
        read, written = clean_file(
            path,
            keep_empty=args.keep_empty,
            show_progress=not args.no_progress,
            db_dir=args.db_dir,
        )
        removed = read - written
        print(f"[+] Done: {written} unique lines kept, {removed} duplicate/blank lines removed")

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
