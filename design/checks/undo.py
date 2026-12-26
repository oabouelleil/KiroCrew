"""Undo: what the mark names, whether a trial can tell beforehand, taking back only the files of one turn, and the message of the undo button.

    python3 undo.py <jj program> <new empty folder>
"""

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor

from base import Lab, first_line

lab = Lab(sys.argv[1], sys.argv[2])
top, jj, git, read = lab.top, lab.jj, lab.git, lab.read
print(lab.version())
seed = top / "seed"
git(top, "init", "-q", str(seed))
(seed / "a.txt").write_text("a\n")
git(seed, "add", ".")
git(seed, "commit", "-q", "-m", "base")
short = lambda text: re.sub(r"[0-9a-f]{12,}", "<id>", text)


def clone(name, colocated=True, source=seed):
    repo = top / name
    jj(top, "git", "clone", "--colocate" if colocated else "--no-colocate", str(source), str(repo))
    return repo


def operations(repo, n=60):
    out = read(repo, "op", "log", "--no-graph", "-n", str(n), "-T",
               'id.short() ++ "|" ++ description.first_line() ++ "|" ++ if(attributes.contains("kirocrew.run"), "mark", "-") ++ "|" ++ if(snapshot, "snapshot", "-") ++ "\\n"')
    return [line.split("|") for line in out.splitlines()]


def disk(repo):
    return {str(p.relative_to(repo)): p.read_text() for p in sorted(repo.rglob("*.txt")) if ".jj" not in p.parts}


def ids(repo, revset, field="change_id"):
    return read(repo, "log", "--no-graph", "-r", revset, "-T", f'{field} ++ "\\n"').split()


def each(work, jobs):
    with ThreadPoolExecutor(16) as pool:
        return list(pool.map(lambda job: work(*job), jobs))


def both_kinds(work, jobs):
    """Each job with .git and without. When the results are the same, one line has both."""
    done = each(work, [(colocated, *job) for colocated in (True, False) for job in jobs])
    return [one if one == other else f"with .git: {one} | without .git: {other}" for one, other in zip(done, done[len(jobs):])]


def git_word(colocated):
    return "with .git" if colocated else "without .git"


print("\n## 1. Going back by the mark, when the person had an edit that jj hadn't recorded")


def by_the_mark(colocated, what, leave_out):
    repo = clone(f"mark-{colocated}-{what.split()[-1]}-{leave_out}", colocated)
    (repo / "mine.txt").write_text("recorded\n")
    jj(repo, "describe", "-m", "my change")
    (repo / "newest.txt").write_text("not recorded\n")
    count = len(operations(repo))
    if what == "an update":
        jj(repo, "new", "main@origin", "--config=kirocrew.run=9")
    else:
        jj(repo, "workspace", "add", "--name", "agent", "-r", "trunk()", str(top / f"{repo.name}-copy"), "--config=kirocrew.run=9")
    made = operations(repo, len(operations(repo)) - count)
    for op in made:
        if op[2] == "mark" and not (leave_out and op[3] == "snapshot"):
            jj(repo, "op", "revert", op[0], ok=False)
    head = "" if leave_out else f"   {git_word(colocated)}, {what}: {[(short(o[1]), o[2], o[3]) for o in made[::-1]]}\n"
    return (f"{head}      reverted every marked one{', but not snapshots' if leave_out else ''}: newest.txt on disk: {(repo / 'newest.txt').exists()}, on disk: {sorted(disk(repo))}, "
            f"workspaces: {[l.split(':')[0] for l in read(repo, 'workspace', 'list').splitlines()]}")


print("\n".join(each(by_the_mark, [(colocated, what, leave_out) for colocated in (True, False) for what in ("a separate copy", "an update") for leave_out in (False, True)])))

print("\n## 2. A trial before the undo. It says no for: two versions, a conflict, nothing to change, or an error")
COMMANDS = {"jj describe": ("describe", "-m", "a wrong text"), "jj commit": ("commit", "-m", "too early"), "jj new": ("new",), "jj squash": ("squash", "-u"), "jj abandon @-": ("abandon", "@-"),
            "jj bookmark create": ("bookmark", "create", "topic", "-r", "@-"), "jj git fetch": ("git", "fetch"), "jj workspace add": (), "the agent's edits (a snapshot)": ("status",)}
