# OpenWrt for QHYL UFI103S (MSM8916)

**Downstream hardware port · OpenWrt 25.12.6 / Linux 6.12.112 · Development candidate**

A community OpenWrt port for the QHYL UFI103S USB 4G dongle, based on [hkfuertes/msm8916-openwrt](https://github.com/hkfuertes/msm8916-openwrt). The goal is a practical cellular router with reliable Wi-Fi, independent USB management and thermal protection.

[简体中文](README.zh-CN.md) · [Original project documentation](README.upstream.md) · [Firmware pairing discussion](https://github.com/akbar-npj/msm8916-openwrt/issues/184) · [Driver observations](https://github.com/akbar-npj/msm8916-openwrt/issues/185)

## What this fork improves

The original MSM8916 port provides the foundation. This branch adds UFI103S support and addresses concrete problems discovered during real hardware use.

| Area | Problem addressed | Improvement in this fork |
| --- | --- | --- |
| UFI103S board support | The original build does not target this board | Board device tree, kernel configuration and `diffconfig_ufi103s` |
| LTE stability | Runtime PM can fail when the modem's ACK or power-control state changes without a corresponding observed interrupt | [BAM-DMUX recovery](msm89xx/patches/820-bam-dmux-confirmed-pm-recovery.patch) reconciles confirmed hardware state while preserving normal autosuspend |
| Modem startup | Initial sysmon event replay can happen before the transport is ready | [Bounded transport readiness wait](msm89xx/patches/821-sysmon-ufi103s-event-transport-ready.patch), without accepting false acknowledgements |
| Wi-Fi | The original driver does not expose two concurrent APs on WCN3620; AP updates can repeat inappropriate firmware commands | Optional same-channel dual AP support, multicast command guard, BSS handle preservation and beacon-template-only refresh |
| Thermal protection | TSENS initialization can fail, leaving CPU temperature unavailable to thermal policy | [TSENS probe handling](msm89xx/patches/810-thermal-qcom-tsens-deferred-probe-diagnostics.patch), CPU frequency limits and an independent thermal guard |
| Firmware provisioning | A wrong partition assumption or incomplete dump can leave a mixed or invalid firmware set | [Firmware extraction checks](packages/msm-firmware-dumper/) and matching same-device modem/WLAN/calibration requirements; no successful marker for incomplete extraction |
| Storage and installation | Guessed overlay partition formatting is unsafe on different layouts | Journaled ext4 overlay, no unattended formatting of guessed partitions, and no UFI103S whole-disk flasher artifacts |
| User-facing tools | A router needs local monitoring and practical network setup | Status page, automatic APN selection, IPv4 policy routing/TUN, optional sing-box and ZeroTier |

These are downstream changes, not claims that every defect affects every MSM8916 board. Dual AP is experimental; single AP is recommended by default. The existing upstream BAM-DMUX work must be reviewed before submitting a competing patch.

## Hardware and features

| Item | Details |
| --- | --- |
| Target | QHYL UFI103S, MSM8916, WCN3620, board compatible `qhyl,ufi103s` |
| LTE / management | ModemManager, CDC NCM and independent LAN management |
| Wi-Fi | 2.4 GHz, single AP or optional two APs on the same channel |
| Storage | SquashFS with journaled ext4 overlay on the compatible community layout |
| Networking | Optional sing-box and ZeroTier; personal networks are not included |
| Thermal management | TSENS, CPU frequency limits and independent thermal guard |

The tested unit had 512 MB RAM and 3,909,091,328 bytes of eMMC. Verify the actual board revision and storage size before installing; similar-looking dongles are not interchangeable.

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

**Installation gate:** the updated standard source builds successfully and passes offline artifact checks; several stability changes were verified on physical hardware. The latest complete fresh-install/upgrade path has not passed hardware acceptance. Do not treat an image check or command exit as proof that an upgrade was written, or use the standard build for an unattended upgrade yet.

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

## Credits

Based on [hkfuertes/msm8916-openwrt](https://github.com/hkfuertes/msm8916-openwrt), with thanks to the OpenWrt, OpenStick and MSM8916 community and the [UFI103S Debian project](https://github.com/maomomo-eth/ufi103s-debian). Original attribution, other board documentation and project references remain in [README.upstream.md](README.upstream.md).
