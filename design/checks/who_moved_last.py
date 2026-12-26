"""In a folder with both .jj and .git: which tool moved last? The design's rule, and the older one, in 178 states. Throwaway repositories only.

    python3 who_moved_last.py <jj program> <new empty folder>

Columns: who works there now, the rule of version 2.2, the rule of version 3, which of its seven questions answered, and what a look says.
"""

import os
import shutil
import sys
import time

from base import Lab, first_line

lab = Lab(sys.argv[1], sys.argv[2])
top, jj, git, read = lab.top, lab.jj, lab.git, lab.read
LOOK = "--no-integrate-operation"
EMPTY = "0" * 40
DAY = 86400
print(lab.version())


def follow(path):
    """In a linked git worktree and in a submodule, .git is a file with the path of the real folder. The path can be relative."""
    return (path.parent / path.read_text().split("gitdir: ")[1].strip()).resolve() if path.is_file() else path.resolve()


def shared(folder):
    """A linked worktree has a small folder of its own. Its file commondir names the one with the branches."""
    common = folder / "commondir"
    return (folder / common.read_text().strip()).resolve() if common.exists() else folder


def git_folder(repo):
    return follow(repo / ".git")


def shared_git_folder(repo):
    return shared(git_folder(repo))


def jj_folder(repo):
    folder = repo / ".jj" / "repo"
    return (repo / ".jj" / folder.read_text().strip()).resolve() if folder.is_file() else folder


def git_target(repo):
    return jj_folder(repo) / "store" / "git_target"


def jj_uses_it(repo):
    """git_target can name the file .git in this same folder, so both sides are followed before they're compared."""
    return shared_git_folder(repo) == shared(follow(git_target(repo).parent / git_target(repo).read_text().strip()))


def newest_operation(repo):
    return max(p.stat().st_mtime for p in (jj_folder(repo) / "op_heads" / "heads").iterdir())


def log_of_head(repo):
    log = git_folder(repo) / "logs" / "HEAD"
    return log.read_text().splitlines() if log.exists() else []


def message(line):
    return line.partition("\t")[2]


def at(line):
    return int(line.partition("\t")[0].split()[-2])


def names(line):
    return line.split()[1]


def head(repo):
    return (git_folder(repo) / "HEAD").read_text().strip()


def file_of_the_branch(repo):
    """Where git keeps the commit of HEAD's branch: a file of its own, packed-refs after git gc, or a table in the reftable format.
    None if HEAD is on no branch, or the branch has no commit yet."""
    if not head(repo).startswith("ref: "):
        return None
    name, folder = head(repo)[5:], shared_git_folder(repo)
    packed = folder / "packed-refs"
    if (folder / "reftable").exists():
        return folder / "reftable" / "tables.list"
    if (folder / name).exists():
        return folder / name
    return packed if packed.exists() and any(line.endswith(" " + name) for line in packed.read_text().splitlines()) else None


def jj_says(repo):
    """Is HEAD a parent of @, or a commit that jj replaced itself?"""
    now = git(repo, "rev-parse", "--verify", "-q", "HEAD", ok=False).stdout.strip() or EMPTY
    seen = read(repo, "log", "--no-graph", "-r", f"@- | present({now})", "-T",
                'commit_id ++ if(self.contained_in("@-"), " parent") ++ if(self.hidden(), " replaced") ++ "\\n"')
    return any(now in line and " " in line for line in seen.splitlines())


def version_2(repo):
    if not jj_uses_it(repo):
        return "jj"
    lines = log_of_head(repo)
    if lines:
        if message(lines[-1]) == "export from jj" and names(lines[-1]) == head(repo):
            return "jj"
        if at(lines[-1]) > int(newest_operation(repo)):
            return "git"
    return "jj" if jj_says(repo) else "git"


IN_A_TURN = {}


def made(repo):
    """When was the folder made, or copied with cp -r? jj writes op_heads/type once, and a copy writes it beside the newest operation."""
    return (jj_folder(repo) / "op_heads" / "type").stat().st_mtime


def nothing_recorded_since(repo):
    return newest_operation(repo) <= made(repo) + 1


