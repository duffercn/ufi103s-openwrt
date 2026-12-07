# OpenWrt for QHYL UFI103S (MSM8916)

**Downstream hardware port · OpenWrt 25.12.6 / Linux 6.12.112 · Development candidate**

A community OpenWrt port for the QHYL UFI103S USB 4G dongle, based on [hkfuertes/msm8916-openwrt](https://github.com/hkfuertes/msm8916-openwrt). The goal is a practical cellular router with reliable Wi-Fi, independent USB management and thermal protection.

[中文简介及安装须知](#中文简介) · [Original project documentation](README.upstream.md) · [Firmware pairing discussion](https://github.com/akbar-npj/msm8916-openwrt/issues/184) · [Driver observations](https://github.com/akbar-npj/msm8916-openwrt/issues/185)

## Hardware and features

| Item | Status |
| --- | --- |
| Target | QHYL UFI103S, MSM8916, WCN3620, board compatible `qhyl,ufi103s` |
| LTE and USB management | Verified on one physical unit; ModemManager, CDC NCM and independent LAN management |
| Wi-Fi | Single AP recommended; experimental two APs on the same channel, opt-in |
| Storage | SquashFS with journaled ext4 overlay on the compatible community layout |
| Networking | TUN, optional sing-box and ZeroTier; personal networks are not included |
| Thermal management | TSENS probe handling, CPU frequency limits and independent thermal guard |

The tested unit had 512 MB RAM and 3,909,091,328 bytes of eMMC. Verify the actual board revision and storage size before installing; similar-looking MSM8916 dongles are not interchangeable.

### Changes in this fork

- UFI103S device tree, target configuration and standard utility package.
- BAM-DMUX power-state reconciliation and a bounded qcom_sysmon startup transport readiness fix.
- WCN3620 same-channel dual AP capability, AP multicast guard, BSS handle and beacon template lifecycle changes.
- TSENS probe handling, firmware extraction completeness checks, and protection against assumed partition numbering.
- No automatic whole-disk flashing artifacts for UFI103S. The build produces boot, system and sysupgrade images.

These changes are downstream candidates, not claims that every issue occurs on all boards or on current mainline Linux. Some diagnostics in `stage2/` are optional and are not integrated in the standard build.

## Build from source

Requirements: Linux, Docker with Compose, sufficient disk space and Internet access.

```sh
git clone --branch ufi103s-production https://github.com/duffercn/msm8916-openwrt.git
cd msm8916-openwrt/devenv
OPENWRT_VERSION=v25.12.6 docker compose build builder
docker compose run --rm builder
```

Inside the builder:

```sh
cp /repo/diffconfig_ufi103s .config
make defconfig
make -j"$(nproc)"
```

Output: `bin/targets/msm89xx/msm8916/` in the checkout. Verify the generated checksums and board metadata before use. The tested full build used OpenWrt `64900e756efa667774214f9c6b17c113222e01f7` with the [recorded feed revisions](docs/ufi103s-feeds.buildinfo). The Docker workflow may fetch newer feed revisions unless explicitly pinned.

**This repository currently publishes source, not a field-validated universal ready-to-flash binary release.**

## Installation checklist (new device)

1. Verify the actual hardware. Back up the **same physical device's** complete original eMMC, partition layout, modem, persist and radio calibration data; verify checksums and recovery access before writing anything.
2. Establish the compatible UFI103S Linux boot chain and layout using the matching [UFI103S Debian v2.2.0 reference](https://github.com/maomomo-eth/ufi103s-debian/releases/tag/v2.2.0). Establish independent USB management before migrating to OpenWrt.
3. Prepare a matching OpenWrt boot/rootfs image. Check actual GPT labels and capacity; never assume a partition number or use another board's complete flashing script. Use a journaled overlay and preserve a rollback path.
4. Provision the matching original modem firmware, WLAN firmware and WLAN calibration from that device's backup into its host filesystem. Verify the complete set before starting the radios.
5. After a verified boot, configure the SIM/APN, LAN/DHCP, a single Wi-Fi AP and USB management. Generate independent credentials and ZeroTier identities. Add optional network functionality only after baseline verification.
6. Verify the installed boot/rootfs, loaded driver versions, 4G data, Wi-Fi client DHCP/DNS and Internet access, USB/SSH, temperature protection, restart and cold boot.

**Installation gate:** a full standard build and offline artifact checks passed, but two later attempts to install the freshly rebuilt image did not actually write the partitions. The previously verified same-device system was restored and ran for nearly six hours without a reboot or observed BAM/WCN/coexistence errors. The fresh installation/upgrade method still needs separate validation. Do not treat an image check or successful command exit as proof that an upgrade was written. Do not use the standard build for an unattended upgrade yet.

## Firmware and device identity

The software is organized into three independent layers:

1. **Shared OpenWrt system:** source, device support, drivers and generic tools.
2. **Original device firmware:** the matching MPSS/modem, WCNSS/WLAN and WLAN calibration files supplied from that particular unit's original backup.
3. **Personal configuration:** passwords, network identifiers, SSH and VPN identities, proxy configuration and other device-specific settings.

Only the first layer is published here. The standard image intentionally excludes proprietary stock firmware and radio calibration. Even units of the same model can differ in firmware revisions and device-specific data. Never clone another unit's calibration or identities. In particular, do not mix WLAN firmware/calibration from a community image with an incompatible stock modem firmware.

## Testing and contribution

- Local build and offline artifact validation passed on the pinned source baseline.
- Independent physical-device observations and proposed repair directions are recorded in [#184](https://github.com/akbar-npj/msm8916-openwrt/issues/184) and [#185](https://github.com/akbar-npj/msm8916-openwrt/issues/185).
- A single unit is not evidence of universal hardware compatibility. Please report the actual board revision, software versions and sanitized observations. Do not share private configuration, identities, calibration blobs or whole-device dumps.
- Keep an independent management path available; do not rely only on a VPN tunnel. Do not disable temperature protection.

## 中文简介

这是针对 **QHYL UFI103S（MSM8916 / WCN3620）** 的 OpenWrt 开源移植分支，基于 OpenWrt 25.12.6 和 Linux 6.12.112。主要工作包括基带电源握手、Sysmon 启动时序、无线 AP 管理、温控和固件配套检查。双 AP 是可选实验功能，普通使用推荐单 AP。

**从零安装顺序：** 鉴定设备并独立备份原厂数据 → 建立适配的社区启动基线 → 准备 OpenWrt 并供给同一台原厂设备的正确基带、无线及校准文件 → 配置 4G、Wi-Fi、USB 管理 → 实机验收。

本仓库公开的是通用源码，不包含原厂私有固件、射频校准或个人 Wi-Fi、代理、ZeroTier 配置。同型号另一台设备仍需独立保留原厂数据。当前完整通用构建已通过离线校验，但新版现场安装还没有完成验收，**不要直接无人值守刷机**。已验证的旧组合在一台实机上稳定运行近六小时；继续欢迎其他同型号硬件的验证反馈。

## Credits

Based on [hkfuertes/msm8916-openwrt](https://github.com/hkfuertes/msm8916-openwrt), with thanks to the OpenWrt, OpenStick and MSM8916 community and the [UFI103S Debian project](https://github.com/maomomo-eth/ufi103s-debian). Original attribution, other board documentation and project references remain in [README.upstream.md](README.upstream.md).
