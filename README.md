# AItronics CCTV

An Android CCTV client for supported ONVIF cameras and RTSP streams.

## Router device discovery (0.2.29)

The user-started **Scan router devices** action sends ONVIF WS-Discovery and UPnP SSDP requests over the selected Wi-Fi or Ethernet network. It can list cameras and devices that advertise supported UPnP services, such as some routers, TVs, media players, printers, and NAS devices. Results show the local IP address and advertised service type. The scan listens for device replies instead of probing every address in the subnet, so it will not enumerate silent clients.

AItronics only opens a camera setup or stream workflow for supported cameras. Seeing a device on the same router does not grant generic control over it. Phones and laptops may not advertise UPnP, and Android cannot obtain a complete router client list without a router-specific, authorized integration. Use the router's own connected-device page for a complete inventory. Do not enter router or device credentials into an untrusted page.

The scanner stays bound to Wi-Fi/Ethernet, uses a temporary Android multicast lock, validates local IPv4 responses, bounds incoming packets, and does not fetch UPnP LOCATION URLs.

## Build

The feature/v0.2.29-router-devices branch has a GitHub Actions workflow that applies the archived source upgrades, runs Android unit tests, builds a debug APK, and verifies package version, signature, and checksum. The APK is available as a workflow artifact after a successful run.

## Limitations

Generic device control, router administration, and discovery of clients that expose no supported LAN service are not implemented. Camera stream viewing requires a compatible ONVIF/RTSP stream and authorized camera credentials.


## Router dashboard 0.2.30

The Home screen includes a **Router dashboard** for OpenWrt with LuCI and ubus enabled. Connect to the router's trusted HTTPS IPv4 address and enter an account with read access to luci-rpc.getDHCPLeases and getHostHints. The app does not save the password. The router must expose /ubus over HTTPS and its certificate must be trusted by Android.

The dashboard combines DHCP leases, host hints and, when permitted, wireless associations. It displays MAC addresses, available IP addresses, Wi-Fi signal, router model, uptime and WAN status when returned. Search and local labels work on the device. Refresh asks for credentials again. Optional fields may be unavailable with restricted accounts.

A DHCP lease or host hint can remain after a device disconnects. Only Wi-Fi association results indicate a current wireless association. The inventory may omit static or otherwise unseen clients. Router settings can be opened in the router's administration page. This release does not change firewall rules or control arbitrary devices. Other router brands require their own adapters.

The OpenWrt RPC methods follow the upstream rpcd and LuCI implementations at https://github.com/openwrt/rpcd and https://github.com/openwrt/luci. Physical router testing remains necessary.

## Network activity (0.2.31)

On the router dashboard, select **Live network activity**, review the disclosure, and sign in with an authorized OpenWrt/LuCI account over trusted HTTPS. Refresh by selecting the action again. The view reads WAN interface byte counters, currently tracked connections for known clients, and matching DNS queries from the last 500 existing router log entries. Search by device, destination IP or domain.

WAN counters reset when the interface resets and may differ from ISP billing. Connection bytes are bidirectional and cover current flows only. DNS names appear only if dnsmasq query logging is already enabled and the account can read logs. DNS lookups do not prove a page was visited. Encrypted DNS, cached queries, other DNS servers and unavailable accounting limit visibility. HTTPS paths, search terms and message contents are not available. No traffic interception or logging configuration is performed. Router activity is held in memory for the view and refreshed only on request.