def question_1(repo):
    """The answer for a .git that jj doesn't use. git's last move is the newest of three times: the last line of the log, the file HEAD and
    the file of its branch. packed-refs counts only without a log, because git gc writes it too."""
    lines, branch = log_of_head(repo), file_of_the_branch(repo)
    if not lines and not branch:
        return "jj"
    files = [git_folder(repo) / "HEAD"] + ([branch] if branch and (not lines or branch.parent != shared_git_folder(repo)) else [])
    moved = max([at(line) for line in lines[-1:]] + [p.stat().st_mtime for p in files])
    return "git" if moved > newest_operation(repo) or nothing_recorded_since(repo) else "jj"


def version_3(repo):
    """Returns the answer, and the number of the question that gave it. A file that can't be read means git."""
    try:
        return seven_questions(repo, nothing_recorded_since(repo))
    except (OSError, ValueError, IndexError):
        return "git", "-"


def seven_questions(repo, nothing_recorded):
    """Only the last one starts jj."""
    if not jj_uses_it(repo):
        return question_1(repo), "1"
    lines = log_of_head(repo)
    if lines and message(lines[-1]) == "export from jj" and names(lines[-1]) == head(repo):
        return "jj", "2"
    ours = [n for n, line in enumerate(lines) if message(line) == "export from jj"]
    if not ours and (file_of_the_branch(repo) or lines and made(repo) > at(lines[-1]) + 1):
        return "git", "3"
    if ours and not head(repo).startswith("ref: ") and not any(message(line).startswith("checkout:") for line in lines[ours[-1]:]):
        return "jj", "4"
    if lines and (at(lines[-1]) > newest_operation(repo) or nothing_recorded and made(repo) > at(lines[-1]) + 1):
        return "git", "5"
    if (git_folder(repo) / "HEAD").stat().st_mtime > newest_operation(repo):
        return "git", "6"
    return ("jj" if jj_says(repo) else "git"), "7"


def an_agents_turn(repo, work):
    """Kiro Crew asks before the turn and after it. If the answer was jj before and is git after, the agent did it. Kiro Crew keeps the line
    of the log that the turn ended with. That changes only words: the prompt goes on naming jj, and the page says what happened.
    What Kiro Crew shows and writes follows the folder alone. "Before" is asked without what was kept, so one turn never leads to the next."""
    IN_A_TURN.pop(repo, None)
    before = version_3(repo)[0]
    work()
    if before == "jj" and version_3(repo)[0] == "git":
        IN_A_TURN[repo] = log_of_head(repo)[-1]


def prompt_names(repo, answer):
    lines = log_of_head(repo)
    return "jj" if lines and IN_A_TURN.get(repo) == lines[-1] else answer


score, wrong = {"version 2.2": 0, "new": 0}, []
total = started = from_files = 0
all_sums, says_git = [], []


def state(label, repo, who, note=""):
    global total, started, from_files
    old, (new, question) = version_2(repo), version_3(repo)
    look = jj(repo, LOOK, "log", "--no-graph", "-r", "@-", "-T", 'commit_id ++ "\\n"', ok=False)
    now = git(repo, "rev-parse", "--verify", "-q", "HEAD", ok=False).stdout.strip() or EMPTY
    says = "stale" if "stale" in look.stderr else "right" if not look.returncode and now in look.stdout.split() else "other parent" if not look.returncode else "fails"
    total += 1
    started += question == "7"
    from_files += new == who and question != "7"
    score["version 2.2"] += old == who
    score["new"] += new == who
    if new != who:
        wrong.append(f"{label}: {who} works there, the rule says {new}")
    mark = lambda answer: answer + ("" if answer == who else " (wrong)")
    said = f"; the prompt still names {prompt_names(repo, new)}" if prompt_names(repo, new) != new else ""
    print(f"   {label:66} {who:4} | {mark(old):12} | {mark(new):12} by {question:4} | {says}{said}{note and '; ' + note + mark(question_1(repo))}")
    if new == "git" and (repo / ".git").is_dir():
        says_git.append(label.strip())
        lab.run(top, "cp", "-a", str(repo), str(top / f"says-git-{len(says_git)}"))


def group(title):
    print(f"\n## {title}\n   {'':66} {'who':4} | {'version 2.2':12} | {'new':20} | a look")


