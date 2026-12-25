include $(TOPDIR)/rules.mk

PKG_NAME:=ufi103s-ims-sms
PKG_VERSION:=1.0
PKG_RELEASE:=5
PKG_LICENSE:=GPL-2.0-only GPL-2.0-or-later

include $(INCLUDE_DIR)/package.mk

define Package/ufi103s-ims-sms
  SECTION:=utils
  CATEGORY:=Utilities
  TITLE:=UFI103S SMS over IMS (hybrid IMS DCM, EFS sandbox setup, SMS inbox)
  DEPENDS:=+libqmi +glib2 +qmi-utils +modemmanager +ucode +ucode-mod-fs +rmtfs +ufi103s-tools
endef

define Package/ufi103s-ims-sms/description
 SMS over IMS for the QHYL UFI103S (baseband UFI103_CT 20220801).
 Nothing is active until `ims-sms-setup enable` is run on the device:
 it copies the device's own EFS partitions, adds the IMS settings to the
 copy (served by rmtfs), and verifies IMS registration. The real EFS
 partitions are only read. `ims-sms-setup disable` reverts.
 Includes imsdcm-lite (QMI service 770), qmi-raw, diag-sip and a read/delete
 SMS inbox on the status page (LAN only).
endef

TARGET_CFLAGS += -Wall -Wextra

define Build/Prepare
	mkdir -p $(PKG_BUILD_DIR)
	$(CP) ./src/* $(PKG_BUILD_DIR)/
endef

define Build/Compile
	$(TARGET_CC) $(TARGET_CPPFLAGS) $(TARGET_CFLAGS) -o $(PKG_BUILD_DIR)/imsdcm-lite $(PKG_BUILD_DIR)/imsdcm-lite.c $(TARGET_LDFLAGS)
	$(TARGET_CC) $(TARGET_CPPFLAGS) $(TARGET_CFLAGS) -o $(PKG_BUILD_DIR)/diag-sip $(PKG_BUILD_DIR)/diag-sip.c $(TARGET_LDFLAGS)
	$(TARGET_CC) $(TARGET_CPPFLAGS) $(TARGET_CFLAGS) -Wno-deprecated-declarations \
		-I$(STAGING_DIR)/usr/include/libqmi-glib -I$(STAGING_DIR)/usr/include/libqrtr-glib \
		-I$(STAGING_DIR)/usr/include/glib-2.0 -I$(STAGING_DIR)/usr/lib/glib-2.0/include \
		-o $(PKG_BUILD_DIR)/qmi-raw $(PKG_BUILD_DIR)/qmi-raw.c \
		$(TARGET_LDFLAGS) -lqmi-glib -lgio-2.0 -lgobject-2.0 -lglib-2.0
endef

define Package/ufi103s-ims-sms/conffiles
/etc/ims-sms/
endef

define Package/ufi103s-ims-sms/install
	$(CP) ./files/* $(1)/
	$(INSTALL_DIR) $(1)/usr/sbin $(1)/usr/libexec/ims-sms
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/imsdcm-lite $(1)/usr/sbin/
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/diag-sip $(1)/usr/sbin/ims-diag-sip
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/qmi-raw $(1)/usr/libexec/ims-sms/
	chmod 755 $(1)/usr/sbin/ims-sms-setup $(1)/usr/libexec/ims-sms/ims-pdn $(1)/usr/libexec/ims-sms/ims-profile-flags \
		$(1)/usr/libexec/ims-sms/ims-flags-keeper $(1)/usr/libexec/ims-sms/ims-reg-watch $(1)/usr/libexec/ims-sms/ims-watch $(1)/etc/init.d/ims-dcm-lite $(1)/etc/init.d/ims-sms-setup $(1)/www-status/cgi-bin/sms
endef

$(eval $(call BuildPackage,ufi103s-ims-sms))
