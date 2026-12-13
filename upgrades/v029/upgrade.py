from pathlib import Path
import sys
root=Path(sys.argv[1]); src=root/'app/src/main/java/com/aitronics/cctv'; tests=root/'app/src/test/java/com/aitronics/cctv'
main=src/'MainActivity.kt'; lan=src/'LanDiscovery.kt'
def change(path,old,new):
    s=path.read_text(); assert s.count(old)==1,(path,old,s.count(old)); path.write_text(s.replace(old,new))
change(root/'app/build.gradle.kts','versionCode = 10\n        versionName = "0.2.8"','versionCode = 11\n        versionName = "0.2.9"')
change(lan,'data class Device(val ip: String, val name: String)','data class Device(val ip: String, val name: String, val service: String? = null)')
change(lan,'            Device(sender, name)','''            val service=match.getElementsByTagNameNS("*","XAddrs").item(0)?.textContent.orEmpty()
                .split(Regex("\\\\s+")).firstOrNull { OnvifMedia.validEndpoint(it,sender) }
            Device(sender, name, service)''')
change(main,'else editCamera(null,device)','else resolveDiscoveredCamera(device,network)')
change(main,'    private fun openMedia() {','''    private fun resolveDiscoveredCamera(device: LanDiscovery.Device, network: android.net.Network) {
        if(discovering || !foreground) return
        val generation=++discoveryGeneration
        discovering=true
        val progress=android.app.ProgressDialog(this).apply {
            setMessage("Finding camera video stream…"); setCancelable(true)
            setOnCancelListener { discoveryGeneration++; discovering=false; discoveryDialog=null }
            show()
        }
        discoveryDialog=progress
        Thread {
            val resolved=runCatching {
                OnvifMedia.resolve(device.ip,device.service) { endpoint -> network.openConnection(endpoint.toURL()) as java.net.HttpURLConnection }
            }.getOrNull()
            runOnUiThread {
                if(generation!=discoveryGeneration || !foreground || isFinishing || isDestroyed) return@runOnUiThread
                discovering=false; discoveryDialog=null; progress.dismiss()
                if(resolved==null) {
                    AlertDialog.Builder(this).setTitle("Automatic setup unavailable")
                        .setMessage("The camera did not provide a compatible ONVIF stream. It may require ONVIF authentication or a manual RTSP address.")
                        .setPositiveButton("Manual setup") { _,_-> editCamera(null,device) }
                        .setNegativeButton("Cancel",null).show()
                } else {
                    val existing=cameras.firstOrNull { Reliability.streamKey(it.address)==Reliability.streamKey(resolved) }
                    if(existing!=null) connectDialog(existing)
                    else {
                        val base=device.name.take(70)+" ("+device.ip+")"
                        var name=base; var i=2
                        while(cameras.any { it.name.equals(name,true) }) { name="$base $i"; i++ }
                        val camera=Camera(name,resolved)
                        // Try a credential-free stream first; request login only if needed.
                        selectTab(1); play(camera.name,camera.address,camera.address,camera)
                    }
                }
            }
        }.start()
    }

    private fun openMedia() {''')
change(main,'    private var requestedAddress: String? = null','''    private var requestedAddress: String? = null
    private var pendingAutoCamera: Camera? = null
    private var promptAutoLogin = false''')
change(main,'private fun connectDialog(camera: Camera) {','private fun connectDialog(camera: Camera, saveAfterFrame: Boolean = false) {')
change(main,'selectTab(1); play(camera.name,url,camera.address)','selectTab(1); play(camera.name,url,camera.address,if(saveAfterFrame) camera else null,false)')
change(main,'private fun play(name: String, url: String, address: String) {','private fun play(name: String, url: String, address: String, autoCamera: Camera? = null, offerLogin: Boolean = true) {')
change(main,'stop(); activeName=name; current.text=name; streamMuted=true; requestedAddress=address','stop(); activeName=name; current.text=name; streamMuted=true; requestedAddress=address; pendingAutoCamera=autoCamera; promptAutoLogin=autoCamera!=null && offerLogin')
change(main,'if(delay==null) { requestedAddress?.let { verifiedSessions.remove(Reliability.streamKey(it)) }; activeName=null; status.text=reason; return }','''if(delay==null) {
                requestedAddress?.let { verifiedSessions.remove(Reliability.streamKey(it)) }
                val pending=pendingAutoCamera; val ask=promptAutoLogin
                pendingAutoCamera=null; promptAutoLogin=false; activeName=null; status.text=reason
                if(pending!=null && foreground && ask) AlertDialog.Builder(this@MainActivity)
                    .setTitle("Video not received").setMessage("If your camera requires a login, try its camera username and password.")
                    .setPositiveButton("Camera login") { _,_-> connectDialog(pending,true) }.setNegativeButton("Cancel",null).show()
                return
            }''')