def sums(title):
    global total, started
    print(f"\n=> {title}: {total} states. Right: version 2.2 {score['version 2.2']}, new {score['new']}. The new rule starts jj in {started}.")
    for line in wrong:
        print("   wrong:", line)
    all_sums.append((total, score["version 2.2"], score["new"], started))
    total = started = 0
    score.update({"version 2.2": 0, "new": 0})
    wrong.clear()


def write(repo, name, text):
    (repo / name).write_text(text)


def pause():
    time.sleep(1.1)


seed = top / "seed"
git(top, "init", "-q", str(seed))
write(seed, "a.txt", "a\n")
git(seed, "add", ".")
git(seed, "commit", "-q", "-m", "base")


def upstream(name):
    write(seed, name, name)
    git(seed, "add", ".")
    git(seed, "commit", "-q", "-m", name)


def copy_with(command, repo, name):
    other = top / name
    time.sleep(2.1)
    lab.run(top, *command, f"{repo}/" if command[0] == "rsync" else str(repo), str(other))
    return other


# ---------------------------------------------------------------- 39 ordinary states

group("Someone tried jj once, left .jj there, and uses only git")
old = top / "old"
git(top, "clone", "-q", str(seed), str(old))
jj(old, "git", "init", "--colocate")
state("jj was just added", old, "git")
pause()
git(old, "switch", "-q", "-c", "feature")
state("git switch -c feature", old, "git")
write(old, "b.txt", "b\n")
git(old, "add", "b.txt")
state("a new file there, staged", old, "git")
state("   the same, copied with cp -r", copy_with(["cp", "-r"], old, "old-r"), "git")
state("   the same, copied with cp -a", copy_with(["cp", "-a"], old, "old-a"), "git")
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

group("Someone uses jj, and types a git command now and then")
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
state("   the same, copied with cp -r", copy_with(["cp", "-r"], user, "user-r"), "jj")
state("   the same, copied with cp -a", copy_with(["cp", "-a"], user, "user-a"), "jj")
git(user, "switch", "-q", "main")
state("git switch main", user, "git")
jj(user, "status")
state("then jj status", user, "jj")
print("      HEAD after that:", head(user))
pause()
git(user, "gc", "-q")
state("then git gc", user, "jj")
write(user, "a.txt", "an edit jj has not recorded\n")
git(user, "commit", "-q", "-a", "-m", "typed in git")
state("git commit with an edit jj has not recorded, on that branch", user, "git")
jj(user, "status")
state("then jj status", user, "jj")
git(user, "commit", "-q", "--allow-empty", "-m", "empty")
state("git commit without a change, on that branch", user, "git")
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

group("A second workspace of the same repository")
second = top / "second"
jj(user, "new", "main")
jj(user, "workspace", "add", "--colocate", "--name", "second", "-r", "main", str(second))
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
state("git commit there, on no branch", second, "jj")
sums("Ordinary states")


# ---------------------------------------------------------------- 14 states picked to fool a rule

def repository(name, kind="--colocate"):
    repo = top / name
    jj(top, "git", "init", kind, str(repo))
    write(repo, "a.txt", "a\n")
    jj(repo, "commit", "-m", "base")
    jj(repo, "bookmark", "create", "main", "-r", "@-")
    return repo


group("Someone typed git init where jj doesn't use a .git")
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

group("jj commands that find nothing to record")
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

group("A log that says something else")
words = repository("words")
write(words, "a.txt", "edited\n")
git(words, "commit", "-q", "-a", "-m", "Hide the export from jj")
state("a git commit with jj's words in its message, on no branch", words, "jj")
days = repository("days")
write(days, "a.txt", "edited\n")
git(days, "commit", "-q", "-a", "-m", "typed in git", GIT_COMMITTER_DATE=f"{int(time.time()) - 40 * DAY} +0000")
git(days, "gc", "-q")
state("git commit 40 days ago, git gc dropped its line, on no branch", days, "jj")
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
quick = repository("quick")
while time.time() % 1 > 0.3:
    time.sleep(0.05)
jj(quick, "describe", "-m", "quick")
git(quick, "switch", "-q", "-c", "new-branch")
state("jj describe and git switch -c in the same second", quick, "git")
sums("States picked to fool a rule")


# ---------------------------------------------------------------- someone who uses only git

