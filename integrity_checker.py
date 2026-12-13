"""Snapshot a directory using SHA-256 and detect content changes."""

import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

CHUNK_SIZE = 1024 * 1024
IGNORED_DIRECTORIES = {".git", "__pycache__"}


def hash_file(path):
    """Read files in bounded chunks rather than loading them into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def collect(root, manifest):
    """Collect hashes for regular files, without following symbolic links."""
    if not root.is_dir():
        raise ValueError(f"Not a directory: {root}")
    manifest = manifest.resolve()
    files = {}

    def walk_error(error):
        raise error

    for current, directories, names in os.walk(root, onerror=walk_error):
        folder = Path(current)
        directories[:] = sorted(
            name for name in directories
            if name not in IGNORED_DIRECTORIES
            and not (folder / name).is_symlink()
        )
        for name in sorted(names):
            path = folder / name
            if path.is_symlink() or not path.is_file():
                continue
            if path.resolve() == manifest:
                continue
            files[path.relative_to(root).as_posix()] = hash_file(path)
    return files


def save_snapshot(root, manifest):
    """Write a new manifest; refuse to overwrite an existing baseline."""
    if manifest.exists() or manifest.is_symlink():
        raise ValueError("Manifest already exists; choose a new filename.")
    files = collect(root, manifest)
    payload = {"version": 1, "algorithm": "sha256", "files": files}
    # Exclusive creation prevents accidentally replacing an existing baseline.
    with manifest.open("x", encoding="utf-8") as output:
        json.dump(payload, output, indent=2, sort_keys=True)
        output.write("\n")
    return len(files)


def load_snapshot(manifest):
    with manifest.open(encoding="utf-8") as stream:
        data = json.load(stream)
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("Unsupported manifest format.")
    if data.get("algorithm") != "sha256" or not isinstance(data.get("files"), dict):
        raise ValueError("Invalid manifest.")
    files = data["files"]
    for path, digest in files.items():
        if (not isinstance(path, str) or not isinstance(digest, str)
                or len(digest) != 64
                or any(c not in "0123456789abcdef" for c in digest)):
            raise ValueError("Invalid file entry in manifest.")
    return files


def compare(baseline, current):
    """Sort changes so repeated reports have deterministic output."""
    old, new = set(baseline), set(current)
    return {
        "added": sorted(new - old),
        "removed": sorted(old - new),
        "modified": sorted(
            path for path in old & new if baseline[path] != current[path]
        ),
        "unchanged": sorted(
            path for path in old & new if baseline[path] == current[path]
        ),
    }


def print_report(results):
    for category in ("added", "removed", "modified", "unchanged"):
        paths = results[category]
        print(f"{category.upper()}: {len(paths)}")
        if category != "unchanged":
            for path in paths:
                print(f"  {path!r}")
    changed = any(results[key] for key in ("added", "removed", "modified"))
    print("Changes detected." if changed else "No changes detected.")
    return int(changed)


def self_test():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        manifest = root / "baseline.json"
        (root / "alpha.txt").write_text("original", encoding="utf-8")
        (root / "beta.txt").write_text("delete me", encoding="utf-8")
        (root / "nested").mkdir()
        (root / "nested" / "gamma.txt").write_bytes(b"unchanged")
        assert save_snapshot(root, manifest) == 3
        baseline = load_snapshot(manifest)
        assert len(compare(baseline, collect(root, manifest))["unchanged"]) == 3

        (root / "alpha.txt").write_text("edited", encoding="utf-8")
        (root / "beta.txt").unlink()
        (root / "new.txt").write_text("added", encoding="utf-8")
        results = compare(baseline, collect(root, manifest))
        assert results == {
            "added": ["new.txt"],
            "removed": ["beta.txt"],
            "modified": ["alpha.txt"],
            "unchanged": ["nested/gamma.txt"],
        }

        try:
            save_snapshot(root, manifest)
        except ValueError:
            pass
        else:
            raise AssertionError("Existing manifest was overwritten")

        (root / ".git").mkdir()
        (root / ".git" / "ignored").write_bytes(b"ignored")
        assert ".git/ignored" not in collect(root, manifest)

        corrupt = root / "bad.json"
        corrupt.write_text('{"version": 99}', encoding="utf-8")
        try:
            load_snapshot(corrupt)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid manifest was accepted")

    print("All self-tests passed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)

    for command in ("snapshot", "verify"):
        subparser = subcommands.add_parser(command)
        subparser.add_argument("directory", type=Path)
        subparser.add_argument("--manifest", type=Path, default=Path("manifest.json"))
    subcommands.add_parser("self-test")

    args = parser.parse_args()
    try:
        if args.command == "self-test":
            self_test()
            return 0
        root = args.directory.resolve()
        manifest = args.manifest.absolute()
        if args.command == "snapshot":
            count = save_snapshot(root, manifest)
            print(f"Saved SHA-256 hashes for {count} files to {manifest}")
            return 0
        baseline = load_snapshot(manifest)
        return print_report(compare(baseline, collect(root, manifest)))
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
