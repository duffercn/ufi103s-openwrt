FROM ubuntu:22.04 AS base

LABEL maintainer="OpenWrt Builder"

# Install required dependencies
COPY devenv/dependencies.sh /install_dependencies
RUN chmod +x /install_dependencies && \
    /install_dependencies && \
    rm -rf /install_dependencies

# Create a non-root user with sudo access (no password required)
RUN useradd -m -u 1000 -G sudo builder && \
    echo '%sudo ALL=(ALL) NOPASSWD:ALL' >> /etc/sudoers

USER builder
WORKDIR /home/builder

FROM base AS openwrt

ARG OPENWRT_VERSION=main

# Clone OpenWrt repository
RUN git clone https://git.openwrt.org/openwrt/openwrt.git openwrt && \
    git -C openwrt checkout ${OPENWRT_VERSION}

# Apply mac80211 patches (wcn36xx/ath10k-sdio support)
COPY --chmod=755 apply_patches.sh ./
COPY stage2/450-wcn36xx-experimental-dual-ap.patch stage2/wcn36xx-ap-multicast-filter-fix.patch stage2/wcn36xx-ap-bss-update.patch stage2/wcn36xx-ap-template-refresh.patch stage2/wcn36xx-tx-ack-timeout-production.patch ./stage2/
RUN ./apply_patches.sh openwrt
COPY --chmod=755 apply_feed_patches.sh ./
COPY stage2/modemmanager-990-qmi-wms-list-messages-legacy-tlv.patch stage2/modemmanager-991-bearer-qmi-bind-data-port-no-effect.patch ./stage2/

# Update and install feeds
RUN cd openwrt && \
    ./scripts/feeds update -a && \
    ../apply_feed_patches.sh . && \
    ./scripts/feeds install -a && \
    rm -rf tmp

# Fix LuCI getFeatures crash when odhcpd is present (conditional - may be fixed in release)
RUN LUCI_FILE="openwrt/feeds/luci/modules/luci-base/root/usr/share/rpcd/ucode/luci" && \
    if [ -f "$LUCI_FILE" ] && grep -q 'result\.odhcpd = false;' "$LUCI_FILE"; then \
      sed -i 's/result\.odhcpd = false;/result.odhcpd = {};/' "$LUCI_FILE"; \
    fi

WORKDIR /home/builder/openwrt

CMD ["/bin/bash"]