LATER = ("nothing", "not recorded", "edit", "same file", "squash")
# After jj abandon @- the change below is main, and jj doesn't squash into that.
SCENES = [(command, later) for command in COMMANDS for later in LATER if (command, later) != ("jj abandon @-", "squash")]


def scene(name, command, later, colocated=True):
    source = top / f"{name}-seed"
    git(top, "clone", "-q", str(seed), str(source))
    repo = clone(name, colocated, source)
    (repo / "a.txt").write_text("one\n")
    jj(repo, "commit", "-m", "first")
    (repo / "b.txt").write_text("two\n")
    jj(repo, "describe", "-m", "second")
    if command == "the agent's edits (a snapshot)":
        (repo / "b.txt").write_text("by the agent\n")
    if command == "jj git fetch":
        (source / "theirs.txt").write_text("theirs\n")
        git(source, "add", ".")
        git(source, "commit", "-q", "-m", "theirs")
    jj(repo, *(COMMANDS[command] or ("workspace", "add", "--name", "other", "-r", "trunk()", str(top / f"{name}-other"))))
    op = operations(repo, 1)[0][0]
    if later != "nothing":
        (repo / ("b.txt" if later == "same file" else "c.txt")).write_text("later work\n")
    if later in ("edit", "same file", "squash"):
        jj(repo, "status")
    if later == "squash":
        jj(repo, "squash", "-u")
    return repo, op


def kept(done):
    """The IDs of the operations that a command kept to itself."""
    return re.findall(r"no-integrate-operation was requested: ([0-9a-f]+)", done.stderr)


def trial(repo, op):
    done = jj(repo, "--no-integrate-operation", "op", "revert", op, ok=False)
    if done.returncode or not kept(done):
        return "no: " + (first_line(done) if done.returncode else "nothing would change")
    shown = jj(repo, "--ignore-working-copy", "op", "show", "--no-graph", kept(done)[-1], ok=False)
    text = shown.stdout + shown.stderr
    body = [line for line in text.splitlines()[3:] if line.strip()]
    for word in ("divergent", "conflict"):
        if word in text:
            return f"no: {word}"
    return "yes" if any(line.startswith(("Changed", "○", "+", "-", " ")) for line in body) else "no: nothing would change"


def outcome(repo, done):
    return "error" if done.returncode else "two versions" if ids(repo, "divergent()") else "conflict" if ids(repo, "conflicts() & mutable()") else "one version"


def changed_files(before, after):
    return sorted(name for name in {*before, *after} if before.get(name) != after.get(name))


def tried_first(command, later):
    repo, op = scene(re.sub(r"\W+", "-", f"t-{command}-{later}"), command, later)
    before, newest = disk(repo), operations(repo, 1)[0][0]
    says = trial(repo, op)
    quiet = disk(repo) == before and operations(repo, 1)[0][0] == newest
    done = jj(repo, "op", "revert", op, ok=False)
    after = disk(repo)
    return (f"   {command:31} then {later:13} the trial: {says[:60]:62} for real: {outcome(repo, done)}, files that changed on disk: {changed_files(before, after) or 'none'}"
            f"{', LATER WORK GONE' if 'c.txt' in before and 'c.txt' not in after else ''}{'' if quiet else ' (THE TRIAL CHANGED SOMETHING)'}")


print("\n".join(each(tried_first, SCENES)))

print("\n## 3. Rows that jj refuses to undo")
repo = clone("refuses")
(repo / "b.txt").write_text("b\n")
jj(repo, "status")
at = operations(repo, 1)[0][0]
jj(repo, "describe", "-m", "one")
jj(repo, f"--at-operation={at}", "describe", "-m", "two")
jj(repo, "status", ok=False)
for op in (operations(repo, 1)[0], operations(repo)[-1]):
    done = jj(repo, "op", "revert", op[0], ok=False)
    print(f"   {short(op[1]) or '(the first one)'}: exit {done.returncode}: {first_line(done)}")

