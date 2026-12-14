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
