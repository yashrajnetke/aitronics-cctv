from pathlib import Path
import sys

root = Path(sys.argv[1])
src = root / "app/src/main/java/com/aitronics/cctv"
tests = root / "app/src/test/java/com/aitronics/cctv"

(src / "LanDiscovery.kt").write_text(r'''package com.aitronics.cctv

import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.net.SocketTimeoutException
import java.util.UUID
import javax.xml.parsers.DocumentBuilderFactory
import java.io.ByteArrayInputStream

/** User-triggered ONVIF camera and UPnP service discovery on the selected LAN. */
object LanDiscovery {
    data class Device(
        val ip: String,
        val name: String,
        val service: String? = null,
        val types: List<String> = listOf("ONVIF camera")
    )

    fun parse(bytes: ByteArray, sender: String): Device? {
        if (!CameraAddress.isPrivateIpv4(sender) || bytes.size > 32768) return null
        return runCatching {
            val xml = bytes.toString(Charsets.UTF_8)
            require(!xml.contains("<!DOCTYPE", true) && !xml.contains("<!ENTITY", true))
            val factory = DocumentBuilderFactory.newInstance().apply {
                isNamespaceAware = true
                setFeature("http://xml.org/sax/features/external-general-entities", false)
                setFeature("http://xml.org/sax/features/external-parameter-entities", false)
                setExpandEntityReferences(false)
            }
            val doc = factory.newDocumentBuilder().parse(ByteArrayInputStream(xml.toByteArray(Charsets.UTF_8)))
            val matches = doc.getElementsByTagNameNS("http://schemas.xmlsoap.org/ws/2005/04/discovery", "ProbeMatch")
            if (matches.length == 0) return null
            val match = matches.item(0) as org.w3c.dom.Element
            val scopes = match.getElementsByTagNameNS("*", "Scopes").item(0)?.textContent.orEmpty()
            val raw = scopes.split(Regex("\\s+")).firstOrNull { it.startsWith("onvif://www.onvif.org/name/") }?.substringAfter("/name/")
            val name = raw?.let { runCatching { java.net.URLDecoder.decode(it, "UTF-8") }.getOrNull() }
                ?.filterNot { it.isISOControl() }?.take(70)?.takeIf { it.isNotBlank() } ?: "ONVIF camera"
            val service = match.getElementsByTagNameNS("*", "XAddrs").item(0)?.textContent.orEmpty()
                .split(Regex("\\s+")).firstOrNull { OnvifMedia.validEndpoint(it, sender) }
            Device(sender, name, service)
        }.getOrNull()
    }

    /** Parse a bounded SSDP response. LOCATION is intentionally never fetched. */
    fun parseSsdp(response: String, sender: String): Device? {
        if (!CameraAddress.isPrivateIpv4(sender) || response.length > 8192) return null
        val lines = response.lineSequence().take(40).toList()
        val status = lines.firstOrNull()?.trim() ?: return null
        if (!status.startsWith("HTTP/1.") || !status.contains(" 200 ")) return null
        val headers = lines.drop(1).mapNotNull { line ->
            val split = line.indexOf(':')
            if (split <= 0) null else line.substring(0, split).trim().lowercase() to line.substring(split + 1).trim()
        }.toMap()
        val service = (headers["st"] ?: headers["nt"] ?: return null).take(220).lowercase()
        val kind = when {
            "internetgatewaydevice" in service -> "Router"
            "mediarenderer" in service -> "TV / media player"
            "mediaserver" in service -> "Media server / NAS"
            "printer" in service -> "Printer"
            "upnp:rootdevice" in service || "urn:schemas-upnp-org:" in service -> "UPnP device"
            else -> return null
        }
        return Device(sender, kind, types = listOf(kind))
    }

    /** The caller supplies a socket binder so discovery stays on Wi-Fi/Ethernet. */
    fun discover(timeoutMs: Int = 3500, bindSocket: (DatagramSocket) -> Unit = {}): List<Device> {
        require(timeoutMs in 1000..8000)
        val results = linkedMapOf<String, Device>()
        runCatching { discoverOnvif(timeoutMs, bindSocket) }.getOrDefault(emptyList()).forEach { results[it.ip] = it }
        runCatching { discoverSsdp(timeoutMs, bindSocket) }.getOrDefault(emptyList()).forEach { device ->
            val old = results[device.ip]
            results[device.ip] = if (old == null) device else old.copy(types = (old.types + device.types).distinct())
        }
        return results.values.toList()
    }

    private fun discoverOnvif(timeoutMs: Int, bindSocket: (DatagramSocket) -> Unit): List<Device> {
        val message = """<?xml version="1.0" encoding="UTF-8"?>
            <s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" xmlns:a="http://schemas.xmlsoap.org/ws/2004/08/addressing" xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery" xmlns:dn="http://www.onvif.org/ver10/network/wsdl"><s:Header><a:MessageID>urn:uuid:${UUID.randomUUID()}</a:MessageID><a:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</a:To><a:Action>http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</a:Action></s:Header><s:Body><d:Probe><d:Types>dn:NetworkVideoTransmitter</d:Types></d:Probe></s:Body></s:Envelope>""".trimIndent().toByteArray()
        val results = linkedMapOf<String, Device>()
        DatagramSocket().use { socket ->
            bindSocket(socket)
            socket.send(DatagramPacket(message, message.size, InetAddress.getByName("239.255.255.250"), 3702))
            receiveUntil(socket, timeoutMs, 32768, 100) { buffer, packet ->
                parse(buffer.copyOf(packet.length), packet.address.hostAddress ?: "")?.let { results[it.ip] = it }
            }
        }
        return results.values.toList()
    }

    private fun discoverSsdp(timeoutMs: Int, bindSocket: (DatagramSocket) -> Unit): List<Device> {
        val query = listOf("M-SEARCH * HTTP/1.1", "HOST: 239.255.255.250:1900", "MAN: \"ssdp:discover\"", "MX: 2", "ST: ssdp:all", "", "")
            .joinToString("\r\n").toByteArray(Charsets.US_ASCII)
        val results = linkedMapOf<String, Device>()
        DatagramSocket().use { socket ->
            bindSocket(socket)
            socket.send(DatagramPacket(query, query.size, InetAddress.getByName("239.255.255.250"), 1900))
            receiveUntil(socket, timeoutMs, 8192, 150) { buffer, packet ->
                val ip = packet.address.hostAddress ?: return@receiveUntil
                parseSsdp(String(buffer, 0, packet.length, Charsets.ISO_8859_1), ip)?.let { device ->
                    val old = results[ip]
                    results[ip] = if (old == null) device else old.copy(types = (old.types + device.types).distinct())
                }
            }
        }
        return results.values.toList()
    }

    private inline fun receiveUntil(
        socket: DatagramSocket,
        timeoutMs: Int,
        bufferSize: Int,
        maxReplies: Int,
        consume: (ByteArray, DatagramPacket) -> Unit
    ) {
        val deadline = System.nanoTime() + timeoutMs * 1_000_000L
        var replies = 0
        while (replies++ < maxReplies) {
            val remaining = (deadline - System.nanoTime()) / 1_000_000L
            if (remaining <= 0) break
            socket.soTimeout = remaining.toInt().coerceAtLeast(1)
            val buffer = ByteArray(bufferSize)
            val packet = DatagramPacket(buffer, buffer.size)
            try { socket.receive(packet) } catch (_: SocketTimeoutException) { break }
            consume(buffer, packet)
        }
    }
}
''', encoding="utf-8")

