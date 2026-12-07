# UFI103S 随身 Wi-Fi 的 OpenWrt 移植

**QHYL UFI103S · MSM8916 / WCN3620 · OpenWrt 25.12.6 / Linux 6.12.112 · 开发候选版**

[English README](readme.md) · [原项目文档](README.upstream.md) · [固件配套讨论](https://github.com/akbar-npj/msm8916-openwrt/issues/184) · [驱动问题讨论](https://github.com/akbar-npj/msm8916-openwrt/issues/185)

本项目基于 [hkfuertes/msm8916-openwrt](https://github.com/hkfuertes/msm8916-openwrt)，为 UFI103S USB 4G 随身 Wi-Fi 提供 OpenWrt 支持。目标是在保留独立 USB 管理和温度保护的前提下，提升基带、无线网络和系统运行的可靠性。

## 我们改进了什么？

原项目提供了 MSM8916 的基础支持。本分支新增 UFI103S 板级支持，并针对实际使用中发现的问题进行了修复。

| 方面 | 原问题 | 本项目的改进 |
| --- | --- | --- |
| 板级支持 | 原始构建未提供 UFI103S 目标 | 新增设备树、内核配置及 `diffconfig_ufi103s` |
| 基带稳定性 | 基带 ACK 或 PC 电平实际改变但中断未被观察到，可能造成运行时电源管理失败 | [BAM-DMUX 修复](msm89xx/patches/820-bam-dmux-confirmed-pm-recovery.patch)：确认真实硬件状态后恢复握手，保留正常省电机制 |
| 基带启动 | Sysmon 初始事件重放时通信通道可能尚未就绪 | [有限等待修复](msm89xx/patches/821-sysmon-ufi103s-event-transport-ready.patch)：等待真实传输，不伪造 ACK |
| 无线稳定性 | 原驱动未开放 WCN3620 同时双 AP；AP 更新可能重复发送不合适的固件命令 | 同信道双 AP 可选支持、过滤无效多播命令、保留 BSS 句柄、优化 Beacon 模板刷新 |
| 温度保护 | TSENS 探测失败时 CPU 温控可能无法正常获取温度 | [TSENS 探测修复](msm89xx/patches/810-thermal-qcom-tsens-deferred-probe-diagnostics.patch)、CPU 频率限制和独立热保护 |
| 固件供给 | 按错误分区编号提取或文件不完整，可能形成不匹配的固件组合 | [固件提取防护](packages/msm-firmware-dumper/)：按真实分区标签、校验完整性，只使用同机正确的基带/无线/校准配套 |
| 存储与安装 | 猜测 overlay 分区并自动格式化不适用于不同 GPT 布局 | 有 journal 的 ext4 overlay；禁止无人值守猜测分区格式化，取消 UFI103S 未验证的整盘刷机器产物 |
| 实用功能 | 需要终端管理和灵活组网 | 状态页、自动 APN 选择、IPv4 策略路由/TUN、可选 Sing-box 和 ZeroTier |

以上为下游修复及功能扩展，不能推定所有其他 MSM8916 设备均存在同样缺陷。双 AP 仍为实验能力，默认推荐单 AP。BAM-DMUX 应与已有上游工作协调后再提交 PR。

## 硬件与功能

| 项目 | 说明 |
| --- | --- |
| 平台 | QHYL UFI103S，MSM8916，WCN3620，设备树 `qhyl,ufi103s` |
| LTE、管理 | ModemManager、CDC NCM USB 管理和独立 LAN |
| 无线 | 2.4GHz 单 AP，可选同信道双 AP |
| 文件系统 | SquashFS 只读根与带 journal 的 ext4 可写层 |
| 网络扩展 | 可选 Sing-box、ZeroTier，不包含个人配置 |
| 温控 | TSENS、CPU 频率限制、独立热保护 |

实测设备为 512MB RAM、eMMC 3,909,091,328 字节。安装前核对实际板型和容量，不能仅凭外壳判断为相同硬件。

## 从源码构建

Linux 主机安装 Docker 和 Compose，准备足够磁盘空间及网络：

```sh
git clone --branch ufi103s-production https://github.com/duffercn/msm8916-openwrt.git
cd msm8916-openwrt/devenv
OPENWRT_VERSION=v25.12.6 docker compose build builder
docker compose run --rm builder
```

进入编译容器后：

```sh
cp /repo/diffconfig_ufi103s .config
make defconfig
make -j"$(nproc)"
```

产物位于源码目录的 `bin/targets/msm89xx/msm8916/`。构建前后确认板型、文件校验和版本。已通过完整构建的 OpenWrt 提交为 `64900e756efa667774214f9c6b17c113222e01f7`，对应 [feed 版本记录](docs/ufi103s-feeds.buildinfo)；Docker 默认流程可能拉取更新 feed，如需严格复现应固定版本。

**目前仓库公开的是可构建源码，不是已经通过完整新机验收的通用一键刷机二进制。**

## 新设备安装顺序

1. 核对实际硬件。独立备份该设备原厂 eMMC 整盘、GPT、modem、persist 和射频校准数据，并校验备份。
2. 参照同型号 [UFI103S Debian v2.2.0](https://github.com/maomomo-eth/ufi103s-debian/releases/tag/v2.2.0) 建立兼容的 Linux 启动链和分区布局，确认独立 USB 管理通道。
3. 准备匹配的 OpenWrt boot/rootfs 和带 journal 的 ext4 overlay。按实际 GPT 标签及容量核对目标分区，保留回滚材料，不直接套用其它机型的整盘刷机工具。
4. 从**同一台设备的原厂备份**提取完整匹配的基带、无线固件及 WLAN 校准文件，供给目标主机文件系统并逐件校验。
5. 成功启动后配置 SIM/APN、LAN/DHCP、单 AP、USB 管理。生成独立账户、密码和网络身份，基础验收后再添加其他网络扩展。
6. 验证实际 boot/rootfs、驱动版本、4G、手机 Wi-Fi DHCP/DNS/上网、USB/SSH、温控，以及重启和冷启动。

**安装限制：** 通用源码完整构建与离线校验已通过，多项核心修复已在实物设备验证；最新完整重装/升级流程尚未通过实机验收。不可把校验通过或命令退出成功当作分区实际写入成功，暂不建议无人值守升级。

## 为什么需要同机原厂备份？

本项目分成三层：

1. **通用 OpenWrt 系统：** 源码、设备支持、驱动与通用工具。
2. **原厂硬件固件：** 基于本台设备原厂备份的 MPSS 基带、WCNSS 无线及 WLAN 校准文件。
3. **个人配置：** Wi-Fi 密码、SSH/ZeroTier 身份、代理配置和其他用户数据。

本仓库仅公开第一层。同型号可能存在固件版本差异，校准与身份数据也可能各异。不要复制其他设备的校准或身份，更不要混用不匹配的社区无线固件和原厂基带。

## 验证与参与

- 源码已完成完整构建和离线产物检查，多项修复已有单台真实设备的证据。
- 相关硬件观察及上游讨论见 [#184 固件提取与配套](https://github.com/akbar-npj/msm8916-openwrt/issues/184)、[#185 BAM-DMUX 和 Sysmon](https://github.com/akbar-npj/msm8916-openwrt/issues/185)。
- 欢迎提供板号、系统版本、去标识化故障日志和实际验证结果。不要上传个人配置、设备身份、射频校准或整盘备份。
- 保留独立于 VPN 的管理通道，不关闭热保护。

## 致谢

本项目基于 [hkfuertes/msm8916-openwrt](https://github.com/hkfuertes/msm8916-openwrt)，感谢 OpenWrt、OpenStick、MSM8916 及 [UFI103S Debian 项目](https://github.com/maomomo-eth/ufi103s-debian) 的贡献。原始项目致谢和其他板型文档保存在 [README.upstream.md](README.upstream.md)。
