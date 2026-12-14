from pathlib import Path
import sys
root=Path(sys.argv[1])
src=root/'app/src/main/java/com/aitronics/cctv'
tests=root/'app/src/test/java/com/aitronics/cctv'
def change(p,a,b):
    s=p.read_text()
    assert s.count(a)==1,(p,a,s.count(a))
    p.write_text(s.replace(a,b))
change(root/'app/build.gradle.kts','versionCode = 23\n        versionName = "0.2.21"','versionCode = 24\n        versionName = "0.2.22"')
main=src/'MainActivity.kt'
main.write_text(main.read_text().replace('"0.2.21",R.drawable.ui_info','"0.2.22",R.drawable.ui_info').replace('"AItronics 0.2.21"','"AItronics 0.2.22"'))

(src/'DevicePinPolicy.kt').write_text('''package com.aitronics.cctv
import java.security.MessageDigest
import java.util.Locale
object DevicePinPolicy {
    fun normalize(input:String):String? {
        val clean=input.trim().replace(Regex("[:\\\\s-]"),"").lowercase(Locale.ROOT)
        return clean.takeIf{it.length==64 && it.all{c->c in '0'..'9' || c in 'a'..'f'}}
    }
    fun digest(der:ByteArray):String=MessageDigest.getInstance("SHA-256").digest(der)
        .joinToString(""){ "%02x".format(Locale.ROOT,it.toInt() and 255) }
    fun matches(expected:String?,actual:String):Boolean {
        val e=expected?.let(::normalize)?:return false
        val a=normalize(actual)?:return false
        return MessageDigest.isEqual(e.toByteArray(Charsets.US_ASCII),a.toByteArray(Charsets.US_ASCII))
    }
    // Android SSL_IDMISMATCH=2, SSL_UNTRUSTED=3. Never allow other errors.
    fun eligible(errors:Set<Int>)=errors.isNotEmpty() && errors.all{it==2 || it==3}
}
''')

# Native TLS diagnostic: never bypass WebView's certificate checks.
# Verify the exact certificate independently before offering a browser handoff.
(src/'DeviceCertificateVerifier.kt').write_text('''package com.aitronics.cctv

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.net.Network
import android.net.Uri
import android.net.http.SslError
import android.os.Build
import android.widget.EditText
import java.net.InetSocketAddress
import java.net.URI
import java.security.SecureRandom
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLSocket
import javax.net.ssl.TrustManager
import javax.net.ssl.X509TrustManager

object DeviceCertificateVerifier {
    fun eligibleFingerprint(error:SslError,origin:URI):String?=runCatching{
        if(Build.VERSION.SDK_INT<29 || origin.scheme!="https" ||
            !LocalDevicePolicy.allowed(error.url,origin))return null
        val errors=(0..5).filter{error.hasError(it)}.toSet()
        if(!DevicePinPolicy.eligible(errors))return null
        val cert=error.certificate.x509Certificate?:return null
        cert.checkValidity()
        if(cert.subjectX500Principal!=cert.issuerX500Principal)return null
        cert.verify(cert.publicKey)
        DevicePinPolicy.digest(cert.encoded)
    }.getOrNull()

    // A fresh TLS handshake accepts exactly the independently verified leaf,
    // and checks proof of possession, certificate dates and self-signature.
    // It sends no HTTP requests or credentials.
    fun verify(network:Network,origin:URI,expected:String):Boolean=runCatching{
        val pin=DevicePinPolicy.normalize(expected)?:return false
        if(origin.scheme!="https" || LocalDevicePolicy.parse(origin.toASCIIString())==null)return false
        val trust=object:X509TrustManager{
            override fun getAcceptedIssuers():Array<X509Certificate> = emptyArray()
            override fun checkClientTrusted(chain:Array<X509Certificate>?,authType:String?){
                throw CertificateException("Client trust not supported")
            }
            override fun checkServerTrusted(chain:Array<X509Certificate>?,authType:String?){
                val leaf=chain?.firstOrNull()?:throw CertificateException("Missing certificate")
                leaf.checkValidity()
                if(leaf.subjectX500Principal!=leaf.issuerX500Principal ||
                    !DevicePinPolicy.matches(pin,DevicePinPolicy.digest(leaf.encoded)))
                    throw CertificateException("Certificate mismatch")
                leaf.verify(leaf.publicKey)
            }
        }
        val context=SSLContext.getInstance("TLS")
        context.init(null,arrayOf<TrustManager>(trust),SecureRandom())
        network.socketFactory.createSocket().use{plain->
            plain.connect(InetSocketAddress(origin.host,LocalDevicePolicy.port(origin)),5000)
            plain.soTimeout=5000
            (context.socketFactory.createSocket(plain,origin.host,LocalDevicePolicy.port(origin),true) as SSLSocket).use{tls->
                tls.enabledProtocols=tls.enabledProtocols.filter{it=="TLSv1.2" || it=="TLSv1.3"}.toTypedArray()
                tls.soTimeout=5000
                tls.startHandshake()
            }
        }
        true
    }.getOrDefault(false)

    fun offer(activity:Activity,network:Network?,origin:URI,error:SslError){
        val actual=eligibleFingerprint(error,origin)?:return
        if(network==null || activity.isFinishing || activity.isDestroyed)return
        val input=EditText(activity).apply{
            hint="SHA-256 fingerprint from trusted PC"
            setSingleLine(true);isSaveEnabled=false
        }
        val dialog=AlertDialog.Builder(activity).setTitle("Verify local device certificate")
            .setMessage("Device: "+origin.host+":"+LocalDevicePolicy.port(origin)+
                "\\nPresented certificate SHA-256:\\n"+actual+
                "\\nEnter the fingerprint independently obtained from your camera administrator or a trusted PC. Do not simply copy the fingerprint shown here. After verification, open the device in your external browser. The browser may still show a certificate warning; AItronics does not disable it.")
            .setView(input).setPositiveButton("Verify",null).setNegativeButton("Cancel",null).create()
        dialog.setOnShowListener{
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener{
                val expected=DevicePinPolicy.normalize(input.text.toString())
                if(expected==null || !DevicePinPolicy.matches(expected,actual)){
                    input.error="Fingerprint must match the trusted certificate";return@setOnClickListener
                }
                dialog.dismiss()
                Thread{
                    val ok=verify(network,origin,expected)
                    activity.runOnUiThread{
                        if(activity.isFinishing || activity.isDestroyed)return@runOnUiThread
                        if(!ok){
                            AlertDialog.Builder(activity).setTitle("Verification failed")
                                .setMessage("The device certificate changed, expired, or could not be verified. Connection blocked.")
                                .setPositiveButton("OK",null).show()
                        }else{
                            AlertDialog.Builder(activity).setTitle("Fingerprint verified")
                                .setMessage("The device presented the expected certificate on a fresh TLS connection. Your browser may use another network or show a certificate warning. Confirm the same certificate there before entering credentials. A corrected camera certificate is required for secure embedded access.")
                                .setNegativeButton("Cancel",null)
                                .setPositiveButton("Open browser"){_,_->
                                    runCatching{activity.startActivity(Intent(Intent.ACTION_VIEW,Uri.parse(origin.toASCIIString())))}
                                        .onFailure{AlertDialog.Builder(activity).setMessage("No browser available.").setPositiveButton("OK",null).show()}
                                }.show()
                        }
                    }
                }.start()
            }
        }
        dialog.show()
    }
}
''')