manifest = root / "app/src/main/AndroidManifest.xml"
text = manifest.read_text()
for permission in (
    '    <uses-permission android:name="android.permission.ACCESS_WIFI_STATE" />\n',
    '    <uses-permission android:name="android.permission.CHANGE_WIFI_MULTICAST_STATE" />\n',
):
    if permission.strip() not in text:
        text = text.replace('    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />\n',
                            '    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />\n' + permission)
manifest.write_text(text)

main = src / "MainActivity.kt"
text = main.read_text()
text = text.replace('actionRow("Search local network","Discover ONVIF devices"',
                    'actionRow("Scan router devices","Discover cameras and UPnP devices"')
text = text.replace('button("LAN search",symbol=R.drawable.ui_wifi)',
                    'button("Router scan",symbol=R.drawable.ui_wifi)')
text = text.replace('"Looking for cameras on connected Wi-Fi…"', '"Looking for supported devices on local Wi-Fi…"')
text = text.replace('"Choose camera").setItems(labels.toTypedArray()) { _,i ->',
                    '"Router devices on this network").setItems(labels.toTypedArray()) { _,i ->')
text = text.replace('"${device.name} — ${device.ip}"+if(saved>0) " • $saved saved stream(s)" else " • discovered"',
                    '"${device.name} — ${device.ip} • ${device.types.joinToString()}"+if(saved>0) " • $saved saved stream(s)" else " • discovered"')
