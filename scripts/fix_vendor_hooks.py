#!/usr/bin/env python3
"""
Instantiate ALL Qualcomm vendor-hook tracepoints in this 4.19 tree.

Root cause
----------
include/trace/hooks/*.h use DECLARE_HOOK() to declare tracepoints, but this
tree has no translation unit instantiating them with CREATE_TRACE_POINTS
(CAF normally ships kernel/trace/trace_hooks.c; it is absent here). Any caller
of trace_android_vh_*() then fails at final link:

    undefined reference to `__tracepoint_android_vh_set_memory_*'
    undefined reference to `__tracepoint_android_vh_check_bpf_syscall'
    ...

Fix
---
For every header under include/trace/hooks/ that actually declares hooks,
create ONE dedicated C translation unit:

    #define CREATE_TRACE_POINTS
    #include <trace/hooks/<name>.h>

and wire the object into kernel/trace/Makefile.

One TU per header is REQUIRED: define_trace.h undefines CREATE_TRACE_POINTS
after processing the first header, so including two hook headers in a single
TU only generates symbols for the first one.

Idempotent: headers already instantiated elsewhere are skipped; the legacy
single-header file from the earlier fix is removed to avoid duplicate symbols.
"""
import sys
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
trace_dir = root / "kernel" / "trace"
mkfile = trace_dir / "Makefile"
hooks_dir = root / "include" / "trace" / "hooks"
MARK = "KSU_VENDOR_HOOKS_FIX"
LEGACY = "ksu_vendor_hooks.c"

if not hooks_dir.is_dir():
    print("[WARN] %s not found; skip" % hooks_dir)
    sys.exit(0)

# Drop the legacy single-header fix from the previous attempt. It only covered
# memory.h; keeping it beside the new per-header TUs would duplicate symbols.
legacy = trace_dir / LEGACY
if legacy.is_file() and MARK in legacy.read_text(errors="surrogateescape"):
    legacy.unlink()
    print("[CLEANUP] removed legacy %s" % LEGACY)

# Collect hook headers: must DECLARE_HOOK() and define TRACE_SYSTEM. The
# vendor_hooks.h macro-only header has neither and is not instantiated.
headers = []
for h in sorted(hooks_dir.glob("*.h")):
    try:
        t = h.read_text(errors="surrogateescape")
    except OSError:
        continue
    if "DECLARE_HOOK(" in t and "#define TRACE_SYSTEM" in t:
        headers.append(h)

if not headers:
    print("[WARN] no DECLARE_HOOK headers found; skip")
    sys.exit(0)

print("[INFO] hook headers: %s" % ", ".join(h.name for h in headers))

# Find headers already instantiated by any .c in kernel/trace/.
already = set()
for cf in trace_dir.glob("*.c"):
    try:
        t = cf.read_text(errors="surrogateescape")
    except OSError:
        continue
    if "CREATE_TRACE_POINTS" not in t:
        continue
    for h in headers:
        if ("trace/hooks/%s" % h.name) in t:
            already.add(h.name)
            print("[SKIP] %s already instantiated by %s" % (h.name, cf.name))

created = []
for h in headers:
    if h.name in already:
        continue
    cfile = trace_dir / ("ksu_hook_%s.c" % h.stem)
    src = (
        "/* SPDX-License-Identifier: GPL-2.0 */\n"
        "/* %s: instantiate %s vendor hooks */\n"
        "#define CREATE_TRACE_POINTS\n"
        "#include <trace/hooks/%s>\n" % (MARK, h.name, h.name)
    )
    if cfile.is_file() and cfile.read_text(errors="surrogateescape") == src:
        print("[SKIP] %s already present" % cfile.name)
    else:
        cfile.write_text(src, encoding="utf-8")
        print("[PATCHED] created %s" % cfile.name)
    created.append(cfile)

if not mkfile.is_file():
    print("[WARN] %s not found; cannot wire objects" % mkfile)
    sys.exit(0)

txt = mkfile.read_text(errors="surrogateescape")
# Remove stale legacy object line left by the previous fix.
legacy_line = "obj-$(CONFIG_TRACEPOINTS) += ksu_vendor_hooks.o"
if legacy_line in txt:
    txt = txt.replace(legacy_line, "")
    mkfile.write_text(txt, encoding="utf-8")
    print("[CLEANUP] removed legacy Makefile line")

txt = mkfile.read_text(errors="surrogateescape")
missing = []
for h in headers:
    line = "obj-$(CONFIG_TRACEPOINTS) += ksu_hook_%s.o" % h.stem
    if line not in txt:
        missing.append(line)
if missing:
    with mkfile.open("a", encoding="utf-8") as f:
        f.write("\n# %s\n" % MARK)
        f.write("\n".join(missing) + "\n")
    print("[PATCHED] wired %d object(s) into kernel/trace/Makefile" % len(missing))
else:
    print("[SKIP] Makefile already wired")

print("[DONE] instantiated %d/%d hook headers" % (len(headers) - len(already), len(headers)))