def quiet(name, ago):
    """Someone tried jj once, then typed git switch -c. All of it happened some days ago."""
    then = int(time.time()) - ago * DAY
    repo = top / name
    git(top, "clone", "-q", str(seed), str(repo), GIT_COMMITTER_DATE=f"{then} +0000")
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(then + 60))
    jj(repo, f"--config=debug.operation-timestamp={stamp}", f"--config=debug.commit-timestamp={stamp}", "git", "init", "--colocate")
    for path in [repo / ".jj", *(repo / ".jj").rglob("*")]:
        os.utime(path, (then + 60, then + 60))
    git(repo, "switch", "-q", "-c", "feature", GIT_COMMITTER_DATE=f"{then + 120} +0000")
    os.utime(repo / ".git" / "HEAD", (then + 120, then + 120))
    return repo


group("jj only at first, then git init and back to git")
back = repository("back", "--no-colocate")
pause()
git(back, "init", "-q")
state("git init", back, "jj")
write(back, "a.txt", "today\n")
write(back, "b.txt", "b\n")
git(back, "add", "a.txt", "b.txt")
git(back, "commit", "-q", "-m", "in git")
state("git add a.txt b.txt, git commit", back, "git")
state("   the same, copied with cp -r", copy_with(["cp", "-r"], back, "back-r"), "git")
git(back, "switch", "-q", "-c", "feature")
write(back, "a.txt", "today again\n")
git(back, "commit", "-q", "-a", "-m", "more in git")
state("git switch -c feature, another commit", back, "git")
pause()
jj(back, "commit", "-m", "in jj again")
state("jj commit", back, "jj")

group("Tried jj once, then only git, and time goes by")
for ago in (60, 100):
    repo = quiet(f"quiet{ago}", ago)
    state(f"git switch -c {ago} days ago", repo, "git")
    git(repo, "gc", "-q")
    state(f"   then git gc, which leaves {len(log_of_head(repo))} lines in the log", repo, "git")
rs = quiet("rs", 3)
if shutil.which("rsync"):
    state("git switch -c 3 days ago, copied with rsync -r", copy_with(["rsync", "-r"], rs, "rs-r"), "git")
    state("git switch -c 3 days ago, copied with rsync -a", copy_with(["rsync", "-a"], rs, "rs-a"), "git")
state("git switch -c 3 days ago, copied with cp -r", copy_with(["cp", "-r"], rs, "rs-c"), "git")
sums("Someone who uses only git, and time goes by")

# ---------------------------------------------------------------- someone who uses jj, with an agent

group("A jj user, and an agent types git there")


def mine(name):
    repo = repository(name)
    write(repo, "b.txt", "one\n")
    jj(repo, "commit", "-m", "one")
    write(repo, "a.txt", "two\n")
    pause()
    return repo


for number, (label, commands) in enumerate({
    "git commit -a": [("commit", "-q", "-a", "-m", "typed")],
    "git commit -a --amend": [("commit", "-q", "-a", "--amend", "--no-edit")],
    "git commit -a, twice in a row": [("commit", "-q", "-a", "-m", "typed"), ("commit", "-q", "--allow-empty", "-m", "again")],
    "git reset --soft HEAD~1, git commit": [("reset", "-q", "--soft", "HEAD~1"), ("commit", "-q", "-a", "-m", "typed")],
    "git stash": [("stash", "-q")],
    "git rebase onto main's first commit": [("commit", "-q", "-a", "-m", "typed"), ("rebase", "-q", "--onto", "HEAD~2", "HEAD~1")],
}.items()):
    repo = mine(f"agent{number}")
    for words_ in commands:
        git(repo, *words_)
    state(label, repo, "jj")
    jj(repo, "status")
    state("   then jj status", repo, "jj")

group("The same, with commands that leave jj's place. Kiro Crew asks before and after the turn")
for number, (label, commands) in enumerate({
    "git checkout -b x, git commit -a": [("checkout", "-q", "-b", "x"), ("commit", "-q", "-a", "-m", "typed")],
    "git switch main, at the same commit": [("stash", "-q"), ("branch", "-f", "main", "HEAD"), ("switch", "-q", "main")],
    "git switch main, git merge": [("commit", "-q", "-a", "-m", "typed"), ("branch", "side"), ("switch", "-q", "main"), ("merge", "-q", "side")],
}.items()):
    repo = mine(f"turn{number}")
    an_agents_turn(repo, lambda: [git(repo, *words_) for words_ in commands])
    state(label, repo, "jj")
    jj(repo, "status")
    state("   then jj status", repo, "jj")
    pause()
    git(repo, "switch", "-q", "-c", "by-hand")
    state("   then the person types git switch -c", repo, "git")