print("\n## 4. Taking back what one turn did to files, with a look at its start and one at its end")
LOOK = ("--no-integrate-operation", "status", "--config=snapshot.auto-track='none()'")
MIDDLE = {"only edited": (), "ran jj status in the middle": ("status",), "ran jj commit in the middle": ("commit", "-m", "the agent's commit")}
BOTH_NAMES = ("-T", 'source.path() ++ "\\n" ++ target.path() ++ "\\n"')
print(f"""   A look: jj --no-integrate-operation status --config=snapshot.auto-track='none()'. Its lines with ? are new files that jj doesn't track yet.
   The turn's list: jj diff --from 'at_operation(<start>, @)' --to @ -T '{BOTH_NAMES[1]}', read at the operation of the look at the end, and the new files that this look names.
   The rule: what the look at the start calls new was there before the turn, and isn't in the list. A name that ends with / stands for everything in that folder.
   Two looks without none() copy the new files into jj's store, and need no rule.
   Then jj restore --from 'at_operation(<start>, @)' --into @, with every file in the list as root-file:"<file>" and every folder as root:"<folder>/", but not mine.txt, which the person edited meanwhile.""")


def look(repo, *words):
    """The operation to read at, and the new files."""
    done = jj(repo, *(words or LOOK))
    return (kept(done) or [operations(repo, 1)[0][0]])[-1], {line[2:] for line in done.stdout.splitlines() if line.startswith("? ")}


def turns_list(repo, start, names=BOTH_NAMES, words=LOOK):
    end, new = look(repo, *words)
    return new | set(jj(repo, "--ignore-working-copy", f"--at-operation={end}", "diff", "--from", f"at_operation({start}, @)", "--to", "@", *names).stdout.splitlines())


def before_the_turn(name, new):
    return any(name == one or one.endswith("/") and name.startswith(one) for one in new)


def written(name):
    return f"{'root' if name.endswith('/') else 'root-file'}:{json.dumps(name)}"


def restore(repo, operation, names):
    return jj(repo, "restore", "--from", f"at_operation({operation}, @)", "--into", "@", *map(written, sorted(names)), ok=False)


HOW = ("with the rule", "without the rule", "looks without none()")


def one_turn(colocated, worked, how):
    words = LOOK[:2] if how == HOW[2] else LOOK
    repo = clone(f"turn-{colocated}-{'-'.join(worked.split()[:3])}-{HOW.index(how)}", colocated)
    (repo / "mine.txt").write_text("mine\n")
    (repo / "both.txt").write_text("recorded\n")
    jj(repo, "describe", "-m", "my change")
    (repo / "both.txt").write_text("before the turn\n")
    (repo / "notes").mkdir()
    own = {"open.txt": "the person's\n", "notes/open.txt": "the person's\n"}
    for name, text in own.items():
        (repo / name).write_text(text)
    start, new = look(repo, *words)
    (repo / "made").mkdir()
    for name in ("both.txt", "agent.txt", "notes/agent.txt", "made/agent.txt"):
        (repo / name).write_text("the agent's\n")
    if MIDDLE[worked]:
        jj(repo, *MIDDLE[worked])
    (repo / "agent-2.txt").write_text("the agent's\n")
    own["mine.txt"] = "mine, while the agent worked\n"
    (repo / "mine.txt").write_text(own["mine.txt"])
    files = {name for name in turns_list(repo, start, words=words) if not (how == HOW[0] and before_the_turn(name, new))}
    own["after.txt"] = "the person's, after the turn\n"
    (repo / "after.txt").write_text(own["after.txt"])
    back = restore(repo, start, files - {"mine.txt"})
    now = disk(repo)
    lost = [name for name in own if now.get(name) != own[name]]
    said = f"   {git_word(colocated)}, the agent {worked}. New at the start: {', '.join(sorted(new))}\n" if how == HOW[0] else ""
    said += (f"      {how + ':':21} the list: {', '.join(sorted(files))}. jj restore: exit {back.returncode}, both.txt is {now['both.txt'].strip()!r}, the agent's files that stay: {', '.join(n for n in now if 'agent' in n) or 'none'}, "
             f"the person's files that leave the disk: {', '.join(lost) or 'none'}, versions: {len(ids(repo, 'divergent()', 'commit_id')) or 1}")
    if lost:
        restore(repo, operations(repo, 2)[1][0], lost)
        said += f"\n         they come back with jj restore --from 'at_operation(<the operation before that restore>, @)': {all(disk(repo).get(name) == own[name] for name in lost)}"
    return said


