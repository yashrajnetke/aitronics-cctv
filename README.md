# AItronics CCTV

Independent Android client for locally connected CCTV cameras and a router-device discovery screen.

## Current source

The buildable Android project is in [AItronics-v0.2.29-source.zip](AItronics-v0.2.29-source.zip). It is Kotlin/Android, package `com.aitronics.cctv`, min API 26, target API 35. GitHub Actions compiles, runs JVM unit tests and uploads a debug APK when this source archive changes.

## Router scan

**Scan router devices** runs ONVIF WS-Discovery and UPnP SSDP on the phone's current Wi-Fi or Ethernet network. It can list cameras and some routers, TVs/media players, printers and NAS/media servers that advertise those services. The results appear in the app. ONVIF cameras can be added to the existing RTSP viewer; UPnP-only devices are identified but are not remotely controlled by this CCTV app.

This scan is not the router's complete DHCP client list. Devices that do not advertise ONVIF/UPnP are not visible. A phone or computer must run a compatible companion agent or expose an authorized API before AITRONICS can control it. Router membership by itself does not provide application-level access.

## Existing camera functions

- Local RTSP camera profiles, one live stream at a time.
- Temporary username/password entry for an RTSP session; credentials are not saved.
- User-controlled snapshots, full-screen video, mute and stream stop.
- Separate PoE camera web-interface flow that keeps the device's authentication and TLS page intact.

Camera models and codecs vary. Hardware compatibility and router discovery require physical-device testing.
