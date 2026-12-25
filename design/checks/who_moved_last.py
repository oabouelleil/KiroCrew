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

    def run(argv, cwd, ok=True, **more):
        done = subprocess.run(argv, cwd=cwd, env={**env, **more}, capture_output=True, text=True, timeout=120)
        if ok and done.returncode:
            raise SystemExit(f"{argv} in {cwd} failed: {done.stderr}")
        return done

    def jj(cwd, *words, ok=True):
        return run([JJ, "--no-pager", "--color=never", *words], cwd, ok)

    def git(cwd, *words, **more):
        return run(["git", *words], cwd, **more)

    def write(repo, name, text):
        (repo / name).write_text(text)

    def git_folder(repo):
        dot = repo / ".git"
        return dot if dot.is_dir() else Path(dot.read_text().split("gitdir: ")[1].strip())

    def jj_folder(repo):
        """jj's folder for the whole repository. In a second workspace, .jj/repo is a file with its path."""
        folder = repo / ".jj" / "repo"
        return (repo / ".jj" / folder.read_text().strip()).resolve() if folder.is_file() else folder

    def is_the_one_jj_uses(repo):
        """Someone can type git init in a jj repository. jj knows nothing of that .git, so it doesn't count."""
        store = jj_folder(repo) / "store"
        folder = git_folder(repo)
        shared = folder / "commondir"
        return (folder / shared.read_text().strip() if shared.exists() else folder).resolve() == (store / (store / "git_target").read_text().strip()).resolve()

    def newest_operation(repo):
        return max(p.stat().st_mtime for p in (jj_folder(repo) / "op_heads" / "heads").iterdir())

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
        """The last line of git's log of HEAD: jj's, and about the commit HEAD is at? Or newer than jj's newest operation?
        Only if neither, by_parent, which starts jj."""
        nonlocal without_jj
        without_jj += 1
        if not is_the_one_jj_uses(repo):
            return "jj"
        log = git_folder(repo) / "logs" / "HEAD"
        lines = log.read_text().splitlines() if log.exists() else []
        if lines:
            facts, _, message = lines[-1].partition("\t")
            if message == "export from jj" and facts.split()[1] == (git_folder(repo) / "HEAD").read_text().strip():
                return "jj"
            if int(facts.split()[-2]) > int(newest_operation(repo)):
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

    def sums():
        nonlocal total, without_jj
        print(f"\n## Right, of {total} states")
        for rule, name in zip(rules, ("parent", "file times", "last line")):
            print(f"   {name:10} {right[rule]}")
            right[rule] = 0
        print(f"\n## The third rule answered from files alone, without starting jj, in {without_jj} of {total}")
        total = without_jj = 0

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
    sums()

    print("\n\nStates that nobody meets by chance often. They were looked for, because they could fool the third rule.")

    def repository(name, kind="--colocate"):
        repo = top / name
        jj(top, "git", "init", kind, str(repo))
        write(repo, "a.txt", "a\n")
        jj(repo, "commit", "-m", "base")
        jj(repo, "bookmark", "create", "main", "-r", "@-")
        return repo

    head("Someone typed git init where jj doesn't use a .git")
    only = repository("only", "--no-colocate")
    pause()
    git(only, "init", "-q")
    state("in a repository with only .jj", only, "jj")
    write(only, "b.txt", "b\n")
    jj(only, "commit", "-m", "more")
    state("then jj commit", only, "jj")
    bare = top / "bare"
    jj(user, "workspace", "add", "--no-colocate", "--name", "bare", "-r", "main", str(bare))
    pause()
    git(bare, "init", "-q")
    state("in a workspace without .git", bare, "jj")

    head("jj commands that find nothing to record")
    same = repository("same")
    pause()
    git(same, "switch", "-q", "main")
    state("git switch main, with main at the same commit", same, "git")
    for words in (("status",), ("log",), ("bookmark", "list")):
        jj(same, *words)
        state(f"then jj {' '.join(words)}, which changes nothing", same, "git")
    jj(same, "describe", "-m", "named")
    state("then jj describe", same, "jj")
    pause()
    write(same, "a.txt", "edited\n")
    jj(same, "status")
    pause()
    git(same, "stash")
    git(same, "stash", "pop", "-q")
    pause()
    jj(same, "status")
    state("git stash, git stash pop, then jj status", same, "git")

    head("A log that says something else")
    words = repository("words")
    write(words, "a.txt", "edited\n")
    git(words, "commit", "-q", "-a", "-m", "Hide the export from jj")
    state("a git commit with jj's words in its message", words, "git")
    days = repository("days")
    write(days, "a.txt", "edited\n")
    git(days, "commit", "-q", "-a", "-m", "typed in git", GIT_COMMITTER_DATE=f"{int(time.time()) - 40 * 86400} +0000")
    git(days, "gc", "-q")
    state("git commit 40 days ago, git gc dropped its line", days, "git")
    off = repository("off")
    git(off, "config", "core.logAllRefUpdates", "false")
    (off / ".git" / "logs" / "HEAD").unlink(missing_ok=True)
    pause()
    git(off, "switch", "-q", "-c", "new-branch")
    state("no log at all, then git switch -c", off, "git")
    dated = repository("dated")
    pause()
    git(dated, "switch", "-q", "-c", "new-branch", GIT_COMMITTER_DATE="2020-01-01T00:00:00Z")
    state("git switch -c with a made-up date", dated, "git")
    second_wrong = repository("quick")
    while time.time() % 1 > 0.3:
        time.sleep(0.05)
    jj(second_wrong, "describe", "-m", "quick")
    git(second_wrong, "switch", "-q", "-c", "new-branch")
    state("jj describe and git switch -c in the same second", second_wrong, "git")
    sums()


with tempfile.TemporaryDirectory(prefix="jj-last-") as folder:
    main(Path(folder).resolve())