camera=src/'CameraWebActivity.kt'
change(camera,'            if(web===view)showError("Camera HTTPS certificate is not trusted or valid. Select Certificate help for secure setup.")','''            if(web===view && !failed){
                showError("Camera HTTPS certificate is not trusted or valid. Verify the local certificate or install a valid camera certificate.")
                DeviceCertificateVerifier.offer(this@CameraWebActivity,network,java.net.URI("https://$host/"),error)
            }''')
local=src/'LocalDeviceWebActivity.kt'
change(local,'                    message.text="Invalid or untrusted HTTPS certificate. Configure a trusted certificate matching this IP. Certificate validation cannot be bypassed."','''                    message.text="Invalid or untrusted HTTPS certificate. Verify the device certificate or configure a valid certificate."
                    DeviceCertificateVerifier.offer(this@LocalDeviceWebActivity,network,origin,e)''')

(tests/'DevicePinPolicyTest.kt').write_text('''package com.aitronics.cctv
import org.junit.Test
import org.junit.Assert.*
class DevicePinPolicyTest {
    @Test fun exactFingerprintRequired(){
        val pin="ab".repeat(32)
        assertTrue(DevicePinPolicy.matches(pin,pin.uppercase()))
        assertTrue(DevicePinPolicy.matches(pin,pin.chunked(2).joinToString(":")))
        assertFalse(DevicePinPolicy.matches(null,pin))
        assertFalse(DevicePinPolicy.matches(pin,"ac".repeat(32)))
        assertNull(DevicePinPolicy.normalize("abc"))
        assertNull(DevicePinPolicy.normalize("zz".repeat(32)))
    }
    @Test fun rejectsOtherCertificateErrors(){
        assertTrue(DevicePinPolicy.eligible(setOf(2,3)))
        assertFalse(DevicePinPolicy.eligible(emptySet()))
        for(e in listOf(0,1,4,5))assertFalse(DevicePinPolicy.eligible(setOf(3,e)))
    }
    @Test fun knownSha256(){
        assertEquals("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",DevicePinPolicy.digest("abc".toByteArray()))
    }
}
''')
