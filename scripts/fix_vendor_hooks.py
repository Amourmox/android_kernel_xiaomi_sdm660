#!/usr/bin/env python3
"""
Fix the pre-existing Qualcomm vendor-hook link failure in this 4.19 tree:

    undefined reference to `__tracepoint_android_vh_set_memory_x'
    undefined reference to `__tracepoint_android_vh_set_memory_ro'
    undefined reference to `__tracepoint_android_vh_set_memory_nx'

`include/trace/hooks/memory.h` DECLARE_HOOK()-s these tracepoints but the tree
has no translation unit instantiating them with CREATE_TRACE_POINTS (upstream
CAF ships kernel/trace/trace_hooks.c; it is absent here). Any caller of
trace_android_vh_set_memory_*() therefore fails at final link.

Fix: add a tiny C file that instantiates the hook tracepoints, and wire it into
kernel/trace/Makefile. Idempotent; skips if the tree already instantiates them.
"""
import sys
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
trace_dir = root / "kernel" / "trace"
cfile = trace_dir / "ksu_vendor_hooks.c"
mkfile = trace_dir / "Makefile"
header = root / "include" / "trace" / "hooks" / "memory.h"

MARK = "KSU_VENDOR_HOOKS_FIX"

if not header.is_file():
    print("[WARN] %s not found; skip" % header)
    sys.exit(0)

# Guard against duplicate definition: if any .c already does
# CREATE_TRACE_POINTS + includes trace/hooks/memory.h, the symbols exist.
already = False
for cf in (trace_dir.glob("*.c")):
    try:
        t = cf.read_text(errors="surrogateescape")
    except OSError:
        continue
    if "CREATE_TRACE_POINTS" in t and "trace/hooks/memory.h" in t:
        already = True
        print("[SKIP] %s already instantiates memory.h hooks" % cf)
        break

src = ("/* SPDX-License-Identifier: GPL-2.0 */\n"
       "/* %s: instantiate Qualcomm vendor hooks referenced by set_memory_*() */\n"
       "#define CREATE_TRACE_POINTS\n"
       "#include <trace/hooks/memory.h>\n" % MARK)

if not already:
    if cfile.is_file() and MARK in cfile.read_text(errors="surrogateescape"):
        print("[SKIP] %s already present" % cfile.name)
    else:
        cfile.write_text(src, encoding="utf-8")
        print("[PATCHED] created %s" % cfile)

if not mkfile.is_file():
    print("[WARN] %s not found; cannot wire object" % mkfile)
    sys.exit(0)

txt = mkfile.read_text(errors="surrogateescape")
line = "obj-$(CONFIG_TRACEPOINTS) += ksu_vendor_hooks.o"
if line in txt:
    print("[SKIP] Makefile already wired")
else:
    with mkfile.open("a", encoding="utf-8") as f:
        f.write("\n# %s\n%s\n" % (MARK, line))
    print("[PATCHED] wired %s into kernel/trace/Makefile" % cfile.name)
