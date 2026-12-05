include $(TOPDIR)/rules.mk

PKG_NAME:=ufi103s-tools
PKG_VERSION:=1.0
PKG_RELEASE:=1
PKG_LICENSE:=GPL-2.0-only

include $(INCLUDE_DIR)/package.mk

define Package/ufi103s-tools
  SECTION:=utils
  CATEGORY:=Utilities
  TITLE:=UFI103S thermal guard, read-only status page and auto APN
  DEPENDS:=+uhttpd +iw +jsonfilter +modemmanager
  PKGARCH:=all
endef

define Package/ufi103s-tools/description
 Generic tools for the QHYL UFI-103S dongle, no personal configuration:
 - dongle-thermal-guard: PM8916 >=100C requests poweroff
 - router-status: read-only status page on port 8088
 - auto APN: network.<iface>.apn=auto picks ctnet/3gnet/cmnet by SIM
endef

define Build/Compile
endef

define Package/ufi103s-tools/install
	$(CP) ./files/* $(1)/
	chmod 755 $(1)/usr/sbin/* $(1)/etc/init.d/* $(1)/etc/uci-defaults/* $(1)/www-status/cgi-bin/status
endef

$(eval $(call BuildPackage,ufi103s-tools))
