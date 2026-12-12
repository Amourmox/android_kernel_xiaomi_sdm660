#!/usr/bin/env python3
"""
Fix a pre-existing build break in this Qualcomm 4.19 tree:
compiler.h defines WRITE_ONCE as a statement macro (do{}while(0), no return
value), but lib/fault-inject.c uses it in `if (!WRITE_ONCE(...))` which
requires the upstream expression-macro form. Clang errors with
"expected expression" at fault-inject.c:114.

Rewrite the one line to an equivalent, macro-safe form. Idempotent.
"""
import sys
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
p = root / "lib" / "fault-inject.c"
if not p.is_file():
    print(f"[WARN] {p} not found, skip")
    sys.exit(0)

text = p.read_text(errors="surrogateescape")
old = "\t\t\tif (!WRITE_ONCE(current->fail_nth, fail_nth - 1))\n\t\t\t\tgoto fail;"
new = ("\t\t\tWRITE_ONCE(current->fail_nth, fail_nth - 1);\n"
       "\t\t\tif (!current->fail_nth)\n"
       "\t\t\t\tgoto fail;")
if "BAKASU_FAULT_FIX" in text:
    print("[SKIP] fault-inject.c already fixed")
elif old in text:
    p.write_text(text.replace(old, new, 1) + "", encoding="utf-8", errors="surrogateescape")
    # marker comment
    t = p.read_text(errors="surrogateescape")
    p.write_text(t.replace("bool should_fail(struct fault_attr *attr, ssize_t size)",
                          "/* BAKASU_FAULT_FIX: WRITE_ONCE statement-macro safe */\nbool should_fail(struct fault_attr *attr, ssize_t size)", 1),
                 encoding="utf-8", errors="surrogateescape")
    print("[PATCHED] fault-inject.c")
else:
    print("[WARN] fault-inject.c anchor not found (kernel variant); leaving untouched")
