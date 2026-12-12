#!/bin/sh
# BakaSU (KernelSU fork) source integration for non-GKI kernel 4.19.
# Mirrors the official BakaSU kernel/setup.sh, adapted for CI determinism.
# Must be run from the kernel root.
set -eu

KDIR="$(pwd)"
BAKASU_REF="${BAKASU_REF:-main}"

echo "[+] Setting up BakaSU (ref: ${BAKASU_REF})..."

# 1. Fetch BakaSU source (shallow) into KernelSU/
if [ ! -d "$KDIR/KernelSU/.git" ]; then
    rm -rf "$KDIR/KernelSU"
    git clone --depth 1 --branch "$BAKASU_REF" https://github.com/Baka-SU/BakaSU.git "$KDIR/KernelSU"
fi

# 2. Symlink BakaSU kernel driver into drivers/kernelsu
cd "$KDIR/drivers"
ln -sfn "$(realpath --relative-to="$KDIR/drivers" "$KDIR/KernelSU/kernel")" kernelsu

# 3. Wire into drivers/Makefile (idempotent)
grep -q 'obj-$(CONFIG_KSU) += kernelsu/' Makefile || \
    printf '\nobj-$(CONFIG_KSU) += kernelsu/\n' >> Makefile

# 4. Wire into drivers/Kconfig (idempotent)
grep -q 'source "drivers/kernelsu/Kconfig"' Kconfig || \
    sed -i '/endmenu/i\source "drivers/kernelsu/Kconfig"' Kconfig

# 5. Apply manual hooks (Python script, exact-match, idempotent)
cd "$KDIR"
python3 scripts/apply_bakasu_hooks.py .

echo "[+] BakaSU source + manual hooks integrated."
