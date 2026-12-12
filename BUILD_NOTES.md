# Note3 (jason) 内核增强分支说明

基于 `lineage-22.2-4.19`（Linux 4.19，LineageOS sdm660），分支 `mods/enhanced`。
编译方式：GitHub Actions 云端编译（`Actions` → `Build Note3 Kernel` → `Run workflow`）。

## 本分支包含的改动

### 1. BakaSU（KernelSU fork）完整集成 — 已启用
- 最新版 BakaSU 在 4.19 上**只能**用 manual hook（tracepoint hook 仅支持 GKI 5.10+）。
- 按官方文档 `bakasu.org/guide/manual-integrate.html` 注入 4.19 全套 hook：
  - `fs/stat.c`（stat / newfstatat / fstatat64 + 返回值）
  - `fs/exec.c`（`__do_execve_file` pre + post，高通内核入口与上游不同）
  - `fs/open.c`（faccessat）
  - `kernel/reboot.c`（sys_reboot）
  - `kernel/sys.c`（setresuid）
  - `fs/read_write.c`（sys_read）
  - `drivers/input/input.c`（input_event）
- 同时开启 LSM 自动 hook（`AUTO_SETUID/INITRC/INPUT_HOOK`）作为双保险。
- 注入脚本 `scripts/apply_bakasu_hooks.py` 精确字符串匹配、幂等、缺锚点即报错，便于排错。
- SUSFS 保持关闭（见下）。

### 2. BBR 拥塞控制 — 已启用并设为默认
- 这是 4.19 内核自带的 **BBRv1**（`net/ipv4/tcp_bbr.c`，带 1% pacing margin 微调），非 BBRv3。
- 启用 `CONFIG_TCP_CONG_BBR=y`、`CONFIG_DEFAULT_BBR=y`、`CONFIG_DEFAULT_TCP_CONG="bbr"`。
- 配套启用 `fq` / `fq_codel` / `cake` 队列（BBR 需要 fq 做 pacing）。
- 关于 "BakaSU BBR / BBRv3" 的说明见下方"风险与取舍"。

### 3. F2FS — 保持主线并优化
- 当前 `fs/f2fs` 已是**主线 4.19 版本**，并非 "f2fsdev"。仓库中未发现任何 f2fsdev 目录或补丁。
- `CONFIG_F2FS_FS=y` 原本已开启。本分支补充 `F2FS_FS_XATTR`、`F2FS_FS_POSIX_ACL`、
  `F2FS_IOSTAT`、`F2FS_STAT_FS`。
- 如果你实际用的是另一个 f2fsdev 源码/分支，需要提供其仓库地址才能对比替换。

### 4. Remove Susfs — 已完成
- 原仓库源码中**没有** SUSFS 相关代码（无 `susfs` 文件/符号）。
- 最新版 BakaSU 自带 `CONFIG_KSU_SUSFS` 但默认关闭；本分支显式写入
  `# CONFIG_KSU_SUSFS is not set`，确保不会启用。

### 5. 其他优化配置
- `KALLSYMS_ALL=y`（BakaSU manual hook 要求，可免去 SELinux 静态符号去 static 修改）。
- `CRYPTO_USER_API` / `CRYPTO_USER_API_HASH`（userspace 工具常用）。

### 6. Cirno freezer — 本轮跳过
- Cirno 依赖 **cgroup v2 freezer**（内核 5.0+ 引入，App 实际需要 5.10+）。
- 4.19 内核只有 cgroup v1 的 `CONFIG_CGROUP_FREEZER`，没有 cgroup v2 freezer 控制器。
- backport 需要移植整个 cgroup v2 冻结器核心，风险极高且 Cirno 仍可能无法正常工作。
- 结论：本轮不做。若确实需要，建议升级到 5.10+ 内核或使用普通 `CONFIG_CGROUP_FREEZER` 冻结方案。

### 7. CVE 补丁 — 使用 4.19 LTS 基线
- 本内核 `BRANCH=android-4.19-stable`，4.19 系列已于 2024 年 EOL，最终版本 4.19.325
  已合入绝大多数已知 CVE 修复。
- 本分支未叠加未经验证的第三方 CVE patch（避免破坏编译/引入回归）。
- 如需针对特定 CVE 编号逐条核对/补漏，请提供 CVE 列表。

## 风险与取舍（务必阅读）

1. **BBRv3**：`hrimfaxi/tcp_bbr_modules` 的 BBRv3 backport 验证范围是内核 5.4~6.6，
   **4.19 未验证**，且是 out-of-tree 模块。贸然合入大概率编译失败或运行异常。
   因此本分支采用内核自带的、经过验证的 BBRv1 并设为默认。若你坚持要 BBRv3，
   可作为独立模块实验，但不在默认编译链内。

2. **BakaSU manual hook 校验严格**：BakaSU 编译期会检查每个 hook 与符号，
   缺失会导致编译失败。首次编译可能需要 1~2 轮根据 `build.log` 排错——
   失败日志会自动上传为 Artifact（`build-failure-log`）。

3. **工具链**：使用 Proton Clang（sdm660 4.19 社区广泛验证）。如编译报错与工具链相关，
   可在 workflow 输入中切换/更换 clang 源。

## 如何编译

1. 打开本仓库 `Actions` 标签。
2. 选择 `Build Note3 Kernel (BakaSU + BBR + F2FS)`。
3. 点 `Run workflow`，可保持默认（ref=main, device=jason）。
4. 等待完成，在 `Artifacts` 下载：
   - `Note3-kernel-<run>/` 内含 AnyKernel3 刷入包 + 裸 `Image.gz-dtb`。

## 刷入提示

- AnyKernel3 包通过 TWRP/Recovery 刷入，**不替换 ramdisk**，只更新 kernel + dtb，最安全。
- 首次刷入前请备份当前 `boot.img`。
- BakaSU 需要配合 BakaSU/KernelSU 管理器安装 apk 才能管理 root。

## 文件清单

- `.github/workflows/build-kernel.yml` — 云端编译 workflow
- `scripts/build.sh` — 编译与打包主脚本
- `scripts/setup_bakasu.sh` — BakaSU 源码集成
- `scripts/apply_bakasu_hooks.py` — 4.19 manual hook 注入（幂等）
- `scripts/apply_defconfig_mods.py` — defconfig 优化（幂等）
- `arch/arm64/configs/vendor/sdm660*_defconfig` — 已优化的设备配置
- `fs/*.c`, `kernel/*.c`, `drivers/input/input.c` — 已注入的 hook 源码
- `drivers/Makefile`, `drivers/Kconfig` — BakaSU 驱动接线（由 setup 脚本处理）