change(main,'hasFrame=true; requestedAddress?.let { verifiedSessions[Reliability.streamKey(it)]=url }; streamHandler.removeCallbacksAndMessages(null); status.text="Live • video received"; snap.isEnabled=true','''hasFrame=true; requestedAddress?.let { verifiedSessions[Reliability.streamKey(it)]=url }
                        pendingAutoCamera?.let { camera ->
                            if(cameras.none { Reliability.streamKey(it.address)==Reliability.streamKey(camera.address) }) {
                                cameras.add(camera); saveCameras(); renderCameras()
                            }
                        }
                        pendingAutoCamera=null; promptAutoLogin=false
                        streamHandler.removeCallbacksAndMessages(null); status.text="Live • video received"; snap.isEnabled=true''')
change(main,'releasePlayer(); activeName=null; requestedAddress=null','releasePlayer(); activeName=null; requestedAddress=null; pendingAutoCamera=null; promptAutoLogin=false')
s=main.read_text().replace('"0.2.8",R.drawable.ui_info','"0.2.9",R.drawable.ui_info').replace('"AItronics 0.2.8"','"AItronics 0.2.9"'); main.write_text(s)
(src/'OnvifMedia.kt').write_text('''package com.aitronics.cctv

import java.net.URI
import java.net.HttpURLConnection
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import javax.xml.parsers.DocumentBuilderFactory
import org.w3c.dom.Element

/** Read-only ONVIF Media1 lookup. Never follow redirects or leave the discovered camera IP. */
object OnvifMedia {
    private const val DEVICE="http://www.onvif.org/ver10/device/wsdl"
    private const val MEDIA="http://www.onvif.org/ver10/media/wsdl"
    private const val MAX=262144
    fun validEndpoint(raw:String, ip:String):Boolean = runCatching {
        val u=URI(raw)
        CameraAddress.isPrivateIpv4(ip) && u.host==ip &&
            (u.scheme=="http" || u.scheme=="https") &&
            u.rawUserInfo==null && u.rawFragment==null && u.rawQuery==null &&
            (u.port==-1 || u.port in 1..65535)
    }.getOrDefault(false)
    private fun parse(bytes:ByteArray):Element {
        require(bytes.size<=MAX)
        val xml=bytes.toString(Charsets.UTF_8)
        require(!xml.contains("<!DOCTYPE",true) && !xml.contains("<!ENTITY",true))
        return DocumentBuilderFactory.newInstance().apply {
            isNamespaceAware=true
            setFeature("http://xml.org/sax/features/external-general-entities",false)
            setFeature("http://xml.org/sax/features/external-parameter-entities",false)
            setExpandEntityReferences(false)
        }.newDocumentBuilder().parse(ByteArrayInputStream(xml.toByteArray(Charsets.UTF_8))).documentElement
    }
    private fun element(root:Element,name:String):Element? = root.getElementsByTagNameNS("*",name).item(0) as? Element
    fun mediaEndpoint(bytes:ByteArray,ip:String):String? =
        element(parse(bytes),"Media")?.let { element(it,"XAddr")?.textContent?.trim() }?.takeIf { validEndpoint(it,ip) }
    fun profileTokens(bytes:ByteArray):List<String> {
        val nodes=parse(bytes).getElementsByTagNameNS(MEDIA,"Profiles")
        return (0 until minOf(nodes.length,32)).mapNotNull { i ->
            (nodes.item(i) as? Element)?.getAttribute("token")?.takeIf { it.isNotBlank() && it.length<=256 && !it.any { c->c.isISOControl() } }
        }
    }
    fun streamAddress(bytes:ByteArray,ip:String):String? = runCatching {
        val raw=element(parse(bytes),"Uri")?.textContent?.trim() ?: return null
        val uri=CameraAddress.validate(raw)
        if(uri.host==ip) uri.toASCIIString() else null
    }.getOrNull()
    private fun escape(s:String)=s.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;").replace("\\\"","&quot;").replace("'","&apos;")
    private fun request(endpoint:String,ip:String,ns:String,action:String,body:String,open:(URI)->HttpURLConnection):ByteArray {
        require(validEndpoint(endpoint,ip))
        val con=open(URI(endpoint))
        try {
            con.instanceFollowRedirects=false; con.connectTimeout=2500; con.readTimeout=3500
            con.requestMethod="POST"; con.doOutput=true
            con.setRequestProperty("Content-Type","application/soap+xml; charset=utf-8; action=\\\"$ns/$action\\\"")
            val envelope="<s:Envelope xmlns:s=\\\"http://www.w3.org/2003/05/soap-envelope\\\" xmlns:d=\\\"$DEVICE\\\" xmlns:m=\\\"$MEDIA\\\" xmlns:t=\\\"http://www.onvif.org/ver10/schema\\\"><s:Body>$body</s:Body></s:Envelope>"
            val payload=envelope.toByteArray(Charsets.UTF_8); con.setFixedLengthStreamingMode(payload.size)
            con.outputStream.use { it.write(payload) }
            require(con.responseCode in 200..299)
            return con.inputStream.use { input ->
                val out=ByteArrayOutputStream(); val buf=ByteArray(4096)
                while(true) { val n=input.read(buf); if(n<0) break; require(out.size()+n<=MAX); out.write(buf,0,n) }
                out.toByteArray()
            }
        } finally { con.disconnect() }
    }
    fun resolve(ip:String,discovered:String?,open:(URI)->HttpURLConnection):String? {
        require(CameraAddress.isPrivateIpv4(ip))
        val service=discovered?.takeIf { validEndpoint(it,ip) } ?: "http://$ip/onvif/device_service"
        val capabilities=request(service,ip,DEVICE,"GetCapabilities","<d:GetCapabilities><d:Category>Media</d:Category></d:GetCapabilities>",open)
        val media=mediaEndpoint(capabilities,ip) ?: return null
        val profiles=profileTokens(request(media,ip,MEDIA,"GetProfiles","<m:GetProfiles/>",open))
        for(token in profiles.take(2)) {
            val body="<m:GetStreamUri><m:StreamSetup><t:Stream>RTP-Unicast</t:Stream><t:Transport><t:Protocol>RTSP</t:Protocol></t:Transport></m:StreamSetup><m:ProfileToken>${escape(token)}</m:ProfileToken></m:GetStreamUri>"
            val address=runCatching { streamAddress(request(media,ip,MEDIA,"GetStreamUri",body,open),ip) }.getOrNull()
            if(address!=null) return address
        }
        return null
    }
}
''')
(tests/'OnvifMediaTest.kt').write_text('''package com.aitronics.cctv
import org.junit.Test
import org.junit.Assert.*
class OnvifMediaTest {
    private val ip="192.168.1.88"
    @Test fun endpointPolicy() {
        assertTrue(OnvifMedia.validEndpoint("http://$ip/onvif/device_service",ip))
        for(bad in listOf("http://8.8.8.8/","http://192.168.1.99/","http://u:p@$ip/","file:///etc/passwd","http://$ip/#x")) assertFalse(OnvifMedia.validEndpoint(bad,ip))
    }
    @Test fun mediaAndStream() {
        assertEquals("http://$ip/media",OnvifMedia.mediaEndpoint("<r><Media><XAddr>http://$ip/media</XAddr></Media></r>".toByteArray(),ip))
        assertEquals("rtsp://$ip/live",OnvifMedia.streamAddress("<r><Uri>rtsp://$ip/live</Uri></r>".toByteArray(),ip))
        assertNull(OnvifMedia.streamAddress("<r><Uri>rtsp://192.168.1.99/live</Uri></r>".toByteArray(),ip))
        assertNull(OnvifMedia.streamAddress("<r><Uri>rtsp://a:b@$ip/live</Uri></r>".toByteArray(),ip))
        assertNull(OnvifMedia.streamAddress("<!DOCTYPE r [<!ENTITY x SYSTEM 'file:///etc/passwd'>]><r><Uri>&x;</Uri></r>".toByteArray(),ip))
    }
    @Test fun profiles() {
        assertEquals(listOf("main","sub"),OnvifMedia.profileTokens("<r xmlns:m='http://www.onvif.org/ver10/media/wsdl'><m:Profiles token='main'/><m:Profiles token='sub'/></r>".toByteArray()))
    }
}
''')
