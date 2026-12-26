"""What jj does in the cases the design depends on. Throwaway repositories only.

    python3 repositories.py <jj program> <new empty folder>

HOME, XDG_CONFIG_HOME and JJ_CONFIG all point into the new folder. The remote is a folder, no network.
"""

import os
import subprocess
import sys
from pathlib import Path

JJ, LAB = sys.argv[1], Path(sys.argv[2])
if LAB.exists():
    sys.exit(f"{LAB} exists")
(LAB / "xdg").mkdir(parents=True)
(LAB / "home").mkdir()
(LAB / "jj.toml").write_text('[user]\nname = "Lab"\nemail = "lab@example.invalid"\n')
ENV = {"HOME": str(LAB / "home"), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8",
       "XDG_CONFIG_HOME": str(LAB / "xdg"), "JJ_CONFIG": str(LAB / "jj.toml"),
       "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
       "GIT_AUTHOR_NAME": "Lab", "GIT_AUTHOR_EMAIL": "lab@example.invalid",
       "GIT_COMMITTER_NAME": "Lab", "GIT_COMMITTER_EMAIL": "lab@example.invalid"}


def run(argv, cwd, ok=True):
    p = subprocess.run(argv, cwd=cwd, env=ENV, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
    if ok and p.returncode:
        raise SystemExit(f"{argv} in {cwd} failed: {p.stderr}")
    return p


def jj(cwd, *words, ok=True):
    return run([JJ, "--no-pager", "--color=never", *words], cwd, ok)


def read(cwd, revset, template):
    """What a timer may do: a read that records nothing."""
    return jj(cwd, "--ignore-working-copy", "log", "--no-graph", "-r", revset, "-T", template).stdout.strip()


def git(cwd, *words, ok=True):
    return run(["/usr/bin/git", *words], cwd, ok).stdout.strip()


def commit(cwd, name):
    (cwd / f"{name}.txt").write_text(name + "\n")
    git(cwd, "add", f"{name}.txt")
    git(cwd, "commit", "-q", "-m", name)


def head(repo):
    """git's HEAD, read from its files as the project chip does: on a branch or not, and which commit."""
    dot = repo / ".git"
    folder = dot if dot.is_dir() else (repo / dot.read_text().split("gitdir: ")[1].strip())
    kind = "on a branch" if (folder / "HEAD").read_text().startswith("ref:") else "detached"
    return kind, git(repo, "rev-parse", "HEAD")


def agree(label, repo):
    kind, commit_id = head(repo)
    parents = read(repo, "@-", 'commit_id ++ "\\n"').split()
    at = read(repo, "@", 'change_id.shortest(4) ++ " on " ++ parents.map(|c| c.description().first_line()).join(", ")')
    now = git(repo, "log", "-1", "--format=%s")
    print(f"   {label:58} git: {kind}, at '{now}' | jj: {at} | HEAD is the parent of @: {commit_id in parents}")


print(run([JJ, "--version"], LAB).stdout.strip())
seed = remote = LAB / "seed"  # the clones below fetch straight from this folder
git(LAB, "init", "-q", "-b", "main", str(seed))
commit(seed, "base")

print("\n## 1. Who moved last, git or jj?")
trial = LAB / "trial"
git(LAB, "clone", "-q", str(remote), str(trial))
jj(LAB, "git", "init", "--colocate", str(trial))
agree("jj was just added to a git clone", trial)
commit(trial, "git-one")
commit(trial, "git-two")
agree("then a git user makes two commits, and never runs jj", trial)
user = LAB / "user"
jj(LAB, "git", "clone", "--colocate", str(remote), str(user))
(user / "work.txt").write_text("1\n")
jj(user, "commit", "-m", "jj-one")
agree("a jj user, after jj commit", user)
git(user, "switch", "-q", "main")
agree("the same person runs: git switch main", user)
jj(user, "status")
agree("then any jj command", user)
git(user, "commit", "-q", "--allow-empty", "-m", "typed-git-commit")
agree("the same person runs: git commit", user)
jj(user, "status")
second = LAB / "second"
jj(user, "new", "main@origin", "-m", "shared parent")
(user / "p.txt").write_text("1\n")
jj(user, "new")
jj(user, "workspace", "add", "--name", "second", "-r", "@-", str(second))
agree("a second workspace, just made", second)
jj(user, "describe", "-r", "@-", "-m", "shared parent, reworded")
agree("its parent is reworded from the first workspace", second)
jj(second, "status", ok=False)
agree("then a jj command there", second)

print("\n## 2. The operation's file name, watched instead of running jj")


def heads(repo):
    return sorted(p.name[:8] for p in (repo / ".jj" / "repo" / "op_heads" / "heads").iterdir())


for label, action in (
    ("a read with --ignore-working-copy", lambda: read(user, "@", "change_id")),
    ("a file is edited, no jj command", lambda: (user / "work.txt").write_text("2\n")),
    ("git commit in the second workspace, no jj command", lambda: git(second, "commit", "-q", "--allow-empty", "-m", "x")),
    ("jj describe", lambda: jj(user, "describe", "-m", "named")),
    ("jj new in the second workspace", lambda: jj(second, "new", ok=False)),
    ("jj log, which records the working copy", lambda: ((user / "work.txt").write_text("3\n"), jj(user, "log", "-n", "1"))),
):
    before = heads(user)
    action()
    print(f"   {label:58} {'changed' if heads(user) != before else 'same'}")

print("\n## 3. The bookmark on the label, before and after a fetch")
far = LAB / "far"
jj(LAB, "git", "clone", "--colocate", str(remote), str(far))
for n in ("a", "b"):
    (far / f"{n}.txt").write_text(n)
    jj(far, "commit", "-m", f"mine-{n}")


def label(when):
    nearest = read(far, "heads(::@ & bookmarks())", 'local_bookmarks.map(|b| b.name()).join(" ")')
    counts = [jj(far, "--ignore-working-copy", "log", "--count", "-r", r).stdout.strip() for r in ("trunk()..@", "@..trunk()")]
    trunk = read(far, "trunk()", 'remote_bookmarks.map(|b| b.name() ++ "@" ++ b.remote()).join(" ")')
    print(f"   {when:14} nearest bookmark: {nearest or 'none':6} | trunk() is {trunk} | trunk()..@ = {counts[0]} | @..trunk() = {counts[1]}")


label("before")
for n in ("n1", "n2", "n3"):
    commit(seed, n)
jj(far, "git", "fetch")
label("after a fetch")

print("\n## 4. Where a separate copy should start")
for base in ("@", "@-"):
    repo, copy = LAB / f"start{'-at' if base == '@' else '-parent'}", LAB / f"copy{'-at' if base == '@' else '-parent'}"
    jj(LAB, "git", "clone", "--no-colocate", str(remote), str(repo))
    (repo / "wip.txt").write_text("1\n")
    jj(repo, "workspace", "add", "--name", "agent", "-r", base, str(copy))
    has = (copy / "wip.txt").exists()
    (repo / "wip.txt").write_text("2\n")
    jj(repo, "status")
    p = jj(copy, "status", ok=False)
    print(f"   -r {base:3} has the person's current work: {str(has):5} | after the person's next edit, jj status in the copy: exit {p.returncode} "
          f"{(p.stderr.strip().splitlines() or [''])[0][:70]}")

print("\n## 5. jj workspace remove")
home = LAB / "rm"
jj(LAB, "git", "clone", "--no-colocate", str(remote), str(home))
(home / ".gitignore").write_text("*.log\n")
jj(home, "commit", "-m", "ignore logs")
for name, content in (("clean", None), ("edited", ("new.txt", "work\n")), ("ignored", ("debug.log", "notes\n")),
                      ("large", ("big.bin", "x" * (1024 * 1024 + 1)))):
    ws = LAB / f"rm-{name}"
    jj(home, "workspace", "add", "--name", name, "-r", "@-", str(ws))
    if content:
        (ws / content[0]).write_text(content[1])
    shown = jj(ws, "status").stdout
    listed = bool(content) and content[0] in shown
    p = jj(home, "workspace", "remove", name, ok=False)
    kept = jj(home, "--ignore-working-copy", "log", "--no-graph", "-r", f"all() & files({content[0]!r})" if content else "none()",
              "-T", 'change_id.shortest(4) ++ " "').stdout.strip()
    print(f"   {name:8} jj status names the file: {str(listed) if content else '-':5} | exit {p.returncode} | folder gone: {not ws.exists()} | "
          f"the file is in a change: {kept or 'no'} | {(p.stderr.strip().splitlines() or [''])[-1].replace(str(LAB.resolve()), '<lab>')}")

print("\n## 6. HEAD is not the parent of @: did git move, or did jj, from another workspace?")


def who(label, repo):
    """Compare HEAD with @- and, when they differ, ask jj what HEAD is. Records nothing."""
    _, now = head(repo)
    if now in read(repo, "@-", 'commit_id ++ "\\n"').split():
        print(f"   {label:62} same")
        return
    p = jj(repo, "--ignore-working-copy", "log", "--no-graph", "-r", now, "-T", 'if(self.hidden(), "a version jj has replaced", "a commit jj shows")', ok=False)
    print(f"   {label:62} differ, HEAD is {p.stdout.strip() or 'unknown to jj'}")


who("a git clone with a forgotten .jj, after two git commits", trial)
both = LAB / "both"
jj(LAB, "git", "clone", "--colocate", str(remote), str(both))
(both / "a.txt").write_text("1\n")
jj(both, "commit", "-m", "mine")
who("a jj user, after jj commit", both)
git(both, "switch", "-q", "main")
who("after git switch main", both)
jj(both, "status")
jj(both, "new", 'description("mine\\n")')
side = LAB / "side"
jj(both, "workspace", "add", "--name", "side", "-r", "trunk()", str(side))
who("a second workspace, just made", side)
jj(side, "describe", "-r", 'description("mine\\n")', "-m", "mine, reworded in the second workspace")
who("the first workspace, after its parent was rewritten elsewhere", both)
p = jj(both, "status", ok=False)
print(f"   then jj status in the first workspace: exit {p.returncode} {(p.stderr.strip().splitlines() or [''])[0][:80]}")
who("the first workspace, after that jj status", both)
