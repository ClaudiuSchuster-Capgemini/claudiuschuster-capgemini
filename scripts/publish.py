"""Publish only the generated files, with no checkout of the figures branch."""

import argparse
import os
from pathlib import Path
import subprocess
import tempfile

REPO = "claudiuschuster-capgemini/claudiuschuster-capgemini"
REF = "refs/heads/oss-oo/profile-figures"
FILES = ("README.md", "mix.svg", "rhythm.svg", "work.svg", "pulse.svg", "year.svg")


def git(*args, index=None, data=None):
    env = os.environ.copy()
    if index is not None:
        env["GIT_INDEX_FILE"] = str(index)
    return subprocess.run(
        ["git", *args], env=env, input=data, stdout=subprocess.PIPE,
        check=True, timeout=60,
    ).stdout.decode().strip()


def remote_commit(ref):
    lines = git("ls-remote", "--refs", "origin", ref).splitlines()
    if not lines:
        return None
    if len(lines) != 1 or lines[0].split()[1] != ref:
        raise ValueError("Unexpected remote ref")
    return lines[0].split()[0]


def publish(directory, expected_main):
    if {p.name for p in directory.iterdir()} != set(FILES):
        raise ValueError("Unexpected output files")
    if remote_commit("refs/heads/main") != expected_main:
        raise ValueError("The profile changed during rendering")
    old = remote_commit(REF)
    if old:
        git("fetch", "--no-tags", "--depth=1", "origin", REF)
        if git("rev-parse", "FETCH_HEAD") != old:
            raise ValueError("Concurrent update of the figures")
        if sorted(git("ls-tree", "--name-only", old).splitlines()) != sorted(FILES):
            raise ValueError("Unrecognized contents on figures branch")

    with tempfile.TemporaryDirectory() as temp:
        index = Path(temp) / "index"
        git("read-tree", "--empty", index=index)
        for name in FILES:
            path = directory / name
            if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= 100_000:
                raise ValueError("Unexpected generated file")
            blob = git("hash-object", "-w", "--stdin", data=path.read_bytes())
            git("update-index", "--add", "--cacheinfo", f"100644,{blob},{name}", index=index)
        tree = git("write-tree", index=index)
    if old and git("rev-parse", f"{old}^{{tree}}") == tree:
        print("Profile figures unchanged.")
        return old
    parents = ("-p", old) if old else ()
    new = git("commit-tree", tree, *parents, "-m", "Refresh the contribution calendar")
    if remote_commit("refs/heads/main") != expected_main or remote_commit(REF) != old:
        raise ValueError("Remote changed before publication")
    git("push", "--no-follow-tags", "origin", f"{new}:{REF}")
    if remote_commit(REF) != new:
        raise ValueError("Could not verify the published revision")
    print(f"Published {new}")
    return new


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--main", required=True, help="expected main commit")
    args = parser.parse_args()
    if git("remote", "get-url", "--push", "origin") not in (
        f"git@github.com:{REPO}.git", f"https://github.com/{REPO}.git",
    ):
        raise SystemExit("Unexpected profile repository")
    publish(args.directory, args.main)
