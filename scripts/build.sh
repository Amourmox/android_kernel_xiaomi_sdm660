#!/bin/bash
# Cloud build driver for LineageOS 4.19 sdm660 (xiaomi jason / Note 3).
# Designed to run inside GitHub Actions with full source checkout.
# Produces: AnyKernel3 flashable zip + bare Image.gz-dtb
set -euo pipefail

KDIR="$(pwd)"
OUT="$KDIR/out"
JOBS="${JOBS:-$(nproc)}"
CLANG_DIR="$KDIR/clang"
AK3_DIR="$KDIR/AnyKernel3"
DEVICE="${DEVICE:-jason}"

echo "=============================================="
echo " Kernel build: sdm660 / $DEVICE (4.19)"
echo " Jobs: $JOBS  Clang: $CLANG_DIR"
echo "=============================================="

# ---------------------------------------------------------------------------
# 1. Toolchain (Proton Clang - proven stable for sdm660 4.19)
# ---------------------------------------------------------------------------
if [ ! -d "$CLANG_DIR/bin" ]; then
    echo "[+] Cloning Proton Clang..."
    git clone --depth=1 https://github.com/kdrag0n/proton-clang.git "$CLANG_DIR"
fi
export PATH="$CLANG_DIR/bin:$PATH"
export CLANG_TRIPLE=aarch64-linux-gnu-

# ---------------------------------------------------------------------------
# 2. Merge defconfig: base + sdm660 common + device config
# ---------------------------------------------------------------------------
BASE="$KDIR/arch/arm64/configs/vendor/sdm660_defconfig"
COMMON="$KDIR/arch/arm64/configs/vendor/xiaomi/sdm660.config"
DEVCFG="$KDIR/arch/arm64/configs/vendor/xiaomi/${DEVICE}.config"
MERGED="$KDIR/arch/arm64/configs/vendor/${DEVICE}_mod_defconfig"

echo "[+] Merging defconfigs -> ${DEVICE}_mod_defconfig"
cat "$BASE" > "$MERGED"
[ -f "$COMMON" ] && cat "$COMMON" >> "$MERGED"
[ -f "$DEVCFG" ] && cat "$DEVCFG" >> "$MERGED"

# ---------------------------------------------------------------------------
# 3. Apply our optimizations (BBR / KSU / f2fs / perf) to the merged config
#    (run against the whole configs dir so it also updates the base configs)
# ---------------------------------------------------------------------------
echo "[+] Applying defconfig optimizations..."
python3 "$KDIR/scripts/apply_defconfig_mods.py" "$KDIR"

# Re-merge because the optimization script updated the BASE config too
cat "$BASE" > "$MERGED"
[ -f "$COMMON" ] && cat "$COMMON" >> "$MERGED"
[ -f "$DEVCFG" ] && cat "$DEVCFG" >> "$MERGED"

# ---------------------------------------------------------------------------
# 4. BakaSU integration (source + manual hooks)
# ---------------------------------------------------------------------------
echo "[+] Integrating BakaSU..."
sh "$KDIR/scripts/setup_bakasu.sh"

# Fix a pre-existing build break in this Qualcomm 4.19 tree: compiler.h
# defines WRITE_ONCE as a statement macro, but lib/fault-inject.c uses it
# in an expression -> clang "expected expression". Apply macro-safe rewrite.
echo "[+] Applying fault-inject.c compatibility fix..."
python3 "$KDIR/scripts/fix_fault_inject.py" "$KDIR"

# This tree declares Qualcomm vendor hooks (memory.h, syscall_check.h) but never
# instantiates their tracepoints -> link fails with __tracepoint_android_vh_* undefined.
# Instantiate every hook header in its own TU to avoid the whole class at once.
echo "[+] Instantiating Qualcomm vendor-hook tracepoints..."
python3 "$KDIR/scripts/fix_vendor_hooks.py" "$KDIR"

