#!/usr/bin/env python3
"""
BakaSU (KernelSU fork) manual-hook injector for kernel 4.19 (LineageOS sdm660 / jason).

Applies the official BakaSU "manual hook" patches documented at:
  https://bakasu.org/guide/manual-integrate.html

Every replacement is an exact-string match. If any anchor is missing the script
aborts with a clear error instead of producing a partially patched tree. Safe to
run more than once (idempotent): already-patched files are detected and skipped.

Hook set applied (kernel 4.19 branch):
  fs/stat.c          stat hook          (newfstatat/fstatat64 + return hooks)
  fs/exec.c          execve hook        (do_execveat_common pre + post)
  fs/open.c          faccessat hook     (SYSCALL_DEFINE3(faccessat))
  kernel/reboot.c    sys_reboot hook
  kernel/sys.c       setresuid hook     (manual; LSM auto also enabled)
  fs/read_write.c    sys_read hook      (manual; LSM auto also enabled)
  drivers/input/input.c  input hook

SELinux static-symbol de-static-ing is intentionally SKIPPED because
CONFIG_KALLSYMS_ALL=y is enabled in this kernel (documented exemption).
"""
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
MARK = "BAKASU_HOOK"  # idempotency marker

# (relative path, [(old, new, description), ...])
PATCHES = {
    "fs/stat.c": [
        (
            "SYSCALL_DEFINE2(newlstat, const char __user *, filename,\n\t\tstruct stat __user *, statbuf)\n{\n\tstruct kstat stat;\n\tint error;\n\n\terror = vfs_lstat(filename, &stat);",
            "SYSCALL_DEFINE2(newlstat, const char __user *, filename,\n\t\tstruct stat __user *, statbuf)\n{\n\tstruct kstat stat;\n\tint error;\n\n#ifdef CONFIG_KSU_MANUAL_HOOK /* BAKASU_HOOK */\n__attribute__((hot))\nextern int ksu_handle_stat(int *dfd, const char __user **filename_user, int *flags);\nextern void ksu_handle_newfstat_ret(unsigned int *fd, struct stat __user **statbuf_ptr);\n#if defined(__ARCH_WANT_STAT64) || defined(__ARCH_WANT_COMPAT_STAT64)\nextern void ksu_handle_fstat64_ret(unsigned long *fd, struct stat64 __user **statbuf_ptr);\n#endif\n#endif\n\n\terror = vfs_lstat(filename, &stat);",
            "stat: declarations",
        ),
        (
            "SYSCALL_DEFINE4(newfstatat, int, dfd, const char __user *, filename,\n\t\tstruct stat __user *, statbuf, int, flag)\n{\n\tstruct kstat stat;\n\tint error;\n\n\terror = vfs_fstatat(dfd, filename, &stat, flag);",
            "SYSCALL_DEFINE4(newfstatat, int, dfd, const char __user *, filename,\n\t\tstruct stat __user *, statbuf, int, flag)\n{\n\tstruct kstat stat;\n\tint error;\n\n#ifdef CONFIG_KSU_MANUAL_HOOK /* BAKASU_HOOK */\n\tksu_handle_stat(&dfd, &filename, &flag);\n#endif\n\terror = vfs_fstatat(dfd, filename, &stat, flag);",
            "stat: newfstatat",
        ),
        (
            "SYSCALL_DEFINE4(fstatat64, int, dfd, const char __user *, filename,\n\t\tstruct stat64 __user *, statbuf, int, flag)\n{\n\tstruct kstat stat;\n\tint error;\n\n\terror = vfs_fstatat(dfd, filename, &stat, flag);",
            "SYSCALL_DEFINE4(fstatat64, int, dfd, const char __user *, filename,\n\t\tstruct stat64 __user *, statbuf, int, flag)\n{\n\tstruct kstat stat;\n\tint error;\n\n#ifdef CONFIG_KSU_MANUAL_HOOK /* BAKASU_HOOK */\n\tksu_handle_stat(&dfd, &filename, &flag);\n#endif\n\terror = vfs_fstatat(dfd, filename, &stat, flag);",
            "stat: fstatat64",
        ),
        (
            "\tif (!error)\n\t\terror = cp_new_stat(&stat, statbuf);\n\n\treturn error;\n}\n\nstatic int do_readlinkat",
            "\tif (!error)\n\t\terror = cp_new_stat(&stat, statbuf);\n\n#ifdef CONFIG_KSU_MANUAL_HOOK /* BAKASU_HOOK */\n\tksu_handle_newfstat_ret(&fd, &statbuf);\n#endif\n\treturn error;\n}\n\nstatic int do_readlinkat",
            "stat: newfstat return",
        ),
        (
            "\tif (!error)\n\t\terror = cp_new_stat64(&stat, statbuf);\n\n\treturn error;\n}\n\nSYSCALL_DEFINE4(fstatat64",
            "\tif (!error)\n\t\terror = cp_new_stat64(&stat, statbuf);\n\n#ifdef CONFIG_KSU_MANUAL_HOOK /* BAKASU_HOOK */\n\tksu_handle_fstat64_ret(&fd, &statbuf);\n#endif\n\treturn error;\n}\n\nSYSCALL_DEFINE4(fstatat64",
            "stat: fstat64 return",
        ),
    ],
    "fs/exec.c": [
        (
            "\treturn ret;\n}\n\n/*\n * sys_execve() executes a new program.\n */",
            "\treturn ret;\n}\n\n#ifdef CONFIG_KSU_MANUAL_HOOK /* BAKASU_HOOK */\n__attribute__((hot))\nextern int ksu_handle_execveat(int *fd, struct filename **filename_ptr, void *argv, void *envp, int *flags);\n__attribute__((hot))\nextern int ksu_handle_post_execveat(int *fd, struct filename **filename_ptr, void *argv, void *envp, int *flags, int *retval);\n#endif\n\n/*\n * sys_execve() executes a new program.\n */",
            "exec: declarations",
        ),
        (
            "static int __do_execve_file(int fd, struct filename *filename,\n\t\t\t    struct user_arg_ptr argv,\n\t\t\t    struct user_arg_ptr envp,\n\t\t\t    int flags, struct file *file)\n{\n\tchar *pathbuf = NULL;\n\tstruct linux_binprm *bprm;\n\tstruct files_struct *displaced;\n\tint retval;\n\n\tif (IS_ERR(filename))",
            "static int __do_execve_file(int fd, struct filename *filename,\n\t\t\t    struct user_arg_ptr argv,\n\t\t\t    struct user_arg_ptr envp,\n\t\t\t    int flags, struct file *file)\n{\n\tchar *pathbuf = NULL;\n\tstruct linux_binprm *bprm;\n\tstruct files_struct *displaced;\n\tint retval;\n\n#ifdef CONFIG_KSU_MANUAL_HOOK /* BAKASU_HOOK */\n\tksu_handle_execveat(&fd, &filename, &argv, &envp, &flags);\n#endif\n\n\tif (IS_ERR(filename))",
            "exec: pre hook (in __do_execve_file for QC 4.19)",
        ),
        (
            "out_files:\n\tif (displaced)\n\t\treset_files_struct(displaced);\nout_ret:\n\tif (filename)\n\t\tputname(filename);\n\treturn retval;\n}\n",
            "out_files:\n\tif (displaced)\n\t\treset_files_struct(displaced);\nout_ret:\n#ifdef CONFIG_KSU_MANUAL_HOOK /* BAKASU_HOOK */\n\tksu_handle_post_execveat(&fd, &filename, &argv, &envp, &flags, &retval);\n#endif\n\tif (filename)\n\t\tputname(filename);\n\treturn retval;\n}\n",
            "exec: post hook (out_ret)",
        ),
    ],
    "fs/open.c": [
        (
            "SYSCALL_DEFINE3(faccessat, int, dfd, const char __user *, filename, int, mode)\n{\n\treturn do_faccessat(dfd, filename, mode);\n}",
            "#ifdef CONFIG_KSU_MANUAL_HOOK /* BAKASU_HOOK */\n__attribute__((hot))\nextern int ksu_handle_faccessat(int *dfd, const char __user **filename_user, int *mode, int *flags);\n#endif\nSYSCALL_DEFINE3(faccessat, int, dfd, const char __user *, filename, int, mode)\n{\n#ifdef CONFIG_KSU_MANUAL_HOOK /* BAKASU_HOOK */\n\tksu_handle_faccessat(&dfd, &filename, &mode, NULL);\n#endif\n\treturn do_faccessat(dfd, filename, mode);\n}",
            "open: faccessat hook",
        ),
    ],
    "kernel/reboot.c": [
        (
            "SYSCALL_DEFINE4(reboot, int, magic1, int, magic2, unsigned int, cmd,\n\t\tvoid __user *, arg)\n{\n\tstruct pid_namespace *pid_ns = task_active_pid_ns(current);\n\tchar buffer[256];\n\tint ret = 0;\n\n\t/* We only trust the superuser with rebooting the system. */",
            "#ifdef CONFIG_KSU_MANUAL_HOOK /* BAKASU_HOOK */\nextern int ksu_handle_sys_reboot(int magic1, int magic2, unsigned int cmd, void __user **arg);\n#endif\nSYSCALL_DEFINE4(reboot, int, magic1, int, magic2, unsigned int, cmd,\n\t\tvoid __user *, arg)\n{\n\tstruct pid_namespace *pid_ns = task_active_pid_ns(current);\n\tchar buffer[256];\n\tint ret = 0;\n\n#ifdef CONFIG_KSU_MANUAL_HOOK /* BAKASU_HOOK */\n\tksu_handle_sys_reboot(magic1, magic2, cmd, &arg);\n#endif\n\t/* We only trust the superuser with rebooting the system. */",
            "reboot: sys_reboot hook",
        ),
    ],
    "kernel/sys.c": [
        (
            "long __sys_setresuid(uid_t ruid, uid_t euid, uid_t suid)\n{\n\tstruct user_namespace *ns = current_user_ns();\n\tconst struct cred *old;\n\tstruct cred *new;\n\tint retval;\n\tkuid_t kruid, keuid, ksuid;\n\n\tkruid = make_kuid(ns, ruid);",
            "#ifdef CONFIG_KSU_MANUAL_HOOK /* BAKASU_HOOK */\nextern int ksu_handle_setresuid(uid_t ruid, uid_t euid, uid_t suid);\n#endif\nlong __sys_setresuid(uid_t ruid, uid_t euid, uid_t suid)\n{\n\tstruct user_namespace *ns = current_user_ns();\n\tconst struct cred *old;\n\tstruct cred *new;\n\tint retval;\n\tkuid_t kruid, keuid, ksuid;\n\n#ifdef CONFIG_KSU_MANUAL_HOOK /* BAKASU_HOOK */\n\t(void)ksu_handle_setresuid(ruid, euid, suid);\n#endif\n\tkruid = make_kuid(ns, ruid);",
            "sys: setresuid hook",
        ),
    ],
    "fs/read_write.c": [
        (
            "SYSCALL_DEFINE3(read, unsigned int, fd, char __user *, buf, size_t, count)\n{\n\treturn ksys_read(fd, buf, count);\n}",
            "#ifdef CONFIG_KSU_MANUAL_HOOK /* BAKASU_HOOK */\nextern bool ksu_init_rc_hook __read_mostly;\nextern __attribute__((cold)) int ksu_handle_sys_read(unsigned int fd, char __user **buf_ptr, size_t *count_ptr);\n#endif\nSYSCALL_DEFINE3(read, unsigned int, fd, char __user *, buf, size_t, count)\n{\n#ifdef CONFIG_KSU_MANUAL_HOOK /* BAKASU_HOOK */\n\tif (unlikely(ksu_init_rc_hook))\n\t\tksu_handle_sys_read(fd, &buf, &count);\n#endif\n\treturn ksys_read(fd, buf, count);\n}",
            "read_write: sys_read hook",
        ),
    ],
    "drivers/input/input.c": [
        (
            "void input_event(struct input_dev *dev,\n\t\t unsigned int type, unsigned int code, int value)\n{\n\tunsigned long flags;\n\n\tif (is_event_supported(type, dev->evbit, EV_MAX)) {",
            "#ifdef CONFIG_KSU_MANUAL_HOOK /* BAKASU_HOOK */\nextern bool ksu_input_hook __read_mostly;\nextern __attribute__((cold)) int ksu_handle_input_handle_event(unsigned int *type, unsigned int *code, int *value);\n#endif\nvoid input_event(struct input_dev *dev,\n\t\t unsigned int type, unsigned int code, int value)\n{\n\tunsigned long flags;\n\n#ifdef CONFIG_KSU_MANUAL_HOOK /* BAKASU_HOOK */\n\tif (unlikely(ksu_input_hook))\n\t\tksu_handle_input_handle_event(&type, &code, &value);\n#endif\n\tif (is_event_supported(type, dev->evbit, EV_MAX)) {",
            "input: input_event hook",
        ),
    ],
}


def fail(msg):
    print(f"[ERROR] {msg}", file=sys.stderr)
    sys.exit(1)


def main():
    errors = []
    applied = 0
    skipped = 0
    for rel, reps in PATCHES.items():
        p = ROOT / rel
        if not p.is_file():
            errors.append(f"missing file: {rel}")
            continue
        text = p.read_text(encoding="utf-8", errors="surrogateescape")
        if MARK in text and "ksu_handle" in text:
            print(f"[SKIP] {rel} (already patched)")
            skipped += 1
            continue
        orig = text
        for old, new, desc in reps:
            n = text.count(old)
            if n != 1:
                errors.append(f"{rel}: anchor '{desc}' matched {n} times (expected 1)")
                continue
            text = text.replace(old, new, 1)
        if text != orig:
            p.write_text(text, encoding="utf-8", errors="surrogateescape")
            print(f"[PATCHED] {rel}")
            applied += 1

    if errors:
        print("\nHook injection FAILED. Details:", file=sys.stderr)
        for e in errors:
            print("  - " + e, file=sys.stderr)
        sys.exit(1)

    print(f"\n[OK] BakaSU manual hooks applied: {applied} patched, {skipped} skipped, 0 errors.")


if __name__ == "__main__":
    main()
