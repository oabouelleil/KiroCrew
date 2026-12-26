"""Can jj show the edits on disk without recording them? Throwaway repositories only.

    python3 looking_without_recording.py <jj program>

A look is two commands: `jj status` with two options, and one read at the operation that its text names.
Every setting stands after the subcommand, and `snapshot.auto-track` last. The last part shows why.
Everything happens in a temporary folder with its own home, jj settings and git settings. No network.
"""

import hashlib
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

JJ = str(Path(sys.argv[1]).resolve())
READ, NONE = "--ignore-working-copy", "--config=snapshot.auto-track='none()'"
LOOK = ("--no-integrate-operation", "status", NONE)
FILES = ("log", "--no-graph", "-r", "@", "-T",
         'change_id.shortest(4) ++ ": " ++ self.diff().files().map(|f| f.status_char() ++ " " ++ f.path()).join(", ")')
PARENT = ("log", "--no-graph", "-r", "@-", "-T", "description.first_line()")
OWN_REFS, OWN_FILES = "jj's own refs in the git store", "files in jj's own store"
COUNTED = (OWN_REFS, OWN_FILES)


def main(top):
    for name in ("home", "xdg"):
        (top / name).mkdir()
    (top / "jj.toml").write_text('[user]\nname = "Lab"\nemail = "lab@example.invalid"\n')
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "HOME": str(top / "home"), "XDG_CONFIG_HOME": str(top / "xdg"),
           "JJ_CONFIG": str(top / "jj.toml"), "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
           "GIT_AUTHOR_NAME": "Lab", "GIT_AUTHOR_EMAIL": "lab@example.invalid",
           "GIT_COMMITTER_NAME": "Lab", "GIT_COMMITTER_EMAIL": "lab@example.invalid"}

    def run(argv, cwd):
        return subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=120)

    def jj(cwd, *words):
        return run([JJ, "--no-pager", "--color=never", *words], cwd)

    def read(cwd, *words):
        return jj(cwd, READ, "--at-operation=@", *words)

    def look(cwd, *words):
        """What `words` shows, with the files on disk. Third: the files that jj doesn't track yet."""
        status = jj(cwd, *LOOK)
        if status.returncode:
            return status, "", []
        new = [line[2:] for line in status.stdout.splitlines() if line.startswith("? ")]
        return status, read_at_kept(cwd, status, *words), new

    def read_at_kept(cwd, done, *words):
        """A read at the operation that `done` kept to itself, or at the newest one if there is none."""
        kept = re.findall(r"no-integrate-operation was requested: ([0-9a-f]+)", done.stderr)
        return jj(cwd, READ, f"--at-operation={kept[-1] if kept else '@'}", *words).stdout.strip()

    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()[:8] if path.is_file() else "-"

    def state(repo):
        """Everything a person or another tool could notice afterwards."""
        store = repo / ".jj/repo/store"
        gitdir = (store / (store / "git_target").read_text().strip()).resolve()
        refs = run(["git", f"--git-dir={gitdir}", "for-each-ref", "--format=%(refname) %(objectname)"], top).stdout.splitlines()
        return {
            "the list of operations": jj(repo, READ, "op", "log", "--no-graph", "-T", 'id ++ "\\n"').stdout,
            "jj's working copy state": [digest(repo / ".jj/working_copy" / name) for name in ("tree_state", "checkout")],
            "git's HEAD": (gitdir / "HEAD").read_text(),
            "git's index": digest(gitdir / "index"),
            "branches, tags and remote branches": [r for r in refs if not r.startswith("refs/jj/")],
            "files on disk": sorted((p.name, digest(p)) for p in repo.iterdir() if p.is_file()),
            OWN_REFS: sum(r.startswith("refs/jj/") for r in refs),
            OWN_FILES: sum(p.is_file() for p in (repo / ".jj/repo/op_store").rglob("*")),
        }

    def show(label, repo, how, *words):
        before = state(repo)
        if how == "look":
            done, shows, new = look(repo, *words)
        else:
            done = (read if how == "read" else jj)(repo, *words)
            shows, new = done.stdout.strip(), []
        after = state(repo)
        changed = [f"{name} ({before[name]} -> {after[name]})" if name in COUNTED else name for name in before if before[name] != after[name]]
        print(f"   {label}\n      exit {done.returncode}, shows: {shows or '(nothing)'}{', not tracked yet: ' + ', '.join(new) if new else ''}")
        for line in done.stderr.splitlines():
            if line.startswith(("Error", "Warning")):
                print(f"      says: {line.split(' (')[0].strip()}")
        print(f"      changed: {', '.join(changed) or 'nothing'}")

    print(jj(top, "--version").stdout.strip())
    for kind, flag in (("with .git", "--colocate"), ("without .git", "--no-colocate")):
        print(f"\n## A repository {kind}")
        repo = top / flag.strip("-")
        jj(top, "git", "init", flag, str(repo))
        (repo / ".gitignore").write_text("*.log\n")
        (repo / "a.txt").write_text("one\n")
        jj(repo, "commit", "-m", "first")
        jj(repo, "describe", "-m", "my work")
        show("a look, nothing edited", repo, "look", *FILES)
        (repo / "new.txt").write_text("new\n")
        show("only a new file. A look", repo, "look", *FILES)
        (repo / "a.txt").write_text("two\n")
        (repo / "debug.log").write_text("ignored\n")
        show("and one file edited, one ignored. A read", repo, "read", *FILES)
        show("a look", repo, "look", *FILES)
        (repo / "big.bin").write_text("x" * (1024 * 1024 + 1))
        show("a file over 1 MiB added. A look", repo, "look", *FILES)
        (repo / "big.bin").unlink()
        show("then an ordinary jj command", repo, "ordinary", *FILES)
        two = jj(repo, READ, "log", "--no-graph", "-r", "divergent()", "-T", '"yes"').stdout
        print(f"      two versions of one change: {two or 'no'}")

        other = top / f"{repo.name}-second"
        jj(repo, "workspace", "add", "--name", "second", "-r", "@-", str(other))
        jj(repo, "describe", "-r", "@-", "-m", "first, with another text")
        done, shows, _ = look(other, *PARENT)
        print(f"   another workspace gave the parent another text. A look\n      exit {done.returncode}, shows: {shows}")
        jj(repo, "new", "@-")
        (repo / "a.txt").write_text("changed from the first workspace\n")
        jj(repo, "squash", "-u")
        done = look(other, *FILES)[0]
        print(f"   another workspace changed the parent's files. A look\n      exit {done.returncode}, says: {done.stderr.split(' (')[0].splitlines()[0]}")

    print("\n## git moved last")
    repo = top / "colocate"
    run(["git", "commit", "-q", "--allow-empty", "-m", "typed in git, no edits"], repo)
    show("git commit without a change. A read of the parent", repo, "read", *PARENT)
    show("a look", repo, "look", *PARENT)
    jj(repo, "status")
    (repo / "a.txt").write_text("an edit that jj has not recorded\n")
    run(["git", "commit", "-q", "-a", "-m", "typed in git, with an edit"], repo)
    show("git commit with an edit that jj has not recorded. A read of the parent", repo, "read", *PARENT)
    show("a look", repo, "look", *PARENT)
    show("then an ordinary jj command", repo, "ordinary", *PARENT)

    print("\n## What git shows of the looks: 10 edits, a look after each")
    (repo / "gone.txt").write_text("deleted again below\n")
    look(repo, *FILES)
    (repo / "gone.txt").unlink()

    def commits(*words):
        return int(run(["git", "rev-list", "--count", *words], repo).stdout)

    all_before, head_before = commits("--all"), commits("HEAD")
    for n in range(10):
        (repo / "a.txt").write_text(f"edit {n}\n")
        look(repo, *FILES)
    print(f"   commits in git log: {head_before} -> {commits('HEAD')}, in git log --all: {all_before} -> {commits('--all')}")
    kept = run(["git", "log", "--all", "--format=%h", "--", "gone.txt"], repo).stdout.split()
    print(f"   a new file that was there for one look and then deleted: in {len(kept)} of them")
    bare = top / "remote.git"
    run(["git", "init", "-q", "--bare", str(bare)], top)
    run(["git", "push", "-q", str(bare), "HEAD:refs/heads/main"], repo)
    print(f"   commits that git push HEAD sent: {run(['git', f'--git-dir={bare}', 'rev-list', '--count', '--all'], top).stdout.strip()}")

    print("\n## Two newest operations, as after two commands at the same moment")
    repo = top / "no-colocate"
    heads = repo / ".jj/repo/op_heads/heads"
    jj(repo, READ, "--at-operation=@-", "bookmark", "create", "-r", "@-", "from-an-older-operation")
    (repo / "a.txt").write_text("while there are two\n")
    print(f"   newest operations: {len(list(heads.iterdir()))}")
    for label, ask in (("a read of the newest one", lambda: read(repo, *FILES)), ("a look", lambda: look(repo, *FILES)[0]), ("then an ordinary jj command", lambda: jj(repo, *FILES))):
        done = ask()
        said = done.stderr.splitlines()[0] if done.stderr else "nothing"
        print(f"   {label}: exit {done.returncode}, says {re.sub(r'[0-9a-f]{40,}', '<id>', said)}")
        print(f"      newest operations: {len(list(heads.iterdir()))}")

    print("\n## What stays behind: five looks, over a second apart, with one edit that isn't recorded")
    for kind in ("colocate", "no-colocate"):
        repo = top / kind
        jj(repo, "status")
        (repo / "a.txt").write_text("again\n")
        counts, changes, versions = [[state(repo)[name] for name in COUNTED]], set(), set()
        for _ in range(5):
            time.sleep(1.1)
            change, commit = look(repo, "log", "--no-graph", "-r", "@", "-T", 'change_id ++ " " ++ commit_id')[1].split()
            changes.add(change)
            versions.add(commit)
            counts.append([state(repo)[name] for name in COUNTED])
        print(f"   {'with' if kind == 'colocate' else 'without'} .git")
        for name, numbers in zip(COUNTED, zip(*counts)):
            print(f"      {name}: {', '.join(map(str, numbers))}")
        print(f"      change IDs: {len(changes)}, commit IDs: {len(versions)}")
        jj(repo, "util", "gc", "--expire=now")
        after = state(repo)
        print(f"      after jj util gc --expire=now: {', '.join(f'{after[name]} {name}' for name in COUNTED)}")

    def edited(name, flag, place="a.txt"):
        repo = top / name
        jj(top, "git", "init", flag, str(repo))
        (repo / place).parent.mkdir(parents=True, exist_ok=True)
        (repo / place).write_text("first\n")
        jj(repo, "commit", "-m", "first")
        (repo / place).write_text("edited\n")
        return repo

    def on_disk(repo):
        return [sum(p.is_file() for p in (repo / name).rglob("*")) for name in (".jj", ".git")]

    print("\n   All files on disk, counted over 20 edits with one command after each. For each edit there stay:")
    for flag in ("--colocate", "--no-colocate"):
        for place in ("a.txt", "one/two/a.txt"):
            said = []
            for command in (LOOK, ("status",)):
                repo = edited(f"count{flag}{len(place)}{len(said)}", flag, place)
                before = on_disk(repo)
                for n in range(20):
                    (repo / place).write_text(f"edit {n}\n")
                    jj(repo, *command)
                in_jj, in_git = ((b - a) / 20 for a, b in zip(before, on_disk(repo)))
                said.append(f"{in_jj + in_git:g} files ({in_jj:g} in .jj, {in_git:g} in .git)")
            print(f"      {'with .git,' if flag == '--colocate' else 'without .git,':13} {place + ' edited:':21} a look {said[0]}, an ordinary jj status {said[1]}")

    print("\n## Where the settings stand. The person's own say auto-track = \"all()\", and there is a new file. Does jj take it?")
    print("   none: --config=snapshot.auto-track='none()'. mark: another --config, kirocrew.run=1. file: a --config-file that says \"all()\" too")
    (top / "jj.toml").write_text((top / "jj.toml").read_text() + '[snapshot]\nauto-track = "all()"\n')
    (top / "file.toml").write_text('[snapshot]\nauto-track = "all()"\n')
    settings = {"none": NONE, "mark": "--config=kirocrew.run=1", "file": f"--config-file={top / 'file.toml'}"}
    warned = 0
    print(f"   {'in front of the subcommand':28} {'after it':18} {'a look':18} jj workspace add")
    for front, behind in (("none", ""), ("none", "mark"), ("none", "file"), ("", "none file"), ("", "none mark"), ("", "file mark none")):
        said = []
        for start, words in ((("--no-integrate-operation",), ("status",)), ((), ("workspace", "add"))):
            repo = edited(f"settings-{front}-{behind.replace(' ', '-')}-{words[0]}", "--colocate")
            (repo / "new.txt").write_text("new\n")
            done = jj(repo, *start, *(settings[s] for s in front.split()), *words, *(settings[s] for s in behind.split()), *(("--name", "copy", f"{repo}-copy") if words[0] == "workspace" else ()))
            warned += done.returncode != 0 or "arning" in done.stderr
            taken = "new.txt" in read_at_kept(repo, done, *FILES)
            said.append(("yes, stored" if start else "yes, in the person's change") if taken else "no")
        print(f"   {front or '-':28} {', '.join(behind.split()) or '-':18} {said[0]:18} {said[1]}")
    print(f"   jj stopped or gave a warning in {warned} of these")


with tempfile.TemporaryDirectory(prefix="jj-look-") as folder:
    main(Path(folder).resolve())
