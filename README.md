# Dictionary Cleaner

Remove duplicate lines from one or more wordlists, in place. Works on huge
files because uniqueness is tracked in a temporary SQLite database instead of
being capped by RAM (or, as in the previous version, reset every 10,000 words).

## Requirements

- Python 3.9+
- `tqdm` (optional, only for the progress bar)

## Installation

```bash
git clone https://github.com/s4wbvnny/dictionary-cleaner
cd dictionary-cleaner
pip3 install -r requirements.txt
```

## Usage

```bash
python3 cleaner.py <file1> [file2 ...]
```

Options:

| Flag | Description |
| --- | --- |
| `--keep-empty` | Keep blank lines (they are still deduplicated) |
| `--no-progress` | Disable the progress bar |
| `--db-dir DIR` | Put the temporary SQLite scratch database on another disk |

Example:

```bash
python3 cleaner.py rockyou.txt custom-wordlist.txt
```

Each file is deduplicated independently and replaced atomically. The original
file mode is preserved.

## How It Works

1. Streams the wordlist line by line.
2. Inserts each line into a temporary SQLite table with a `PRIMARY KEY`, which
   ignores duplicates across the **whole file**, not just the current batch.
3. Writes the first occurrence to a sibling temp file as it goes.
4. Calls `os.replace()` to swap the clean file into place only after the full
   pass succeeds. A crash leaves the original untouched.

Space needed: roughly 2–3× the wordlist size while running (output file plus
SQLite database). Use `--db-dir` to place the scratch database on a roomier
disk.

## License

MIT