repo = mine("asked")
jj(repo, "bookmark", "set", "main", "-r", "@-")
an_agents_turn(repo, lambda: [git(repo, "stash", "-q"), git(repo, "switch", "-q", "main")])
state("the person asked the agent to go back to git: git switch main", repo, "git")
write(repo, "a.txt", "three\n")
an_agents_turn(repo, lambda: git(repo, "commit", "-q", "-a", "-m", "in git"))
state("   and the agent's next turn commits with git", repo, "git")
repo = quiet("tried", 3)
an_agents_turn(repo, lambda: [write(repo, "a.txt", "x\n"), git(repo, "commit", "-q", "-a", "-m", "in git")])
state("someone who tried jj once: an agent's turn with git commit", repo, "git")

group("Someone who used jj, went back to git, and has a HEAD on no branch")
left = mine("left")
git(left, "commit", "-q", "-a", "-m", "mine")
git(left, "switch", "-q", "main")
state("git switch main", left, "git")
state("   the same, copied with cp -r", copy_with(["cp", "-r"], left, "left-r"), "git")
write(left, "a.txt", "more\n")
git(left, "commit", "-q", "-a", "-m", "more")
git(left, "tag", "v1")
pause()
git(left, "checkout", "-q", "v1~1")
state("git checkout v1~1", left, "git")
write(left, "a.txt", "hotfix\n")
git(left, "commit", "-q", "-a", "-m", "hotfix")
state("and a commit there", left, "git")
sums("Someone who uses jj, with an agent")

# ---------------------------------------------------------------- more

group("New to jj, in a repository that was git's")
new = top / "new"
git(top, "clone", "-q", str(seed), str(new))
pause()
jj(new, "git", "init", "--colocate")
write(new, "n.txt", "n\n")
jj(new, "status")
state("jj git init and jj status", new, "jj")
jj(new, "describe", "-m", "first try")
state("jj describe", new, "jj")
jj(new, "new")
state("jj new", new, "jj")
state("   the same, copied with cp -r", copy_with(["cp", "-r"], new, "new-r"), "jj")
other = top / "other"
git(top, "clone", "-q", str(seed), str(other))
jj(other, "git", "init", "--colocate")
write(other, "n.txt", "n\n")
jj(other, "commit", "-m", "first try")
state("jj git init, then jj commit at once", other, "jj")

group("Someone who used jj and went back at the same commit")
gone = repository("gone")
pause()
git(gone, "switch", "-q", "main")
state("git switch main", gone, "git")
state("   the same, copied with cp -r", copy_with(["cp", "-r"], gone, "gone-r"), "git")
git(gone, "gc", "-q")
state("   git gc", gone, "git")

group("A jj user on a branch")
pair = repository("pair")
pause()
git(pair, "switch", "-q", "main")
write(pair, "a.txt", "pair\n")
pause()
jj(pair, "status")
state("git switch main, an edit, jj status", pair, "jj")
state("   the same, copied with cp -r", copy_with(["cp", "-r"], pair, "pair-r"), "jj")
jj(pair, "commit", "-m", "pair")
state("then jj commit", pair, "jj")
for n in range(4):
    write(pair, "a.txt", f"{n}\n")
    jj(pair, "commit", "-m", f"pair {n}")
git(pair, "bisect", "start")
git(pair, "bisect", "bad", "HEAD")
git(pair, "bisect", "good", "HEAD~4")
state("git bisect", pair, "git")
git(pair, "bisect", "reset", "-q", ok=False)
jj(pair, "status")
state("git bisect reset, then jj status", pair, "jj")
sums("New to jj, back to git, and on a branch")

# ---------------------------------------------------------------- a .git that is a file

