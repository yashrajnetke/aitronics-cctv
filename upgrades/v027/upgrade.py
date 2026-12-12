from pathlib import Path
import sys
root=Path(sys.argv[1]); src=root/'app/src/main/java/com/aitronics/cctv'; tests=root/'app/src/test/java/com/aitronics/cctv'
def change(path,old,new):
    s=path.read_text(); assert s.count(old)==1, (path,old,s.count(old)); path.write_text(s.replace(old,new))
main=src/'MainActivity.kt'; poe=src/'PoeCameraActivity.kt'
change(root/'app/build.gradle.kts','versionCode = 8\n        versionName = "0.2.6"','versionCode = 9\n        versionName = "0.2.7"')
change(main,'    private var discovering = false','''    private var discovering = false
    private val streamHandler = android.os.Handler(android.os.Looper.getMainLooper())
    private var streamGeneration = 0L
    private var hasFrame = false
    private var streamMuted = true''')
change(main,'if(index!=1 && player!=null) stop()','if(index!=1 && activeName!=null) stop()')
change(main,'status = label("Offline • choose a camera",','status = label("Not verified • choose a camera",')
change(main,'if(index==null) cameras.add(Camera(n,url))','''if(cameras.withIndex().any { it.index!=index && Reliability.streamKey(it.value.address)==Reliability.streamKey(url) }) { address.error="This stream is already saved"; return@setOnClickListener }
            if(index==null) cameras.add(Camera(n,url))''')
change(main,'        status.text = if(fullscreen) "Full screen • tap video or Back to exit" else if(player != null) "Live view" else "Offline • choose a camera"','        playerView.contentDescription = if(fullscreen) "Full screen video; tap or Back to exit" else "Camera video"')
s=main.read_text(); start=s.index('    private fun play(name: String, url: String) {'); end=s.index('    private fun capture() {',start)
s=s[:start]+'''    private fun play(name: String, url: String) {
        stop(); activeName=name; current.text=name; streamMuted=true
        beginAttempt(name,url,streamGeneration,0)
    }
    private fun releasePlayer() {
        val old=player; player=null; playerView.player=null; old?.release()
        hasFrame=false; snap.isEnabled=false; audio.isEnabled=false
    }
    private fun beginAttempt(name: String, url: String, generation: Long, attempt: Int) {
        if(generation!=streamGeneration || activeName!=name || isFinishing || isDestroyed) return
        streamHandler.removeCallbacksAndMessages(null); releasePlayer()
        status.text=if(attempt==0) "Connecting…" else "Reconnecting ($attempt/${Reliability.MAX_RETRIES})…"
        fun failed(reason: String, retryable: Boolean) {
            if(generation!=streamGeneration || activeName!=name) return
            streamHandler.removeCallbacksAndMessages(null); releasePlayer()
            val delay=if(retryable) Reliability.retryDelayMs(attempt) else null
            if(delay==null) { activeName=null; status.text=reason; return }
            status.text="Reconnecting • $reason"
            streamHandler.postDelayed({ beginAttempt(name,url,generation,attempt+1) },delay)
        }
        try {
            val p=ExoPlayer.Builder(this).build(); player=p; playerView.player=p
            p.volume=if(streamMuted) 0f else 1f; audio.text=if(streamMuted) "Unmute" else "Mute"; audio.isEnabled=true
            fun armTimeout() {
                streamHandler.removeCallbacksAndMessages(null)
                streamHandler.postDelayed({ if(player===p) failed("Video timeout. Check camera and network.",true) },Reliability.FRAME_TIMEOUT_MS)
            }
            p.addListener(object: Player.Listener {
                override fun onPlaybackStateChanged(state: Int) {
                    if(player!==p || generation!=streamGeneration) return
                    when(state) {
                        Player.STATE_BUFFERING -> { snap.isEnabled=false; status.text=if(hasFrame) "Buffering • stream interrupted" else "Connecting / buffering…"; armTimeout() }
                        Player.STATE_READY -> {
                            if(hasFrame) { streamHandler.removeCallbacksAndMessages(null); status.text="Stream ready • video previously verified"; snap.isEnabled=true }
                            else { status.text="Stream ready • awaiting first video frame"; armTimeout() }
                        }
                        Player.STATE_ENDED -> failed("Stream ended",true)
                        else -> { snap.isEnabled=false }
                    }
                }
                override fun onRenderedFirstFrame() {
                    if(player===p && generation==streamGeneration) {
                        hasFrame=true; streamHandler.removeCallbacksAndMessages(null); status.text="Live • video received"; snap.isEnabled=true
                    }
                }
                override fun onPlayerError(error: PlaybackException) {
                    if(player===p && generation==streamGeneration) failed("Connection failed (${error.errorCodeName}). Check URL, network, credentials and codec.",error.errorCode in 2000..2999)
                }
            })
            p.setMediaSource(RtspMediaSource.Factory().setForceUseRtpTcp(true).createMediaSource(MediaItem.fromUri(Uri.parse(url))))
            armTimeout(); p.prepare(); p.playWhenReady=true
        } catch(e: Exception) { failed("Unable to initialize the stream",false) }
    }
    private fun toggleAudio() { player?.let { streamMuted=!streamMuted; it.volume=if(streamMuted) 0f else 1f; audio.text=if(streamMuted) "Unmute" else "Mute" } }
    private fun stop() {
        streamGeneration++; streamHandler.removeCallbacksAndMessages(null); releasePlayer(); activeName=null
        current.text="Live view"; status.text="Not verified • choose a camera"; audio.text="Unmute"
    }
'''+s[end:]; main.write_text(s.replace('"0.2.6",R.drawable.ui_info','"0.2.7",R.drawable.ui_info').replace('"AItronics 0.2.6"','"AItronics 0.2.7"'))
change(poe,'    private var checking = false','''    private var checking = false
    private var cameraHost = PoeConfig.HOST
    private lateinit var endpoint: TextView''')