print("\n".join(each(one_turn, [(colocated, worked, how) for colocated in (True, False) for worked in MIDDLE for how in HOW])))


def renamed(colocated, names, worked):
    repo = clone(f"renamed-{colocated}-{'-'.join(worked.split()[:3])}-{len(names)}", colocated)
    start, _ = look(repo)
    (repo / "a.txt").rename(repo / "z.txt")
    if MIDDLE[worked]:
        jj(repo, *MIDDLE[worked])
    files = turns_list(repo, start, names)
    restore(repo, start, files)
    return f"the list: {', '.join(sorted(files))}; after jj restore, on the disk: {', '.join(disk(repo)) or 'NOTHING, it is gone under both names'}"


print("\n   The agent renamed a file that jj knows, a.txt, to z.txt. Is it back under its old name?")
jobs = [(names, worked) for names in (BOTH_NAMES, ("--name-only",)) for worked in MIDDLE]
for (names, worked), said in zip(jobs, both_kinds(renamed, jobs)):
    print(f"      {'the list above' if names == BOTH_NAMES else 'jj diff --name-only'}, the agent {worked}: {said}")


def new_folder(colocated, form):
    repo = clone(f"folder-{colocated}-{form}", colocated)
    start, _ = look(repo)
    (repo / "made").mkdir()
    (repo / "made/new.txt").write_text("the agent's\n")
    files = turns_list(repo, start)
    back = jj(repo, "restore", "--from", f"at_operation({start}, @)", "--into", "@", *(f'{form}:"{name}"' for name in files), ok=False)
    return f"the list: {', '.join(files)}; exit {back.returncode}; made/new.txt {'STAYS on the disk' if (repo / 'made/new.txt').exists() else 'leaves the disk'}"


print("\n   The agent made a new folder. How must jj restore name it?")
for form, said in zip(("root-file", "root"), both_kinds(new_folder, [("root-file",), ("root",)])):
    print(f"      {form}:\"made/\": {said}")


def without_names(colocated):
    repo = clone(f"no-names-{colocated}", colocated)
    start, _ = look(repo)
    (repo / "a.txt").write_text("the person's edit\n")
    restore(repo, start, ())
    return "stays" if "edit" in disk(repo)["a.txt"] else "is GONE from the disk"


print(f"\n   jj restore with no file name, as when the list is empty: what the person edited meanwhile {both_kinds(without_names, [()])[0]}")
print("\n   A new file of the person, draft.txt, was there before the turn. Then the agent changed it. Can the list tell, and does the old text come back?")
OLD = "the person's draft\n"
AGENT = {"left alone": lambda repo: None, "edited": lambda repo: (repo / "draft.txt").write_text("the agent's text\n"), "deleted": lambda repo: (repo / "draft.txt").unlink(), "moved": lambda repo: (repo / "draft.txt").rename(repo / "moved.txt")}
LOOKS = {"with the two looks above": LOOK, "with two looks that copy new files too, so without none()": LOOK[:2]}


def size_and_time(path):
    return (path.stat().st_size, path.stat().st_mtime_ns) if path.exists() else None


