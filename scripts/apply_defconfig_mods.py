#!/usr/bin/env python3
"""
Apply defconfig optimizations for the sdm660 (jason) kernel:
  - Enable BBR (BBRv1 built into this 4.19 tree) + fq packet scheduler,
    and make BBR the default congestion control.
  - Enable BakaSU (CONFIG_KSU) + manual hook chain + LSM auto hooks + KALLSYMS_ALL.
  - Explicitly keep SUSFS off (Remove Susfs requirement).
  - f2fs is already mainline + enabled; add safe ancillary options.
  - Assorted performance / responsiveness options that were not enabled.

Idempotent: safe to run multiple times. Edits `key=value` lines in place and
appends any missing lines once.
"""
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else ".")

TARGETS = [
    ROOT / "arch/arm64/configs/vendor/sdm660_defconfig",
    ROOT / "arch/arm64/configs/vendor/sdm660-perf_defconfig",
    # build.sh merges base -> xiaomi/sdm660.config -> xiaomi/<device>.config,
    # and kconfig keeps the LAST occurrence of a symbol. QCA_CLD_WLAN=m lives
    # in this fragment, so writing =y only into the base would be overridden.
    # Patch the fragment itself as well (idempotent, only touches this symbol).
    ROOT / "arch/arm64/configs/vendor/xiaomi/sdm660.config",
]

# final desired state for simple boolean/value options
SET = {
    # --- BBR / congestion control ---
    "CONFIG_TCP_CONG_BBR": "y",
    "CONFIG_DEFAULT_BBR": "y",
    "CONFIG_DEFAULT_TCP_CONG": '"bbr"',
    "CONFIG_NET_SCH_FQ": "y",          # required by BBR for pacing
    "CONFIG_NET_SCH_FQ_CODEL": "y",
    "CONFIG_NET_SCH_CAKE": "y",
    # --- BakaSU / KernelSU ---
    "CONFIG_KSU": "y",
    "CONFIG_KSU_MANUAL_HOOK": "y",
    "CONFIG_KSU_MANUAL_HOOK_AUTO_SETUID_HOOK": "y",
    "CONFIG_KSU_MANUAL_HOOK_AUTO_INITRC_HOOK": "y",
    "CONFIG_KSU_MANUAL_HOOK_AUTO_INPUT_HOOK": "y",
    "CONFIG_KALLSYMS_ALL": "y",        # avoid static-symbol export edits
    # --- Remove Susfs: explicitly disabled ---
    "CONFIG_KSU_SUSFS": None,          # None => force 'is not set'
    # --- f2fs ancillary (mainline fs/f2fs already enabled) ---
    "CONFIG_F2FS_FS_XATTR": "y",
    "CONFIG_F2FS_FS_POSIX_ACL": "y",
    "CONFIG_F2FS_IOSTAT": "y",
    "CONFIG_F2FS_STAT_FS": "y",
    # --- performance / responsiveness ---
    "CONFIG_HIGH_RES_TIMERS": "y",
    "CONFIG_NO_HZ": "y",
    "CONFIG_RCU_NOCB_CPU": "y",
    "CONFIG_SCHED_AUTOGROUP": "y",
    "CONFIG_CRYPTO_USER_API": "y",     # often needed by userspace tools
    "CONFIG_CRYPTO_USER_API_HASH": "y",
    # --- WiFi: build the qcacld-3.0 driver into the kernel instead of a module ---
    # ROM cannot load an out-of-tree wlan.ko that matches this rebuilt kernel,
    # so the driver must be built in (=y). It is tristate with no forced-m
    # dependency; CFG80211/ICNSS are already =y upstream.
    "CONFIG_QCA_CLD_WLAN": "y",
}

# options that must be turned off so the 'choice' for default TCP cong is valid
UNSET = [
    "CONFIG_DEFAULT_CUBIC",
    "CONFIG_DEFAULT_RENO",
]


def set_option(lines, key, value):
    """Set key=value (value None -> '# key is not set'). Returns changed lines."""
    want = f"# {key} is not set" if value is None else f"{key}={value}"
    out = []
    found = False
    for ln in lines:
        if ln == key or ln.startswith(key + "=") or ln == f"# {key} is not set":
            if not found:
                out.append(want)
                found = True
            # drop duplicate occurrences
            continue
        out.append(ln)
    if not found:
        out.append(want)
    return out


def main():
    for p in TARGETS:
        if not p.is_file():
            print(f"[WARN] skip missing {p}", file=sys.stderr)
            continue
        lines = p.read_text(encoding="utf-8", errors="surrogateescape").splitlines()
        before = list(lines)

        for key, val in SET.items():
            lines = set_option(lines, key, val)
        for key in UNSET:
            lines = set_option(lines, key, None)

        if lines != before:
            p.write_text("\n".join(lines) + "\n", encoding="utf-8", errors="surrogateescape")
            print(f"[PATCHED] {p.relative_to(ROOT)}")
        else:
            print(f"[SKIP] {p.relative_to(ROOT)} (already optimized)")


if __name__ == "__main__":
    main()
