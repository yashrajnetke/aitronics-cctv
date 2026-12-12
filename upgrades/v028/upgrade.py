from pathlib import Path
import sys
root=Path(sys.argv[1])
src=root/'app/src/main/java/com/aitronics/cctv'
main=src/'MainActivity.kt'
lan=src/'LanDiscovery.kt'
def change(path,old,new):
    s=path.read_text(); assert s.count(old)==1,(path,old,s.count(old)); path.write_text(s.replace(old,new))
change(root/'app/build.gradle.kts','versionCode = 9\n        versionName = "0.2.7"','versionCode = 10\n        versionName = "0.2.8"')
change(main,'    private var discovering = false','''    private var discovering = false
    private var discoveryGeneration = 0L
    private var discoveryDialog: android.app.ProgressDialog? = null
    private var foreground = false
    // Only verified connections are remembered, in memory for this activity.
    private val verifiedSessions = mutableMapOf<String, String>()
    private var requestedAddress: String? = null''')
s=main.read_text().replace('"0.2.7",R.drawable.ui_info','"0.2.8",R.drawable.ui_info').replace('"AItronics 0.2.7"','"AItronics 0.2.8"')
main.write_text(s)
change(lan,'fun discover(timeoutMs: Int = 3500): List<Device> {','fun discover(timeoutMs: Int = 3500, bindSocket: (DatagramSocket) -> Unit = {}): List<Device> {')
change(lan,'        DatagramSocket().use { socket ->','        DatagramSocket().use { socket ->\n            bindSocket(socket)')
# Preserve manual and PoE entry points; one deliberate tap starts discovery.
s=main.read_text(); start=s.index('    private fun addDevice() {'); end=s.index('    private fun openMedia() {',start)
s=s[:start]+'''    private fun addDevice() { discoverDevices() }

    private fun showDiscoveryOptions(message: String) {
        AlertDialog.Builder(this).setTitle("Add device").setMessage(message)
            .setPositiveButton("Enter IP / RTSP URL") { _, _ -> editCamera(null) }
            .setNeutralButton("IP Camera (PoE)") { _, _ -> openPoeCamera() }
            .setNegativeButton("Cancel",null).show()
    }
    private fun discoverDevices() {
        if(discovering || !foreground) return
        val cm=getSystemService(android.net.ConnectivityManager::class.java)
        val network=(listOfNotNull(cm.activeNetwork)+cm.allNetworks.toList()).distinct().firstOrNull {
            val c=cm.getNetworkCapabilities(it)
            c!=null && !c.hasTransport(android.net.NetworkCapabilities.TRANSPORT_VPN) &&
                (c.hasTransport(android.net.NetworkCapabilities.TRANSPORT_WIFI) ||
                 c.hasTransport(android.net.NetworkCapabilities.TRANSPORT_ETHERNET))
        }
        if(network==null) {
            AlertDialog.Builder(this).setTitle("Connect to camera Wi-Fi")
                .setMessage("Choose the Wi-Fi used by your cameras. No Wi-Fi password is needed inside AItronics.")
                .setPositiveButton("Wi-Fi settings") { _,_-> launchSettings(android.provider.Settings.ACTION_WIFI_SETTINGS) }
                .setNeutralButton("Manual / PoE") { _,_-> showDiscoveryOptions("Choose another connection method.") }
                .setNegativeButton("Cancel",null).show()
            return
        }
        discovering=true
        val generation=++discoveryGeneration
        val progress=android.app.ProgressDialog(this).apply {
            setMessage("Looking for cameras on connected Wi-Fi…"); setCancelable(true)
            setOnCancelListener { discoveryGeneration++; discovering=false; discoveryDialog=null }
            show()
        }
        discoveryDialog=progress
        Thread {
            val result=runCatching { LanDiscovery.discover { network.bindSocket(it) } }
            runOnUiThread {
                if(generation!=discoveryGeneration || !foreground || isFinishing || isDestroyed) return@runOnUiThread
                discovering=false; discoveryDialog=null; progress.dismiss()
                val devices=result.getOrNull()
                if(devices.isNullOrEmpty()) {
                    showDiscoveryOptions(if(devices==null) "Search could not complete. Check your local network." else "No ONVIF cameras replied. Check camera power and discovery settings, or use manual connection.")
                } else {
                    val labels=devices.map { device ->
                        val saved=cameras.count { java.net.URI(it.address).host==device.ip }
                        "${device.name} — ${device.ip}"+if(saved>0) " • $saved saved stream(s)" else " • discovered"
                    }
                    AlertDialog.Builder(this).setTitle("Choose camera").setItems(labels.toTypedArray()) { _,i ->
                        val device=devices[i]
                        val saved=cameras.filter { java.net.URI(it.address).host==device.ip }
                        if(saved.size==1) connectDialog(saved[0])
                        else if(saved.size>1) AlertDialog.Builder(this).setTitle("Choose saved stream").setItems(saved.map { it.name }.toTypedArray()) { _,j->connectDialog(saved[j]) }.setNegativeButton("Cancel",null).show()
                        else editCamera(null,device)
                    }.setNeutralButton("Manual / PoE") { _,_->showDiscoveryOptions("Choose another connection method.") }.setNegativeButton("Cancel",null).show()
                }
            }
        }.start()
    }
'''+s[end:]
# Don't invent a stream path for a newly discovered device.
s=s.replace('detected?.let { "rtsp://${it.ip}:554/" } ?: ""','""')
# Existing saved cameras need credentials only once per activity, and only after a verified frame.
s=s.replace('    private fun connectDialog(camera: Camera) {\n','''    private fun connectDialog(camera: Camera) {
        val key=Reliability.streamKey(camera.address)
        verifiedSessions[key]?.let { verified ->
            selectTab(1); play(camera.name,verified,camera.address); return
        }
''')
s=s.replace('selectTab(1); play(camera.name,url)','selectTab(1); play(camera.name,url,camera.address)')
s=s.replace('private fun play(name: String, url: String) {','private fun play(name: String, url: String, address: String) {')
s=s.replace('stop(); activeName=name; current.text=name; streamMuted=true','stop(); activeName=name; current.text=name; streamMuted=true; requestedAddress=address')
s=s.replace('if(delay==null) { activeName=null; status.text=reason; return }','if(delay==null) { requestedAddress?.let { verifiedSessions.remove(Reliability.streamKey(it)) }; activeName=null; status.text=reason; return }')
s=s.replace('hasFrame=true; streamHandler.removeCallbacksAndMessages(null); status.text="Live • video received"; snap.isEnabled=true','hasFrame=true; requestedAddress?.let { verifiedSessions[Reliability.streamKey(it)]=url }; streamHandler.removeCallbacksAndMessages(null); status.text="Live • video received"; snap.isEnabled=true')
s=s.replace('releasePlayer(); activeName=null\n        current.text','releasePlayer(); activeName=null; requestedAddress=null\n        current.text')
s=s.replace('cameras.removeAt(i); saveCameras()','verifiedSessions.remove(Reliability.streamKey(camera.address)); cameras.removeAt(i); saveCameras()')
s=s.replace('if(activeName==old?.name) stop(); cameras[index]=Camera(n,url)','if(activeName==old?.name) stop(); old?.let { verifiedSessions.remove(Reliability.streamKey(it.address)) }; cameras[index]=Camera(n,url)')
s=s.replace('override fun onStop() { addPopup?.dismiss(); stop(); super.onStop() }','''override fun onStart() { super.onStart(); foreground=true }
    override fun onStop() {
        foreground=false; discoveryGeneration++; discovering=false
        discoveryDialog?.dismiss(); discoveryDialog=null
        addPopup?.dismiss(); stop(); verifiedSessions.clear(); super.onStop()
    }''')
main.write_text(s)
assert 'network.bindSocket(it)' in s
assert 'verifiedSessions.clear()' in s
assert 'private fun openPoeCamera() { startActivity(Intent(this, PoeCameraActivity::class.java)) }' in s