def draft(colocated, how, did, when):
    repo = clone(f"draft-{colocated}-{did.split()[0]}-{when.split()[-2]}-{len(LOOKS[how])}", colocated)
    (repo / "draft.txt").write_text(OLD)
    start, new = look(repo, *LOOKS[how])
    noted = size_and_time(repo / "draft.txt")
    store = repo / ".jj/repo/store"
    git_dir = (store / (store / "git_target").read_text().strip()).resolve()
    stored = git(top, f"--git-dir={git_dir}", "cat-file", "-e", git(top, "hash-object", str(repo / "draft.txt")).stdout.strip(), ok=False).returncode == 0
    if when == "jj status before that":
        jj(repo, "status")
    AGENT[did](repo)
    if when == "jj status after that":
        jj(repo, "status")
    files = turns_list(repo, start, words=LOOKS[how])
    listed = sorted(name for name in files if not before_the_turn(name, new))
    marked = ", there before the turn: " + ", ".join(sorted(new)) if new else ""
    now = size_and_time(repo / "draft.txt")
    on_disk, answer, taken_back = "isn't on the disk" if now is None else "has the size and time of before" if now == noted else "has another size or time", "no operation has it", ""
    if did == "left alone":
        return f"draft.txt {on_disk}; the list: {', '.join(listed) or 'empty'}{marked}"
    if did == "moved":
        restore(repo, start, listed)
        taken_back = f"; after taking the list back, its text is {'on' if OLD in disk(repo).values() else 'nowhere on'} the disk"
    for op, name in [(start, "the look at the start"), *((o[0], "the list of operations") for o in operations(repo))]:
        file = next((file for file in ("draft.txt", "moved.txt") if jj(repo, "--ignore-working-copy", f"--at-operation={op}", "file", "show", "-r", "@", file, ok=False).stdout == OLD), None)
        if file:
            restore(repo, op, [file])
            answer = f"jj restore brings it back from {name}{'' if file == 'draft.txt' else ', as ' + file}" if disk(repo).get(file) == OLD else "jj restore FAILS"
            break
    return f"draft.txt {on_disk}; the list: {', '.join(listed) or 'empty'}{marked}{taken_back}; the old text: {'copied by the look' if stored else 'not copied by the look'}, {answer}"


for how in LOOKS:
    print(f"   {how}")
    jobs = [(how, did, when) for did in AGENT for when in ("no jj command in the turn", "jj status after that", "jj status before that")]
    for (_, did, when), said in zip(jobs, both_kinds(draft, jobs)):
        print(f"      {did}, {when}: {said}")

print("\n## 5. The message of the undo button")
ROW = "--config=templates.commit_summary='format_commit_summary_with_refs(self, separate(\" \", local_bookmarks, local_tags))'"
print(f"""   1: jj --no-integrate-operation op revert <ID>
   2: jj --ignore-working-copy op show <trial ID> --summary {ROW}
   3: jj --ignore-working-copy diff --summary --from 'at_operation(<trial ID>-, @)' --to 'at_operation(<trial ID>, @)'
   4: jj op revert <ID>
   It says: stop if 1 names no trial, or if you read "New conflicts appeared", "(divergent)", ?? behind a name, or nothing below "args:".""")
AGAIN, AGAIN_OPEN, IN_THE_TEXT, OLD_CONFLICT = "the bookmark deleted again", "the bookmark deleted again, and an edit not recorded", "jj describe -m \"Fix a conflict ...\"", "jj describe, in a change that has a conflict already"
OWN_ROW = 'templates.commit_summary = \'commit_id.short() ++ " " ++ description.first_line()\'\n'


def then(*steps):
    """The first of the steps is the operation that the person wants to undo, and the others came later."""
    def make(repo):
        jj(repo, *steps[0])
        op = operations(repo, 1)[0][0]
        for step in steps[1:]:
            jj(repo, *step)
        return op
    return make


