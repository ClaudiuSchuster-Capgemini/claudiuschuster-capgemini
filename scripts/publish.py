"""Publish figures/ as one fast-forward on main without touching the checkout."""

import argparse
from pathlib import Path
import re
import subprocess

REPO = "claudiuschuster-capgemini/claudiuschuster-capgemini"
REF = "refs/heads/main"
FILES = ("README.md", "mix.svg", "rhythm.svg", "work.svg", "pulse.svg", "year.svg")


def git(*args, data=None, binary=False):
    output = subprocess.run(
        ["git", *args], input=data, stdout=subprocess.PIPE,
        check=True, timeout=60,
    ).stdout
    return output if binary else output.decode().strip()


def is_profile_remote(url):
    # Only the owner and repository names can change capitalization.
    for prefix in ("git@github.com:", "https://github.com/"):
        if url.startswith(prefix) and url.endswith(".git"):
            slug = url[len(prefix):-4]
            return slug.isascii() and slug.lower() == REPO
    return False


def remote_commit(ref):
    lines = git("ls-remote", "--refs", "origin", ref).splitlines()
    if not lines:
        return None
    if len(lines) != 1 or lines[0].split()[1] != ref:
        raise ValueError("Unexpected remote ref")
    return lines[0].split()[0]


def profile_entries(commit):
    # Reuse every unrelated tree entry verbatim, including modes and raw names.
    entries = git("ls-tree", "-z", commit, binary=True).split(b"\0")[:-1]
    keep = []
    for entry in entries:
        if entry.partition(b"\t")[2] != b"figures":
            keep.append(entry)
            continue
        if not entry.startswith(b"040000 tree "):
            raise ValueError("Expected a figures directory")
        actual = git("ls-tree", "-z", "--format=%(objectmode) %(objecttype) %(path)",
                     f"{commit}:figures", binary=True)
        allowed = b"".join(f"100644 blob {name}\0".encode() for name in sorted(FILES))
        if actual != allowed:
            raise ValueError("Unrecognized contents in figures/")
    return keep


def publish(directory, expected_main):
    if directory.is_symlink() or {p.name for p in directory.iterdir()} != set(FILES):
        raise ValueError("Unexpected output files")
    if not re.fullmatch(r"[0-9a-f]{40}", expected_main) or remote_commit(REF) != expected_main:
        raise ValueError("The profile changed during rendering")
    root = profile_entries(expected_main)
    files = []
    for name in FILES:
        path = directory / name
        if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= 100_000:
            raise ValueError("Unexpected generated file")
        blob = git("hash-object", "-w", "--stdin", data=path.read_bytes())
        files.append(f"100644 blob {blob}\t{name}\0".encode())

    figures = git("mktree", "-z", data=b"".join(files))
    root.append(f"040000 tree {figures}\tfigures".encode())
    tree = git("mktree", "-z", data=b"\0".join(root) + b"\0")
    if tree == git("rev-parse", f"{expected_main}^{{tree}}"):
        print("Profile figures unchanged.")
        return expected_main

    new = git("commit-tree", tree, "-p", expected_main, "-m", "Refresh the contribution calendar")
    # Require exactly one parent, then compare the remote to that same parent
    # at push time. An ordinary push alone would accept a concurrent rewind.
    if git("rev-list", "--parents", "-1", new) != f"{new} {expected_main}":
        raise ValueError("Expected a direct fast-forward")
    if remote_commit(REF) != expected_main:
        raise ValueError("Remote changed before publication")
    git("push", "--no-follow-tags", f"--force-with-lease={REF}:{expected_main}", "origin", f"{new}:{REF}")
    if remote_commit(REF) != new:
        raise ValueError("Could not verify the published revision")
    print(f"Published {new}")
    return new


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--main", required=True, help="expected main commit")
    args = parser.parse_args()
    if not is_profile_remote(git("remote", "get-url", "--push", "origin")):
        raise SystemExit("Unexpected profile repository")
    publish(args.directory, args.main)
