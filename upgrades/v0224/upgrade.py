from pathlib import Path
import sys
root=Path(sys.argv[1])
src=root/'app/src/main/java/com/aitronics/cctv'
tests=root/'app/src/test/java/com/aitronics/cctv'
def change(p,a,b):
    s=p.read_text()
    assert s.count(a)==1,(p,a,s.count(a))
    p.write_text(s.replace(a,b))
change(root/'app/build.gradle.kts','versionCode = 25\n        versionName = "0.2.23"','versionCode = 26\n        versionName = "0.2.24"')
main=src/'MainActivity.kt'
main.write_text(main.read_text().replace('"0.2.23",R.drawable.ui_info','"0.2.24",R.drawable.ui_info').replace('"AItronics 0.2.23"','"AItronics 0.2.24"'))

(src/'ApprovedDevicePins.kt').write_text(r'''package com.aitronics.cctv

import android.content.Context
import android.util.AtomicFile
import java.io.File
import java.net.URI

/** Per-endpoint files, read afresh across isolated Android processes. */
object ApprovedDevicePins {
    private fun file(context:Context,origin:URI):AtomicFile {
        require(origin.scheme=="https")
        val name=DevicePinPolicy.digest(PinnedOrigin.key(origin).toByteArray(Charsets.UTF_8))
        val dir=File(context.noBackupFilesDir,"device-pins")
        if(!dir.isDirectory)require(dir.mkdirs() || dir.isDirectory)
        return AtomicFile(File(dir,name))
    }
    fun read(context:Context,origin:URI):String?=runCatching{
        DevicePinPolicy.normalize(file(context,origin).readFully().toString(Charsets.US_ASCII))
    }.getOrNull()
    fun save(context:Context,origin:URI,pin:String){
        val value=DevicePinPolicy.normalize(pin)?:error("Invalid pin")
        val f=file(context,origin)
        val output=f.startWrite()
        try{output.write(value.toByteArray(Charsets.US_ASCII));f.finishWrite(output)}
        catch(e:Exception){f.failWrite(output);throw e}
    }
    fun forget(context:Context,origin:URI){file(context,origin).delete()}
}
''')

verifier=src/'DeviceCertificateVerifier.kt'
s=verifier.read_text()
start=s.index('    private fun launchPinned(')
s=s[:start]+r'''    private fun connectedLocal(activity:Activity,network:Network,origin:URI):Boolean=runCatching{
        val host=LocalDevicePolicy.ipv4(origin.host)?:return false
        if(origin.scheme!="https" || !LocalDevicePolicy.privateIp(host))return false
        val cm=activity.getSystemService(android.net.ConnectivityManager::class.java)
        localLinks(cm).any{it.network==network && LocalDevicePolicy.sameSubnet(it.local,host,it.prefix)}
    }.getOrDefault(false)

    private fun launchPinned(activity:Activity,network:Network,origin:URI,pin:String){
        if(activity.isFinishing || activity.isDestroyed || !connectedLocal(activity,network,origin))return
        runCatching{
            activity.startActivity(Intent(activity,PinnedDeviceActivity::class.java).apply{
                putExtra("url",origin.toASCIIString());putExtra("network",network);putExtra("pin",pin)
            })
            activity.finish()
        }.onFailure{
            AlertDialog.Builder(activity).setMessage("Unable to open device.").setPositiveButton("OK",null).show()
        }
    }

    // An approved endpoint always uses its pin, even if its new certificate
    // would be accepted by the ordinary WebView trust store.
    fun openApproved(activity:Activity,network:Network?,origin:URI):Boolean{
        val pin=ApprovedDevicePins.read(activity,origin)?:return false
        if(network==null || !connectedLocal(activity,network,origin)){
            AlertDialog.Builder(activity).setMessage("Connect to the device's local Wi-Fi network.")
                .setPositiveButton("OK"){_,_->activity.finish()}.show()
            return true
        }
        launchPinned(activity,network,origin,pin)
        return true
    }

    fun offer(activity:Activity,network:Network?,origin:URI,error:SslError){
        val actual=eligibleFingerprint(error,origin)?:return
        if(network==null || activity.isFinishing || activity.isDestroyed ||
            !connectedLocal(activity,network,origin))return

        val saved=ApprovedDevicePins.read(activity,origin)
        if(saved!=null){
            if(DevicePinPolicy.matches(saved,actual))launchPinned(activity,network,origin,saved)
            else AlertDialog.Builder(activity).setTitle("Certificate changed")
                .setMessage("This is not the certificate previously approved for this address. Connection blocked. Only reset approval after confirming the device's new certificate.")
                .setPositiveButton("OK",null).show()
            return
        }

        // Trust on first use: explicit user consent, no fingerprint entry.
        // A first-use certificate is not proof of physical device identity.
        AlertDialog.Builder(activity).setTitle("Open local device?")
            .setMessage("Device: "+origin.host+":"+LocalDevicePolicy.port(origin)+
                "\n\nThis device uses a self-signed certificate. Trust only a device you own or recognize on a trusted Wi-Fi network. AItronics will remember this exact certificate and block changes. The first connection cannot independently confirm the device's identity.")
            .setNegativeButton("Cancel",null)
            .setPositiveButton("Trust & Open"){_,_->
                if(!connectedLocal(activity,network,origin))return@setPositiveButton
                Thread{
                    val ok=verify(network,origin,actual)
                    activity.runOnUiThread{
                        if(activity.isFinishing || activity.isDestroyed)return@runOnUiThread
                        if(!ok || !connectedLocal(activity,network,origin)){
                            AlertDialog.Builder(activity).setTitle("Connection blocked")
                                .setMessage("Certificate could not be verified or the local network changed.")
                                .setPositiveButton("OK",null).show()
                        }else{
                            runCatching{ApprovedDevicePins.save(activity,origin,actual)}
                                .onSuccess{launchPinned(activity,network,origin,actual)}
                                .onFailure{AlertDialog.Builder(activity).setMessage("Could not save device approval.").setPositiveButton("OK",null).show()}
                        }
                    }
                }.start()
            }.show()
    }
}
'''
verifier.write_text(s)

