# File Integrity Checker

A lightweight Python command-line project for checking whether files in a directory have changed since a known baseline. It uses SHA-256 hashes and reads files in 1 MiB chunks.

## Features

- Creates a JSON manifest of relative file paths and SHA-256 hashes.
- Detects added, removed, modified and unchanged files.
- Scans nested directories without following symbolic links.
- Prevents accidental replacement of an existing manifest.
- Includes built-in tests and uses only the Python standard library.

## Usage

Requires Python 3.8 or newer.

```bash
python integrity_checker.py snapshot ./my-folder --manifest baseline.json
python integrity_checker.py verify ./my-folder --manifest baseline.json
python integrity_checker.py self-test
```

Example verification output:

```text
ADDED: 1
  'new.txt'
REMOVED: 0
MODIFIED: 1
  'notes.txt'
UNCHANGED: 3
Changes detected.
```

Exit codes: 0 = success or unchanged, 1 = changes detected, 2 = operational error.

The manifest itself, symbolic links, .git and __pycache__ directories are excluded. Store the baseline somewhere trusted: a person who can change both files and the manifest can defeat the comparison. This is a local integrity-checking utility, not a real-time monitoring system.
