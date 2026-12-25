"""In a folder with both .jj and .git: which tool moved last, and does a look work there? Throwaway repositories only.

    python3 who_moved_last.py <jj program>

Everything happens in a temporary folder with its own home, jj settings and git settings. The remote is a folder, no network.
"""

import subprocess
import sys
import tempfile
import time
from pathlib import Path

JJ = str(Path(sys.argv[1]).resolve())
READ, LOOK = ("--ignore-working-copy", "--at-operation=@"), ("--no-integrate-operation",)
EMPTY = "0" * 40


def main(top):
    for name in ("home", "xdg"):
        (top / name).mkdir()
    (top / "jj.toml").write_text('[user]\nname = "Lab"\nemail = "lab@example.invalid"\n')
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "HOME": str(top / "home"), "XDG_CONFIG_HOME": str(top / "xdg"),
           "JJ_CONFIG": str(top / "jj.toml"), "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
           "GIT_AUTHOR_NAME": "Lab", "GIT_AUTHOR_EMAIL": "lab@example.invalid",
           "GIT_COMMITTER_NAME": "Lab", "GIT_COMMITTER_EMAIL": "lab@example.invalid"}

    def run(argv, cwd, ok=True):
        done = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=120)
        if ok and done.returncode:
            raise SystemExit(f"{argv} in {cwd} failed: {done.stderr}")
        return done

    def jj(cwd, *words, ok=True):
        return run([JJ, "--no-pager", "--color=never", *words], cwd, ok)

    def git(cwd, *words):
        return run(["git", *words], cwd)

    def write(repo, name, text):
        (repo / name).write_text(text)

    def git_folder(repo):
        dot = repo / ".git"
        return dot if dot.is_dir() else Path(dot.read_text().split("gitdir: ")[1].strip())

    def newest_operation(repo):
        store = repo / ".jj" / "repo"
        if store.is_file():
            store = (repo / ".jj" / store.read_text().strip()).resolve()
        return max(p.stat().st_mtime for p in (store / "op_heads" / "heads").iterdir())

    def by_parent(repo):
        """git moved last when HEAD is not a parent of the change, and jj has not replaced that commit itself."""
        now = run(["git", "rev-parse", "--verify", "-q", "HEAD"], repo, ok=False).stdout.strip() or EMPTY
        seen = jj(repo, *READ, "log", "--no-graph", "-r", f"@- | present({now})", "-T",
                  'commit_id ++ if(self.contained_in("@-"), " parent") ++ if(self.hidden(), " replaced") ++ "\\n"').stdout
        return "jj" if any(now in line and " " in line for line in seen.splitlines()) else "git"

    def by_file_times(repo):
        """The same, or git's HEAD or its log is newer than jj's newest operation."""
        folder = git_folder(repo)
        times = [p.stat().st_mtime for p in (folder / "HEAD", folder / "logs" / "HEAD") if p.exists()]
        return "git" if by_parent(repo) == "git" or max(times) > newest_operation(repo) else "jj"

    def by_last_line(repo):
        """The last line of git's log of HEAD: jj's, or newer than jj's newest operation? Only if neither, by_parent, which starts jj."""
        nonlocal without_jj
        log = git_folder(repo) / "logs" / "HEAD"
        lines = log.read_text().splitlines() if log.exists() else []
        without_jj += 1
        if lines and lines[-1].endswith("\texport from jj"):
            return "jj"
        if lines and int(lines[-1].split("\t")[0].split()[-2]) > int(newest_operation(repo)):
            return "git"
        without_jj -= 1
        return by_parent(repo)

    rules = (by_parent, by_file_times, by_last_line)
    right = {rule: 0 for rule in rules}
    total = without_jj = 0

    def state(label, repo, last):
        nonlocal total
        answers = [rule(repo) for rule in rules]
        total += 1
        for rule, answer in zip(rules, answers):
            right[rule] += answer == last
        look = jj(repo, *LOOK, "log", "--no-graph", "-r", "@-", "-T", 'commit_id ++ "\\n"', ok=False)
        now = run(["git", "rev-parse", "--verify", "-q", "HEAD"], repo, ok=False).stdout.strip() or EMPTY
        works = "stale" if "stale" in look.stderr else "works" if not look.returncode and now in look.stdout.split() else "other parent" if not look.returncode else "fails"
        marks = [f"{answer}{'' if answer == last else ' (wrong)'}" for answer in answers]
        print(f"   {label:56} {last:4} | {marks[0]:12} | {marks[1]:12} | {marks[2]:12} | {works}")

    def head(title):
        print(f"\n## {title}")
        print(f"   {'':56} {'last':4} | {'parent':12} | {'file times':12} | {'last line':12} | a look")

    print(jj(top, "--version").stdout.strip())
    seed = top / "seed"
    git(top, "init", "-q", "-b", "main", str(seed))
    write(seed, "a.txt", "a\n")
    git(seed, "add", ".")
    git(seed, "commit", "-q", "-m", "base")

    def upstream(name):
        write(seed, name, name)
        git(seed, "add", ".")
        git(seed, "commit", "-q", "-m", name)

    def pause():
        time.sleep(1.1)

    head("Someone tried jj once, left .jj there, and uses only git")
    old = top / "old"
    git(top, "clone", "-q", str(seed), str(old))
    jj(old, "git", "init", "--colocate")
    state("jj was just added", old, "jj")
    pause()
    git(old, "switch", "-q", "-c", "feature")
    state("git switch -c feature", old, "git")
    write(old, "b.txt", "b\n")
    git(old, "add", "b.txt")
    state("a new file there, staged", old, "git")
    for copied, how in (("copied with cp -r", ["cp", "-r"]), ("copied with cp -a", ["cp", "-a"])):
        other = top / f"old{how[1]}"
        run([*how, str(old), str(other)], top)
        state(f"   the same, {copied}", other, "git")
    git(old, "commit", "-q", "-m", "feature work")
    state("git commit", old, "git")
    git(old, "switch", "-q", "main")
    state("git switch main", old, "git")
    write(old, "a.txt", "edited\n")
    git(old, "stash")
    state("an edit, then git stash", old, "git")
    git(old, "stash", "drop", "-q")
    git(old, "switch", "-q", "-c", "second-branch")
    state("git switch -c second-branch", old, "git")
    git(old, "gc", "-q")
    state("git gc", old, "git")
    git(old, "switch", "-q", "main")
    upstream("one")
    git(old, "pull", "-q", "--ff-only")
    state("git pull with one new commit", old, "git")
    write(old, "a.txt", "edited again\n")
    state("an edit", old, "git")
    git(old, "commit", "-q", "-a", "--amend", "--no-edit")
    state("git commit --amend", old, "git")

    head("Someone uses jj, and types a git command now and then")
    user = top / "user"
    jj(top, "git", "clone", "--colocate", str(seed), str(user))
    write(user, "w.txt", "1\n")
    for label, words in (("jj status after an edit", ("status",)), ("jj describe", ("describe", "-m", "mine")), ("jj new", ("new",)),
                         ("jj bookmark create", ("bookmark", "create", "topic", "-r", "@-")), ("jj edit @-", ("edit", "@-")),
                         ("jj new -A @", ("new", "-A", "@")), ("jj undo", ("undo",)), ("jj git fetch", ("git", "fetch"))):
        jj(user, *words)
        state(label, user, "jj")
    write(user, "w.txt", "2\n")
    jj(user, "commit", "-m", "two")
    state("jj commit after an edit", user, "jj")
    pause()
    git(user, "status")
    git(user, "fetch", "-q")
    git(user, "gc", "-q")
    state("git status, git fetch and git gc", user, "jj")
    for copied, how in (("copied with cp -r", ["cp", "-r"]), ("copied with cp -a", ["cp", "-a"])):
        other = top / f"user{how[1]}"
        run([*how, str(user), str(other)], top)
        state(f"   the same, {copied}", other, "jj")
    git(user, "switch", "-q", "main")
    state("git switch main", user, "git")
    jj(user, "status")
    state("then jj status", user, "jj")
    pause()
    git(user, "gc", "-q")
    state("then git gc", user, "jj")
    write(user, "a.txt", "an edit jj has not recorded\n")
    git(user, "commit", "-q", "-a", "-m", "typed in git")
    state("git commit with an edit jj has not recorded", user, "git")
    jj(user, "status")
    state("then jj status", user, "jj")
    git(user, "commit", "-q", "--allow-empty", "-m", "empty")
    state("git commit without a change", user, "git")
    jj(user, "new", "topic", "main", "-m", "a merge")
    state("jj new with two parents", user, "jj")
    jj(user, "new", "root()")
    state("jj new root()", user, "jj")
    fresh = top / "fresh"
    jj(top, "git", "init", "--colocate", str(fresh))
    state("a new repository, before its first commit", fresh, "jj")
    write(fresh, "a.txt", "a\n")
    git(fresh, "add", "a.txt")
    git(fresh, "commit", "-q", "-m", "first")
    state("then the first commit, made with git", fresh, "git")

    head("A second workspace of the same repository")
    second = top / "second"
    jj(user, "new", "main")
    jj(user, "workspace", "add", "--name", "second", "-r", "main", str(second))
    state("jj workspace add", second, "jj")
    write(second, "s.txt", "1\n")
    jj(second, "commit", "-m", "in the second")
    state("jj commit there", second, "jj")
    jj(second, "describe", "-r", "@-", "-m", "reworded")
    jj(user, "describe", "-r", 'description("reworded\\n")', "-m", "reworded from the first")
    state("its parent is reworded from the first workspace", second, "jj")
    jj(second, "status", ok=False)
    pause()
    write(second, "s.txt", "2\n")
    git(second, "commit", "-q", "-a", "-m", "typed in git")
    state("git commit there", second, "git")

    print(f"\n## Right, of {total} states")
    for rule, name in zip(rules, ("parent", "file times", "last line")):
        print(f"   {name:10} {right[rule]}")
    print(f"\n## The third rule answered from files alone, without starting jj, in {without_jj} of {total}")


with tempfile.TemporaryDirectory(prefix="jj-last-") as folder:
    main(Path(folder).resolve())