text = text.replace('''                        val device=devices[i]
                        val saved=cameras.filter { java.net.URI(it.address).host==device.ip }
                        if(saved.size==1) connectDialog(saved[0])
                        else if(saved.size>1) AlertDialog.Builder(this).setTitle("Choose saved stream").setItems(saved.map { it.name }.toTypedArray()) { _,j->connectDialog(saved[j]) }.setNegativeButton("Cancel",null).show()
                        else resolveDiscoveredCamera(device,network)''', '''                        val device=devices[i]
                        val saved=cameras.filter { java.net.URI(it.address).host==device.ip }
                        if(saved.size==1) connectDialog(saved[0])
                        else if(saved.size>1) AlertDialog.Builder(this).setTitle("Choose saved stream").setItems(saved.map { it.name }.toTypedArray()) { _,j->connectDialog(saved[j]) }.setNegativeButton("Cancel",null).show()
                        else if(device.types.contains("ONVIF camera")) resolveDiscoveredCamera(device,network)
                        else AlertDialog.Builder(this).setTitle(device.name).setMessage(
                            "${device.types.joinToString()} found at ${device.ip} on this LAN. This discovery confirms only that it advertises a UPnP service. Generic control requires that device maker's supported app or API; AItronics currently connects to supported camera streams.")
                            .setPositiveButton("OK",null).show()''')
text = text.replace('"No ONVIF cameras replied. Check camera power and discovery settings, or use manual connection."',
                    '"No UPnP or ONVIF devices replied. Some phones, laptops, and routers do not advertise discovery services; use the router\'s connected-device list for a complete inventory."')
text = text.replace('''        discoveryDialog=progress
        Thread {
            val result=runCatching { LanDiscovery.discover { network.bindSocket(it) } }''', '''        discoveryDialog=progress
        val multicastLock=(getSystemService(android.content.Context.WIFI_SERVICE) as? android.net.wifi.WifiManager)?.let { wifi ->
            runCatching { wifi.createMulticastLock("aitronics-router-scan").apply { setReferenceCounted(false); acquire() } }.getOrNull()
        }
        Thread {
            val result=try { runCatching { LanDiscovery.discover { network.bindSocket(it) } } }
                finally { if(multicastLock?.isHeld==true) runCatching { multicastLock.release() } }''')
text = text.replace('''"App version","0.2.28"''', '''"App version","0.2.29"''')
text = text.replace('''"AItronics 0.2.28"''', '''"AItronics 0.2.29"''')
main.write_text(text)

gradle = root / "app/build.gradle.kts"
text = gradle.read_text()
assert 'versionCode = 30\n        versionName = "0.2.28"' in text
gradle.write_text(text.replace('versionCode = 30\n        versionName = "0.2.28"',
                                'versionCode = 31\n        versionName = "0.2.29"'))

test = tests / "LanDiscoveryTest.kt"
text = test.read_text()
extra = '''
    @Test fun parsesLocalMediaRenderer() {
        val reply = """HTTP/1.1 200 OK\r\nST: urn:schemas-upnp-org:device:MediaRenderer:1\r\nLOCATION: http://192.168.1.20/device.xml\r\n\r\n"""
        assertEquals("TV / media player", LanDiscovery.parseSsdp(reply, "192.168.1.20")?.types?.single())
    }
    @Test fun rejectsPublicSsdpSender() {
        val reply = """HTTP/1.1 200 OK\r\nST: upnp:rootdevice\r\n\r\n"""
        assertNull(LanDiscovery.parseSsdp(reply, "8.8.8.8"))
    }
    @Test fun ignoresUnknownSsdpService() {
        val reply = """HTTP/1.1 200 OK\r\nST: urn:example:unrecognized:1\r\n\r\n"""
        assertNull(LanDiscovery.parseSsdp(reply, "192.168.1.20"))
    }
    @Test fun rejectsOversizedSsdpReply() {
        assertNull(LanDiscovery.parseSsdp("x".repeat(8193), "192.168.1.20"))
    }
'''
if "parsesLocalMediaRenderer" not in text:
    text = text.replace("\n}", extra + "\n}")
test.write_text(text)

print("Added bounded UPnP discovery alongside existing ONVIF camera discovery.")