camera=src/'CameraWebActivity.kt'
change(camera,'            val n=network ?: throw IllegalStateException("No camera network")','''            val n=network ?: throw IllegalStateException("No camera network")
            if(DeviceCertificateVerifier.openApproved(this,n,java.net.URI("https://$host/")))return''')
local=src/'LocalDeviceWebActivity.kt'
change(local,'        setContentView(root)\n        try{','''        setContentView(root)
        if(origin.scheme=="https" && DeviceCertificateVerifier.openApproved(this,network,origin))return
        try{''')
change(local,'                    h.cancel();v.stopLoading();v.visibility=View.GONE','''                    h.cancel()
                    if(v.visibility==View.GONE)return
                    v.stopLoading();v.visibility=View.GONE''')
pinned=src/'PinnedDeviceActivity.kt'
change(pinned,'            getSharedPreferences("approved_device_pins",MODE_PRIVATE).edit().remove(PinnedOrigin.key(origin)).apply();finish()','''            AlertDialog.Builder(this@PinnedDeviceActivity).setTitle("Forget device approval?")
                .setMessage("Only reset after confirming that this is your device. Next connection requires a new approval.")
                .setNegativeButton("Cancel",null).setPositiveButton("Forget"){_,_->
                    runCatching{ApprovedDevicePins.forget(this@PinnedDeviceActivity,origin)}
                        .onSuccess{finish()}
                        .onFailure{status.text="Unable to forget device approval."}
                }.show()''')

(tests/'OneTapApprovalPolicyTest.kt').write_text(r'''package com.aitronics.cctv
import org.junit.Test
import org.junit.Assert.*
import java.net.URI
class OneTapApprovalPolicyTest {
    @Test fun onlyExactApprovedCertificateMatches(){
        val a="ab".repeat(32)
        val b="ac".repeat(32)
        assertTrue(DevicePinPolicy.matches(a,a))
        assertFalse(DevicePinPolicy.matches(a,b))
        assertFalse(DevicePinPolicy.matches(null,a))
    }
    @Test fun approvalBoundToEndpoint(){
        val a=PinnedOrigin.key(URI("https://192.168.1.102/"))
        assertEquals(a,PinnedOrigin.key(URI("https://192.168.1.102:443/login")))
        assertNotEquals(a,PinnedOrigin.key(URI("https://192.168.1.103/")))
        assertNotEquals(a,PinnedOrigin.key(URI("https://192.168.1.102:8443/")))
    }
}
''')
assert 'Trust & Open' in verifier.read_text()
assert 'val input=EditText' not in verifier.read_text()
assert 'DeviceCertificateVerifier.openApproved' in camera.read_text()
assert 'DeviceCertificateVerifier.openApproved' in local.read_text()