change(poe,'        add(text(PoeConfig.URL, 17f, accent))','''        cameraHost = savedInstanceState?.getString("cameraHost")?.takeIf { CameraAddress.isPrivateIpv4(it) } ?: PoeConfig.HOST
        endpoint = text("https://$cameraHost",17f,accent).apply {
            contentDescription="Camera address; tap to edit"
            setOnClickListener {
                if(checking) return@setOnClickListener
                val input=field("Private camera IPv4 address").apply { setText(cameraHost) }
                val dialog=android.app.AlertDialog.Builder(this@PoeCameraActivity).setTitle("Camera IP address").setView(input).setNegativeButton("Cancel",null).setPositiveButton("Save",null).create()
                dialog.setOnShowListener { dialog.getButton(android.app.AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                    val host=input.text.toString().trim()
                    if(!CameraAddress.isPrivateIpv4(host)) { input.error="Enter a private IPv4 address"; return@setOnClickListener }
                    cameraHost=host; endpoint.text="https://$host"; dialog.dismiss(); checkCamera(false)
                } }; dialog.show()
            }
        }; add(endpoint)''')
change(poe,'        status.text = "Checking ${PoeConfig.HOST}:${PoeConfig.PORT} on the active local network…"','        val target=cameraHost\n        status.text = "Checking $target:${PoeConfig.PORT} on the active local network…"')
change(poe,'InetSocketAddress(PoeConfig.HOST, PoeConfig.PORT)','InetSocketAddress(target, PoeConfig.PORT)')
change(poe,'Uri.parse(PoeConfig.URL)','Uri.parse("https://$target")')
change(poe,'    override fun onDestroy() { psk.text.clear(); super.onDestroy() }','''    override fun onSaveInstanceState(outState: Bundle) { outState.putString("cameraHost",cameraHost); super.onSaveInstanceState(outState) }
    override fun onDestroy() { psk.text.clear(); super.onDestroy() }''')
(src/'Reliability.kt').write_text('''package com.aitronics.cctv

object Reliability {
    const val MAX_RETRIES = 2
    const val FRAME_TIMEOUT_MS = 15000L
    fun retryDelayMs(attempt: Int): Long? = when(attempt) { 0 -> 1000L; 1 -> 3000L; else -> null }
    fun streamKey(address: String): String {
        val uri=CameraAddress.validate(address)
        val port=if(uri.port == -1) 554 else uri.port
        return "rtsp://${uri.host}:$port${uri.rawPath.orEmpty()}"
    }
}
''')
(tests/'ReliabilityTest.kt').write_text('''package com.aitronics.cctv
import org.junit.Test
import org.junit.Assert.*
class ReliabilityTest {
    @Test fun boundedRetry() { assertEquals(1000L,Reliability.retryDelayMs(0) ?: -1L); assertEquals(3000L,Reliability.retryDelayMs(1) ?: -1L); assertNull(Reliability.retryDelayMs(2)); assertNull(Reliability.retryDelayMs(-1)) }
    @Test fun duplicateDefaultPort() { assertEquals(Reliability.streamKey("RTSP://192.168.1.88/live"),Reliability.streamKey("rtsp://192.168.1.88:554/live")) }
    @Test fun distinctChannelsAndPorts() { assertNotEquals(Reliability.streamKey("rtsp://192.168.1.88/a"),Reliability.streamKey("rtsp://192.168.1.88/b")); assertNotEquals(Reliability.streamKey("rtsp://192.168.1.88/a"),Reliability.streamKey("rtsp://192.168.1.88:8554/a")) }
}
''')