# ---------------------------------------------------------------------------
# 5. Build
# ---------------------------------------------------------------------------
echo "[+] make defconfig"
# Config lives under configs/vendor/ -> target must carry the vendor/ prefix,
# otherwise kconfig searches configs/ root and fails with "No such file".
make -C "$KDIR" O="$OUT" ARCH=arm64 "vendor/${DEVICE}_mod_defconfig" \
    CC=clang CROSS_COMPILE=aarch64-linux-gnu- CROSS_COMPILE_ARM32=arm-linux-gnueabi-

# Ensure our options survived olddefconfig merging (guards against choice conflicts)
echo "[+] Verifying final .config options"
for opt in CONFIG_KSU=y CONFIG_KSU_MANUAL_HOOK=y CONFIG_TCP_CONG_BBR=y \
           CONFIG_DEFAULT_TCP_CONG=\"bbr\" CONFIG_F2FS_FS=y; do
    grep -q "$opt" "$OUT/.config" && echo "  OK  $opt" || echo "  WARN missing: $opt"
done

echo "[+] Building kernel (jobs=$JOBS)"
make -C "$KDIR" O="$OUT" ARCH=arm64 -j"$JOBS" \
    CC=clang CLANG_TRIPLE=aarch64-linux-gnu- \
    CROSS_COMPILE=aarch64-linux-gnu- \
    CROSS_COMPILE_ARM32=arm-linux-gnueabi-

KIMAGE="$OUT/arch/arm64/boot/Image.gz-dtb"
[ ! -f "$KIMAGE" ] && KIMAGE="$OUT/arch/arm64/boot/Image.gz"
[ ! -f "$KIMAGE" ] && { echo "[ERROR] no kernel image produced"; exit 1; }
echo "[+] Kernel image: $KIMAGE ($(du -h "$KIMAGE" | cut -f1))"

# ---------------------------------------------------------------------------
# 6. AnyKernel3 packaging
# ---------------------------------------------------------------------------
echo "[+] Packaging AnyKernel3..."
if [ ! -d "$AK3_DIR/.git" ]; then
    git clone --depth=1 https://github.com/osm0sis/AnyKernel3.git "$AK3_DIR"
fi
cp "$KIMAGE" "$AK3_DIR/"
# Generate a jason-safe anykernel.sh matching CURRENT osm0sis/AnyKernel3 master.
# Two things that broke flashing before:
#   1) modern AK3 reads UPPERCASE boot vars (BLOCK/IS_SLOT_DEVICE/...), not lowercase;
#   2) device/property keys must live inside the properties() { '...'; } block.
# BLOCK=boot lets AK3 auto-probe every by-name path instead of hardcoding one.
cat > "$AK3_DIR/anykernel.sh" <<'AK3EOF'
#!/sbin/sh
### AnyKernel3 Ramdisk Mod Script ###

### AnyKernel setup ###
properties() { '
kernel.string=Note3 Enhanced Kernel by WorkBuddy
do.devicecheck=0
do.modules=0
do.systemless=1
do.cleanup=1
do.cleanuponabort=0
device.name1=jason
device.name2=Note3
supported.versions=
supported.patchlevels=
'; }

### AnyKernel install ###
BLOCK=boot;
IS_SLOT_DEVICE=0;
RAMDISK_COMPRESSION=auto;
PATCH_VBMETA_FLAG=auto;

. tools/ak3-core.sh;

ui_print("=================================");
ui_print(" Note3 (jason) - Enhanced Kernel");
ui_print(" 4.19 + BakaSU + BBR + F2FS");
ui_print("=================================");

dump_boot;
write_boot;
## end boot install
AK3EOF

ZIPNAME="ak3-Note3-jason-BakaSU-BBR-F2FS-$(date +%Y%m%d-%H%M).zip"
( cd "$AK3_DIR" && zip -r9 "$KDIR/$ZIPNAME" . -x '*.git*' >/dev/null )

echo ""
echo "=============================================="
echo " BUILD COMPLETE"
echo " AnyKernel3 zip : $KDIR/$ZIPNAME"
echo " Bare kernel    : $KIMAGE"
echo "=============================================="
# Export for workflow consumption
echo "AK3_ZIP=$ZIPNAME" >> "$GITHUB_ENV" 2>/dev/null || true
