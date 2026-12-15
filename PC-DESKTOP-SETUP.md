# PC desktop setup

The AItronics PC desktop view opens a user-configured HTTPS Apache Guacamole gateway. It does not implement RDP directly or turn an IP address into a desktop service. Android 9 or later is required for the isolated WebView.

1. On Windows Pro or another supported host, enable Remote Desktop in Settings > System > Remote Desktop. Use a password-protected account authorized for Remote Desktop. Windows Home cannot host Microsoft Remote Desktop.
2. Install and configure Apache Guacamole on a trusted server reachable by the phone and able to reach the PC. Follow https://guacamole.apache.org/doc/gug/guacamole-docker.html and configure authentication. Keep guacd private.
3. Create an RDP connection in Guacamole to the PC, for example 192.168.1.101 on port 3389. Restrict access to authorized users. Configure a trusted HTTPS reverse proxy with WebSocket support as described at https://guacamole.apache.org/doc/gug/reverse-proxy.html. The certificate must match the gateway hostname and be trusted by Android.
4. Connect the phone to the trusted network. In AItronics select PC desktop, enter the gateway HTTPS URL (for example https://gateway.example/guacamole/), sign in and choose the PC connection.
5. Sign out of Guacamole when finished, then tap Disconnect. Do not expose RDP or guacd directly to the internet.

The gateway is a separate dependency. A 404 from http://192.168.1.101:8080/ indicates that the responding server has no resource at that path. It does not establish an RDP session. This integration has URL policy tests and an Android build check. Real gateway, keyboard, touch and PC connectivity require device testing.
