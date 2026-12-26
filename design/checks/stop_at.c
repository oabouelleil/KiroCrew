/* Use this one, from version 3.2 of the design. It kills only the command that it started and that one's children.
 * Never run the one from version 3 (commit 5b83e134fedc). It also killed by the numbers of processes that had
 * ended already. Linux gives such a number to a new process, so it could end a program that wasn't its own.
 *
 * Runs a command and kills it, with all its children, just before its Nth change to the disk.
 *
 *   stop_at <N> <log> <command> [args...]
 *
 * N = 0 never kills, and only writes the log. A "change" is a system call that makes, renames, links, deletes,
 * truncates, or writes to a file. Exit code: 137 when it killed, otherwise the command's own.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ptrace.h>
#include <sys/syscall.h>
#include <sys/types.h>
#include <sys/uio.h>
#include <sys/wait.h>
#include <stdint.h>
#include <unistd.h>

#ifndef PTRACE_O_EXITKILL
#define PTRACE_O_EXITKILL (1 << 20)
#endif
#undef PTRACE_GET_SYSCALL_INFO
#define PTRACE_GET_SYSCALL_INFO 0x420e
#undef PTRACE_SYSCALL_INFO_ENTRY
#define PTRACE_SYSCALL_INFO_ENTRY 1

struct call_info {
    uint8_t op, pad[3];
    uint32_t arch;
    uint64_t ip, sp;
    union {
        struct { uint64_t nr, args[6]; } entry;
        uint64_t room[8];
    };
};
#define __ptrace_syscall_info call_info

static pid_t seen[65536];
static int nseen;

static void remember(pid_t p) {
    for (int i = 0; i < nseen; i++) if (seen[i] == p) return;
    if (nseen < 65536) seen[nseen++] = p;
}

/* It has ended, so its number can go to any other process from now on. That one must never be killed. */
static void forget(pid_t p) {
    for (int i = 0; i < nseen; i++) if (seen[i] == p) { seen[i] = seen[--nseen]; return; }
}

static void text(pid_t p, unsigned long addr, char *out, size_t cap) {
    size_t n = 0;
    out[0] = 0;
    while (n + 8 < cap) {
        errno = 0;
        long w = ptrace(PTRACE_PEEKDATA, p, addr + n, 0);
        if (errno) break;
        memcpy(out + n, &w, 8);
        for (int i = 0; i < 8; i++) if (!out[n + i]) return;
        n += 8;
        out[n] = 0;
    }
    out[cap - 1] = 0;
}

static int fdpath(pid_t p, int fd, char *out, size_t cap) {
    char link[64];
    snprintf(link, sizeof link, "/proc/%d/fd/%d", p, fd);
    ssize_t n = readlink(link, out, cap - 1);
    if (n < 0) n = 0;
    out[n] = 0;
    return out[0] == '/' && strncmp(out, "/dev/", 5) && strncmp(out, "/proc/", 6);
}