clone, home, linked, above = (top / name for name in ("clone", "home", "linked", "above"))
git(top, "clone", "-q", str(seed), str(clone))
git(top, "clone", "-q", str(seed), str(home))
git(home, "worktree", "add", "-q", "-b", "linked", str(linked))
git(top, "init", "-q", str(above))
git(above, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(seed), "sub")
for title, repo, note in (("A plain clone, to compare", clone, ""), ("A linked git worktree. Its .git is a file", linked, "if that file isn't followed: "),
                          ("A git submodule. Its .git is a file with a relative path", above / "sub", "if that file isn't followed: ")):
    group(title)
    while time.time() % 1 > 0.3:
        time.sleep(0.05)
    git(repo, "switch", "-q", "-c", "mine")
    jj(repo, "git", "init", "--colocate")
    state("git switch -c mine, and jj git init in the same second", repo, "git", note)
    jj(repo, "status")
    state("jj status, which finds nothing to record", repo, "git", note)
    write(repo, "a.txt", "in git\n")
    pause()
    git(repo, "commit", "-q", "-a", "-m", "in git")
    state("git commit", repo, "git", note)
    jj(repo, "log")
    state("jj log, which takes that commit in", repo, "jj", note)
    pause()
    git(repo, "switch", "-q", "-c", "feature")
    state("git switch -c feature", repo, "git", note)
    git(repo, "reflog", "expire", "--expire=now", "--all")
    state(f"   the log has run out: {len(log_of_head(repo))} lines are left", repo, "git", note)
    write(repo, "a.txt", "in jj\n")
    jj(repo, "commit", "-m", "in jj")
    state("jj commit", repo, "jj", note)
    write(repo, "a.txt", "typed\n")
    pause()
    git(repo, "commit", "-q", "-a", "-m", "typed")
    state("git commit where jj left off, on no branch", repo, "jj", note)
    jj(repo, "status")
    state("   then jj status", repo, "jj", note)
    pause()
    git(repo, "switch", "-q", "feature")
    state("git switch feature", repo, "git", note)
    jj(repo, "new")
    state("jj new", repo, "jj", note)
    second = top / f"second-{repo.name}"
    jj(repo, "workspace", "add", "--colocate", "--name", "second", "-r", "@-", str(second))
    state("jj workspace add, in the new workspace", second, "jj", note)
sums("A .git that is a file, and a plain clone")

# ---------------------------------------------------------------- what ends git's view

group("A jj user types git switch main, and main is exactly at the change below")
for ending in ("an edit", "jj new"):
    repo = repository("ends-" + ending.split()[1])
    pause()
    git(repo, "switch", "-q", "main")
    state("git switch main", repo, "git")
    jj(repo, "status")
    state("   jj status, which finds nothing to record", repo, "git")
    if ending == "an edit":
        write(repo, "a.txt", "edited\n")
        state("   an edit", repo, "git")
        jj(repo, "status")
        state("   jj status, which records it", repo, "jj")
    else:
        jj(repo, "new")
        state("   jj new", repo, "jj")

group("jj only at first, then git init and a commit, and someone who goes on with jj")
unused = repository("unused", "--no-colocate")
pause()
git(unused, "init", "-q")
git(unused, "add", "a.txt")
git(unused, "commit", "-q", "-m", "in git")
state("git init, git add a.txt, git commit", unused, "git")
pause()
jj(unused, "commit", "-m", "in jj again")
state("jj commit", unused, "jj")
other = copy_with(["cp", "-r"], unused, "unused-r")
state("   the same, copied with cp -r", other, "jj")
pause()
jj(other, "new")
state("      then jj new in the copy", other, "jj")
git(unused, "gc", "-q")
state("git gc", unused, "jj")
git(unused, "reflog", "expire", "--expire=now", "--all")
git(unused, "gc", "-q")
state("the log has run out, git gc", unused, "jj")
pause()
jj(unused, "describe", "-m", "goes on")
state("   then jj describe", unused, "jj")

