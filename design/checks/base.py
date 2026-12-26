"""Shared by the tests in this folder: throwaway repositories with a home, jj settings and git settings of their own."""

import subprocess
from pathlib import Path


class Lab:
    def __init__(self, jj, top):
        self.program, self.top = str(Path(jj).resolve()), Path(top).resolve()
        self.top.mkdir(parents=True)
        for name in ("home", "xdg"):
            (self.top / name).mkdir()
        (self.top / "jj.toml").write_text('[user]\nname = "Lab"\nemail = "lab@example.invalid"\n')
        (self.top / "gitconfig").write_text("[user]\nname = Lab\nemail = lab@example.invalid\n[init]\ndefaultBranch = main\n")
        self.env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "HOME": str(self.top / "home"), "XDG_CONFIG_HOME": str(self.top / "xdg"),
                    "JJ_CONFIG": str(self.top / "jj.toml"), "GIT_CONFIG_GLOBAL": str(self.top / "gitconfig"), "GIT_CONFIG_SYSTEM": "/dev/null"}

    def run(self, cwd, *argv, ok=True, **more):
        done = subprocess.run([str(a) for a in argv], cwd=cwd, env={**self.env, **more}, capture_output=True, text=True, timeout=120)
        if ok and done.returncode:
            raise SystemExit(f"{argv} in {cwd} failed: {done.stdout}{done.stderr}")
        return done

    def jj(self, cwd, *words, ok=True, **more):
        return self.run(cwd, self.program, "--no-pager", "--color=never", *words, ok=ok, **more)

    def git(self, cwd, *words, ok=True, **more):
        return self.run(cwd, "git", *words, ok=ok, **more)

    def read(self, cwd, *words):
        return self.jj(cwd, "--ignore-working-copy", "--at-operation=@", *words).stdout

    def version(self):
        return self.run(self.top, self.program, "--version").stdout.strip()


def first_line(done):
    return next(iter((done.stderr or done.stdout).splitlines()), "")