BOOKMARK, TAG = ("bookmark", "set", "topic", "--allow-backwards", "-r"), ("tag", "set", "v1", "--allow-move", "-r")
# {the case: (what came before, the operation and what came later)}. The change below the current one is @-.
NAMES = {"jj bookmark set, then nothing": ([(*BOOKMARK, "main@origin")], then((*BOOKMARK, "@-"))),
         "jj bookmark set, then jj new": ([(*BOOKMARK, "main@origin")], then((*BOOKMARK, "@-"), ("new",))),
         "jj bookmark set, then the bookmark moved again": ([(*BOOKMARK, "main@origin")], then((*BOOKMARK, "@-"), (*BOOKMARK, "@"))),
         "jj bookmark create, then the bookmark moved": ([], then(("bookmark", "create", "topic", "-r", "@-"), (*BOOKMARK, "@"))),
         "jj describe on a change with a bookmark, then nothing": ([(*BOOKMARK, "@")], then(("describe", "-m", "a wrong text"))),
         "jj describe on a change with a bookmark, then the bookmark moved": ([(*BOOKMARK, "@")], then(("describe", "-m", "a wrong text"), (*BOOKMARK, "@-"))),
         "jj abandon @- with a bookmark on it, then the bookmark moved": ([(*BOOKMARK, "@-")], then(("abandon", "@-", "--retain-bookmarks"), (*BOOKMARK, "@"))),
         "jj describe with ?? in the text, then nothing": ([], then(("describe", "-m", "Why does it fail?? | first try"))),
         "jj tag set, then nothing": ([(*TAG, "main@origin")], then((*TAG, "@-"))),
         "jj tag set, then the tag moved again": ([(*TAG, "main@origin")], then((*TAG, "@-"), (*TAG, "@"))),
         "jj edit @-, then nothing": ([], then(("edit", "@-"))),
         "jj new main@origin, then nothing": ([], then(("new", "main@origin")))}
OWN = {"jj describe, then edit, and the person has a row without (divergent)": ("jj describe", "edit"), "jj commit, then nothing, and the person has a row without (divergent)": ("jj commit", "nothing")}


def view(repo, operation):
    """Every change, name and workspace at an operation."""
    at = ("--ignore-working-copy", f"--at-operation={operation}")
    return [jj(repo, *at, *words).stdout for words in (("log", "--no-graph", "-r", "all()", "-T", 'commit_id ++ "\\n"'), ("bookmark", "list", "--all"), ("tag", "list"), ("workspace", "list"))]


def everything(repo, colocated):
    """What a trial must leave alone."""
    refs = [line for line in git(repo, "for-each-ref", "--format=%(refname) %(objectname)").stdout.splitlines() if "refs/jj/" not in line] + [(repo / ".git/HEAD").read_text()] if colocated else []
    return refs, disk(repo), operations(repo), [(repo / ".jj/working_copy" / name).read_bytes() for name in ("tree_state", "checkout")]