static const char *change(pid_t p, struct __ptrace_syscall_info *si, char *path, size_t cap) {
    unsigned long *a = (unsigned long *)si->entry.args;
    char dir[4096];
    path[0] = 0;
    switch (si->entry.nr) {
    case SYS_open: if (!(a[1] & (O_CREAT | O_TRUNC))) return 0; text(p, a[0], path, cap); return "create";
    case SYS_openat: if (!(a[2] & (O_CREAT | O_TRUNC))) return 0; text(p, a[1], path, cap);
        if (path[0] != '/' && fdpath(p, (int)a[0], dir, sizeof dir)) { char t[4096]; snprintf(t, sizeof t, "%s/%s", dir, path); snprintf(path, cap, "%s", t); }
        return "create";
    case SYS_creat: text(p, a[0], path, cap); return "create";
    case SYS_mkdir: text(p, a[0], path, cap); return "mkdir";
    case SYS_mkdirat: text(p, a[1], path, cap); return "mkdir";
    case SYS_rename: text(p, a[1], path, cap); return "rename";
    case SYS_renameat: case SYS_renameat2: text(p, a[3], path, cap); return "rename";
    case SYS_link: text(p, a[1], path, cap); return "link";
    case SYS_linkat: text(p, a[3], path, cap); return "link";
    case SYS_symlink: text(p, a[1], path, cap); return "symlink";
    case SYS_symlinkat: text(p, a[2], path, cap); return "symlink";
    case SYS_unlink: text(p, a[0], path, cap); return "unlink";
    case SYS_rmdir: text(p, a[0], path, cap); return "rmdir";
    case SYS_unlinkat: text(p, a[1], path, cap);
        if (path[0] != '/' && fdpath(p, (int)a[0], dir, sizeof dir)) { char t[4096]; snprintf(t, sizeof t, "%s/%s", dir, path); snprintf(path, cap, "%s", t); }
        return "unlink";
    case SYS_truncate: text(p, a[0], path, cap); return "truncate";
    case SYS_ftruncate: return fdpath(p, (int)a[0], path, cap) ? "truncate" : 0;
    case SYS_write: case SYS_pwrite64: case SYS_writev: case SYS_pwritev:
        return (int)a[0] > 2 && fdpath(p, (int)a[0], path, cap) ? "write" : 0;
    }
    return 0;
}

int main(int argc, char **argv) {
    if (argc < 4) return 2;
    long target = atol(argv[1]), count = 0;
    FILE *log = strcmp(argv[2], "-") ? fopen(argv[2], "w") : 0;
    pid_t root = fork();
    if (!root) {
        ptrace(PTRACE_TRACEME, 0, 0, 0);
        raise(SIGSTOP);
        execvp(argv[3], argv + 3);
        _exit(127);
    }
    int st, code = 1;
    waitpid(root, &st, 0);
    ptrace(PTRACE_SETOPTIONS, root, 0, PTRACE_O_TRACESYSGOOD | PTRACE_O_TRACEFORK | PTRACE_O_TRACEVFORK | PTRACE_O_TRACECLONE | PTRACE_O_TRACEEXEC | PTRACE_O_EXITKILL);
    remember(root);
    ptrace(PTRACE_SYSCALL, root, 0, 0);
    for (;;) {
        pid_t p = waitpid(-1, &st, __WALL);
        if (p < 0) break;
        if (WIFEXITED(st) || WIFSIGNALED(st)) {
            forget(p);
            if (p == root) code = WIFEXITED(st) ? WEXITSTATUS(st) : 128 + WTERMSIG(st);
            continue;
        }
        if (!WIFSTOPPED(st)) continue;
        int sig = WSTOPSIG(st), pass = 0;
        remember(p);
        if (st >> 8 == (SIGTRAP | PTRACE_EVENT_EXEC << 8)) {
            unsigned long before = p;  /* a thread that starts a program takes the number of its process */
            ptrace(PTRACE_GETEVENTMSG, p, 0, &before);
            if ((pid_t)before != p) forget((pid_t)before);
        }
        if (sig == (SIGTRAP | 0x80)) {
            struct __ptrace_syscall_info si;
            if (ptrace(PTRACE_GET_SYSCALL_INFO, p, sizeof si, &si) > 0 && si.op == PTRACE_SYSCALL_INFO_ENTRY) {
                char path[4096];
                const char *what = change(p, &si, path, sizeof path);
                if (what) {
                    count++;
                    if (log) { fprintf(log, "%ld %s %s\n", count, what, path); fflush(log); }
                    if (count == target) {
                        for (int i = 0; i < nseen; i++) kill(seen[i], SIGKILL);
                        while ((p = waitpid(-1, &st, __WALL)) > 0) if (WIFSTOPPED(st)) kill(p, SIGKILL);
                        return 137;
                    }
                }
            }
        } else if (sig == SIGTRAP || (sig == SIGSTOP)) {
            pass = 0;
        } else {
            pass = sig;
        }
        ptrace(PTRACE_SYSCALL, p, 0, pass);
    }
    return code;
}