# Use the phone's existing Wi-Fi; credentials belong to Android, not this app.
change(poe,'import android.net.wifi.WifiNetworkSuggestion\n','')
change(poe,'    private lateinit var ssid: EditText\n    private lateinit var psk: EditText\n','')
change(poe,'''        add(text("Connect Wi-Fi", 21f).apply { setTypeface(null, Typeface.BOLD) })
        ssid = field("Wi-Fi SSID (network name)"); add(ssid)
        psk = field("Wi-Fi PSK (WPA2 password)", true); add(psk)
        connect = button("Connect Wi-Fi") { connectWifi() }; add(connect)
        add(button("Open Wi-Fi settings / choose network") { openWifiSettings() })
        add(text("Android must approve network changes. If the camera Wi-Fi has no internet, stay connected and disable mobile data temporarily if needed. Camera login and HTTPS certificate checks remain in your browser.", 13f, muted))''','''        add(text("Connect Wi-Fi", 21f).apply { setTypeface(null, Typeface.BOLD) })
        connect = button("Connect Wi-Fi") { checkCamera(true) }; add(connect)
        add(button("Open Wi-Fi settings / choose network") { openWifiSettings() })
        add(text("AItronics automatically uses connected Wi-Fi or Ethernet. No Wi-Fi name or password is required. If needed, choose a saved network in Android settings. Your browser verifies HTTPS and camera login.", 13f, muted))''')
change(poe,'''                val network = cm.activeNetwork ?: return@runCatching "No active network. Connect to camera Wi-Fi first."
                val caps = cm.getNetworkCapabilities(network) ?: return@runCatching "Network unavailable. Connect to camera Wi-Fi first."
                if (!caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) && !caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET)) {
                    return@runCatching "Active network is not Wi-Fi/Ethernet. Join the camera Wi-Fi; disable mobile data or VPN temporarily if necessary."
                }
                network.socketFactory.createSocket().use { socket ->
                    socket.connect(InetSocketAddress(target, PoeConfig.PORT), 2500)
                }
                null // TCP reachability only; browser verifies HTTPS and authentication.''','''                // Prefer the default network, but also find connected local Wi-Fi
                // when Android uses mobile data for internet connectivity.
                val networks = (listOfNotNull(cm.activeNetwork) + cm.allNetworks.toList()).distinct()
                    .filter { network ->
                        val caps = cm.getNetworkCapabilities(network)
                        caps != null && (caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) ||
                            caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET)) &&
                            !caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)
                    }
                if (networks.isEmpty()) return@runCatching "No connected Wi-Fi or Ethernet. Choose a saved network in Android Wi-Fi settings."
                val reachable = networks.any { network ->
                    runCatching {
                        network.socketFactory.createSocket().use { socket ->
                            socket.connect(InetSocketAddress(target, PoeConfig.PORT), 2500)
                        }
                    }.isSuccess
                }
                if (reachable) null else "Camera port unreachable on connected Wi-Fi/Ethernet. Check PoE power, IP address and network isolation."''')
change(poe,'status.text = result ?: "Camera port reachable. Browser will verify HTTPS."','status.text = result ?: "Camera port reachable on connected network. Browser will verify HTTPS."')
s=poe.read_text()
start=s.index('    private fun connectWifi() {')
end=s.index('    private fun openWifiSettings() {',start)
s=s[:start]+s[end:]
start=s.index('    @Deprecated("Legacy activity result for system Wi-Fi approval")')
end=s.index('    override fun onSaveInstanceState',start)
s=s[:start]+s[end:]
s=s.replace('    override fun onDestroy() { psk.text.clear(); super.onDestroy() }\n    companion object { private const val WIFI_ADD = 88 }\n','')
poe.write_text(s)
assert 'WifiNetworkSuggestion' not in s and 'psk' not in s and 'ssid' not in s
assert 'cm.allNetworks' in s and 'network.socketFactory' in s