def message(number, case, colocated):
    name, own = f"m{number}-{colocated}", {}
    if case in NAMES:
        repo, _ = scene(name, "jj commit", "nothing", colocated)
        (repo / "open.txt").write_text("not finished\n")
        jj(repo, "describe", "-m", "third")
        before_it, make = NAMES[case]
        for words in before_it:
            jj(repo, *words)
        op = make(repo)
    elif case in (IN_THE_TEXT, OLD_CONFLICT):
        repo, _ = scene(name, "jj new", "nothing", colocated)
        if case == OLD_CONFLICT:
            for text in ("one", "two"):
                jj(repo, "new", "main@origin", "-m", text)
                (repo / "x.txt").write_text(f"{text}\n")
            jj(repo, "rebase", "-r", "@", "-o", 'description(exact:"one\\n")')
        jj(repo, "describe", "-m", "a wrong text" if case == OLD_CONFLICT else "Fix a conflict in the login")
        op = operations(repo, 1)[0][0]
    else:
        command, later = OWN.get(case) or case.split(", then ")
        repo, op = scene(name, command, later if later in LATER else "nothing", colocated)
        if case in OWN:
            settings = top / f"{name}.toml"
            settings.write_text((top / "jj.toml").read_text() + OWN_ROW)
            own = {"JJ_CONFIG": str(settings)}
        if later in (AGAIN, AGAIN_OPEN):
            jj(repo, "bookmark", "delete", "topic")
            if later == AGAIN_OPEN:
                (repo / "c.txt").write_text("later work\n")
    conflicts, before = len(ids(repo, "conflicts()")), everything(repo, colocated)
    first = jj(repo, "--no-integrate-operation", "op", "revert", op, ok=False, **own)
    recorded_first = "Snapshot operation left" in first.stderr
    trial_id = kept(first)[-1] if len(kept(first)) > recorded_first else None
    show = lambda operation, *row: jj(repo, "--ignore-working-copy", "op", "show", operation, "--summary", *row, **own).stdout
    second = show(trial_id, ROW.replace("'format", "format").removesuffix("'")) if trial_id else ""
    plain = show(trial_id) if trial_id else ""
    third = jj(repo, "--ignore-working-copy", "diff", "--from", f"at_operation({trial_id}-, @)", "--to", f"at_operation({trial_id}, @)", *BOTH_NAMES, **own).stdout.splitlines() if trial_id else []
    quiet, files, newest = everything(repo, colocated) == before, disk(repo), operations(repo, 1)[0][0]
    fourth = jj(repo, "op", "revert", op, ok=False, **own)
    now = operations(repo, 2)
    nothing = now[0][0] == newest or not now[0][1].startswith("revert") or view(repo, now[0][0]) == view(repo, now[1][0])
    twice = jj(repo, "bookmark", "list", "--conflicted").stdout + jj(repo, "tag", "list", "--conflicted").stdout
    really = "an error" if fourth.returncode else "two versions" if ids(repo, "divergent()") else "a new conflict" if len(ids(repo, "conflicts()")) > conflicts else "a name on two changes" if twice else "nothing changed" if nothing else "one version, and something changed"
    signs = {"no trial": not trial_id, "New conflicts appeared": "New conflicts appeared" in first.stderr, "(divergent)": "(divergent)" in second,
             "??": any("??" in row.split(" | ")[0] for row in second.splitlines() if " | " in row), 'nothing below "args:"': bool(trial_id) and not second.split("args: ", 1)[1].partition("\n")[2].strip()}
    changed = changed_files(files, disk(repo))
    return {"case": case, "really": really, "signs": [sign for sign, there in signs.items() if there], "plain": "(divergent)" in plain or "??" in plain, "quiet": quiet, "two IDs": len(kept(first)) == 2,
            "changed": changed, "named": sorted(set(third)) == changed, "named by 2": all(name in second for name in changed)}


scenes = [f"{command}, then {later}" for command, later in SCENES] + [f"jj bookmark create, then {later}" for later in (AGAIN, AGAIN_OPEN)] + [IN_THE_TEXT, OLD_CONFLICT, *NAMES, *OWN]
cases = each(message, [(number, case, colocated) for number, case in enumerate(scenes) for colocated in (True, False)])
print(f"   {len(cases)} cases: {len(scenes)} with .git and the same without. After 1 to 3, the list of operations, the files, jj's own state, git's branches and its HEAD were as before in {sum(c['quiet'] for c in cases)}")
for really in dict.fromkeys(c["really"] for c in cases):
    mine = [c for c in cases if c["really"] == really]
    print(f"   really {really}: {len(mine)}. The message says stop in {sum(bool(c['signs']) for c in mine)}")
    for case in dict.fromkeys(f"{c['case']}: {', '.join(c['signs']) or 'no sign'}" for c in mine if bool(c["signs"]) == (really == "one version, and something changed") or c["case"] in NAMES or c["case"] in OWN):
        print(f"      {case}")
print(f"   With the person's own row in place of the one in 2, \"(divergent)\" and ?? are missing in {sum(not c['plain'] and bool(set(c['signs']) & {'(divergent)', '??'}) for c in cases)} of the {sum(bool(set(c['signs']) & {'(divergent)', '??'}) for c in cases)} cases where 2 has one of them")
print(f"   With edits that jj hadn't recorded, 1 prints two IDs: {sum(c['two IDs'] for c in cases)} cases. The last one is the trial")
moved = [c for c in cases if c["changed"]]
print(f"   4 changed files on the disk in {len(moved)} cases. 3 named exactly these files, or none where there were none, in {sum(c['named'] for c in cases)} of {len(cases)}. 2 had named them in {sum(c['named by 2'] for c in moved)} of the {len(moved)}")
for case in dict.fromkeys(c["case"] for c in moved if not c["named by 2"]):
    print(f"      not named by 2: {case}")
for case in dict.fromkeys(c["case"] for c in cases if not c["named"]):
    print(f"      NOT RIGHT IN 3: {case}")