group("jj only at first, then git init, git add ., and only git after that")
only = repository("only-git", "--no-colocate")
pause()
git(only, "init", "-q")
git(only, "add", ".")
git(only, "commit", "-q", "-m", "in git")
state("git init, git add ., git commit", only, "git")
state("   the same, copied with cp -r", copy_with(["cp", "-r"], only, "only-git-r"), "git")
git(top, "clone", "-q", str(only), str(top / "only-git-clone"))
state("   someone else's git clone of it", top / "only-git-clone", "git")
git(only, "switch", "-q", "-c", "feature")
write(only, "a.txt", "today\n")
git(only, "commit", "-q", "-a", "-m", "more in git")
state("git switch -c feature, git commit", only, "git")
git(only, "commit", "-q", "--allow-empty", "-m", "dated", GIT_COMMITTER_DATE="2020-01-01T00:00:00Z")
state("git commit with a made-up date", only, "git")
git(only, "reflog", "expire", "--expire=now", "--all")
state("the log has run out", only, "git")
state("   the same, copied with cp -r", copy_with(["cp", "-r"], only, "only-git-no-log-r"), "git")
state("   the same, copied with cp -a", copy_with(["cp", "-a"], only, "only-git-no-log-a"), "git")
git(only, "switch", "-q", "main")
git(only, "gc", "-q")
state("git switch main, git gc: the branch is in packed-refs now", only, "git")
state("   the same, copied with cp -r", copy_with(["cp", "-r"], only, "only-git-packed-r"), "git")
shutil.rmtree(only / ".git" / "logs")
git(only, "refs", "migrate", "--ref-format=reftable")
state("git refs migrate: the branches are in the reftable format", only, "git")
state("   the same, copied with cp -r", copy_with(["cp", "-r"], only, "only-git-reftable-r"), "git")

group("Someone on no branch tries jj once, and stays with git")
free = top / "free"
git(top, "clone", "-q", str(seed), str(free))
git(free, "checkout", "-q", "--detach")
time.sleep(2.1)
jj(free, "git", "init", "--colocate")
state("git checkout --detach, jj git init", free, "git")
write(free, "a.txt", "an edit\n")
pause()
jj(free, "status")
git(free, "add", "a.txt")
state("an edit, jj status, git add", free, "git")
state("   the same, copied with cp -r", copy_with(["cp", "-r"], free, "free-r"), "git")
git(free, "commit", "-q", "-m", "in git")
state("git commit", free, "git")

group("jj git colocation enable. It tells git to keep no log")
enabled = repository("enabled", "--no-colocate")
jj(enabled, "git", "colocation", "enable")
state("jj git colocation enable", enabled, "jj")
write(enabled, "a.txt", "typed\n")
pause()
git(enabled, "commit", "-q", "-a", "-m", "typed")
state("git commit, on no branch", enabled, "jj")
jj(enabled, "status")
state("   then jj status", enabled, "jj")
pause()
git(enabled, "switch", "-q", "main")
state("git switch main", enabled, "git")
jj(enabled, "status")
state("   then jj status, which records that", enabled, "jj")
jj(enabled, "new")
state("   then jj new", enabled, "jj")
sums("What ends git's view, a .git that jj doesn't use, and no log")

states, old, new, by_jj = map(sum, zip(*all_sums))
print(f"\n=> All together: {states} states. Right: version 2.2 {old}, new {new}, {from_files} of them from files alone. The new rule starts jj in {by_jj}.")

print(f"\n## What ends git's view? One jj command, in a copy of each of the {len(says_git)} states above where the rule says git and .git is a folder")
for name, words_ in {"jj status": ("status",), "jj describe": ("describe", "-m", "x"), "jj new": ("new",), "jj commit": ("commit", "-m", "x")}.items():
    ended = 0
    for n, label in enumerate(says_git, 1):
        lab.run(top, "cp", "-a", str(top / f"says-git-{n}"), str(top / "one"))
        done, answer = jj(top / "one", *words_, ok=False), version_3(top / "one")[0]
        ended += answer == "jj"
        if done.returncode or name == "jj new" and answer == "git":
            print(f"      {label}: exit {done.returncode} {first_line(done)}")
        shutil.rmtree(top / "one")
    print(f"   {name:12} ends it in {ended}")

print("\n## A file that can't be read, in a jj user's repository. The answer before and after")
for n, (title, path, text) in enumerate((("no op_heads/type", ".jj/repo/op_heads/type", None), ("no git_target", ".jj/repo/store/git_target", None), ("no newest operation", ".jj/repo/op_heads/heads", None),
                                         ("no HEAD", ".git/HEAD", None), ("a .git file without a path", ".git", "nothing\n"), ("a log that isn't text", ".git/logs/HEAD", b"\xff\xfe"))):
    repo = repository(f"broken-{n}")
    before = version_3(repo)
    (shutil.rmtree if (repo / path).is_dir() else os.remove)(repo / path)
    if text:
        (repo / path).write_bytes(text if isinstance(text, bytes) else text.encode())
    print(f"   {title:28} {before[0]} by {before[1]} -> {version_3(repo)[0]}")

print("\n## Without a log, from what time could \"git moved last\" be counted? How old is the file of jj's newest operation?")
counted = quiet("counted", 20)


def days(repo):
    return f"{(time.time() - newest_operation(repo)) / DAY:.1f} days"


def days_in_jj(repo):
    return f"{(time.time() - int(read(repo, 'op', 'log', '-n1', '--no-graph', '-T', 'self.time().end().utc().format(' + chr(34) + '%s' + chr(34) + ')'))) / DAY:.1f} days"


print(f"   jj git init 20 days ago, and only git since then: {days(counted)}")
upstream("two")
write(counted, "a.txt", "today\n")
typed = (("status",), ("stash",), ("stash", "pop", "-q"), ("commit", "-q", "-a", "-m", "today"), ("commit", "-q", "--amend", "-m", "again"), ("tag", "today"), ("switch", "-q", "main"),
         ("pull", "-q", "--ff-only"), ("merge", "-q", "feature", "-m", "merged"), ("switch", "-q", "feature"), ("rebase", "-q", "main"), ("reset", "-q", "--hard", "HEAD~1"),
         ("clean", "-q", "-f", "-d"), ("fetch", "-q"), ("gc", "-q"), ("reflog", "expire", "--expire=now", "--all"))
for words_ in typed:
    git(counted, *words_)
print(f"   after {len(typed)} git commands ({', '.join(dict.fromkeys(words_[0] for words_ in typed))}): {days(counted)}")
a, r = copy_with(["cp", "-a"], counted, "counted-a"), copy_with(["cp", "-r"], counted, "counted-r")
print(f"   copied with cp -a: {days(a)}. Copied with cp -r: {days(r)}")
print(f"   jj's own list has that time too, but it needs a start of jj: {days_in_jj(counted)}, with cp -a {days_in_jj(a)}, with cp -r {days_in_jj(r)}")
jj(counted, "describe", "-m", "today")
print(f"   after jj describe: {days(counted)}")

print("\n## git add . in a jj repository. How many files of .jj does git take?")
for title, kind, more in (("jj git init --no-colocate, later git init", "--no-colocate", (git, "init", "-q")), ("the same, with jj git colocation enable", "--no-colocate", (jj, "git", "colocation", "enable")),
                          ("jj git init --colocate", "--colocate", ())):
    repo = top / f"add-{len(title)}"
    jj(top, "git", "init", kind, str(repo))
    write(repo, "a.txt", "a\n")
    jj(repo, "commit", "-m", "base")
    if more:
        more[0](repo, *more[1:])
    git(repo, "add", ".")
    there = sum(p.is_file() for p in (repo / ".jj").rglob("*"))
    print(f"   {title:42} {len(git(repo, 'ls-files', '.jj').stdout.splitlines()):3} of {there}. A .gitignore in .jj: {(repo / '.jj' / '.gitignore').exists()}")

# ---------------------------------------------------------------- what follows for a jj user

TWO = 'commit_id.short() ++ " "'
print("\n## An agent typed git commit -a in a jj user's repository, on no branch. What jj does next")
for label, commands in (("git commit -a", [("commit", "-q", "-a", "-m", "typed")]), ("git checkout -b x, git commit -a", [("checkout", "-q", "-b", "x"), ("commit", "-q", "-a", "-m", "typed")])):
    repo = mine("next-" + label.split()[1])
    for words_ in commands:
        git(repo, *words_)
    write(repo, "late.txt", "an edit after it\n")
    folder = top / f"{repo.name}-copy"
    added = jj(repo, "workspace", "add", "--name", "copy", "-r", "@-", str(folder), ok=False)
    print(f"   {label}: jj workspace add -r @- in the person's folder: exit {added.returncode}, a.txt in the copy: "
          f"{(folder / 'a.txt').read_text().strip() if folder.exists() else 'no copy'}, HEAD on a branch: {head(repo).startswith('ref')}, late.txt still on disk: {(repo / 'late.txt').exists()}, versions of a change: "
          f"{len(read(repo, 'log', '--no-graph', '-r', 'divergent()', '-T', TWO).split())}")
