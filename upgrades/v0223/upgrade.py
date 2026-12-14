from pathlib import Path
import sys
root=Path(sys.argv[1])
src=root/'app/src/main/java/com/aitronics/cctv'
tests=root/'app/src/test/java/com/aitronics/cctv'
def change(p,a,b):
    s=p.read_text()
    assert s.count(a)==1,(p,a,s.count(a))
    p.write_text(s.replace(a,b))
change(root/'app/build.gradle.kts','versionCode = 24\n        versionName = "0.2.22"','versionCode = 25\n        versionName = "0.2.23"')
main=src/'MainActivity.kt'
main.write_text(main.read_text().replace('"0.2.22",R.drawable.ui_info','"0.2.23",R.drawable.ui_info').replace('"AItronics 0.2.22"','"AItronics 0.2.23"'))
change(root/'app/src/main/AndroidManifest.xml','        <activity android:name=".LocalDeviceWebActivity" android:exported="false" android:process=":localdeviceweb" />','''        <activity android:name=".LocalDeviceWebActivity" android:exported="false" android:process=":localdeviceweb" />
        <activity android:name=".PinnedDeviceActivity" android:exported="false" android:process=":pinnedweb" />''')

(src/'PinnedOrigin.kt').write_text(r'''package com.aitronics.cctv
import java.net.URI

object PinnedOrigin {
    fun remote(origin:URI,path:String):URI?=runCatching{
        if(!path.startsWith("/") || path.startsWith("//") || path.contains('\\') || path.any{it.code<32})return null
        val u=origin.resolve(path)
        if(!LocalDevicePolicy.allowed(u.toASCIIString(),origin) || u.rawFragment!=null)return null
        u
    }.getOrNull()
    fun localPath(origin:URI,current:URI,location:String):String?=runCatching{
        val u=current.resolve(location)
        if(!LocalDevicePolicy.allowed(u.toASCIIString(),origin))return null
        val path=u.rawPath.takeUnless{it.isNullOrEmpty()}?:"/"
        path+(u.rawQuery?.let{"?"+it}?:"")+(u.rawFragment?.let{"#"+it}?:"")
    }.getOrNull()
    fun localAllowed(raw:String,port:Int):Boolean=runCatching{
        val u=URI(raw)
        u.scheme=="http" && u.host=="127.0.0.1" && u.port==port && u.rawUserInfo==null
    }.getOrDefault(false)
    fun key(origin:URI)="approved:"+origin.host+":"+LocalDevicePolicy.port(origin)
}
''')

(src/'PinnedHttpsTransport.kt').write_text(r'''package com.aitronics.cctv
import android.net.Network
import java.net.URI
import java.net.Proxy
import java.security.SecureRandom
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import javax.net.ssl.*

internal class PinnedHttpsTransport(private val network:Network,private val origin:URI,private val pin:String){
    fun connection(target:URI):HttpsURLConnection {
        require(origin.scheme=="https" && LocalDevicePolicy.allowed(target.toASCIIString(),origin))
        require(DevicePinPolicy.normalize(pin)!=null)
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
                    throw CertificateException("Device certificate changed")
                leaf.verify(leaf.publicKey)
                val usage=leaf.extendedKeyUsage
                if(usage!=null && !usage.contains("1.3.6.1.5.5.7.3.1") && !usage.contains("2.5.29.37.0"))
                    throw CertificateException("Certificate not for server authentication")
            }
        }
        // Fresh TLS context per request, no cross-device trust or session reuse.
        val context=SSLContext.getInstance("TLS")
        context.init(null,arrayOf<TrustManager>(trust),SecureRandom())
        return (network.openConnection(target.toURL(),Proxy.NO_PROXY) as HttpsURLConnection).apply{
            sslSocketFactory=context.socketFactory
            hostnameVerifier=HostnameVerifier{host,session->
                host==origin.host && runCatching{
                    val leaf=session.peerCertificates.first() as X509Certificate
                    leaf.checkValidity()
                    DevicePinPolicy.matches(pin,DevicePinPolicy.digest(leaf.encoded))
                }.getOrDefault(false)
            }
            instanceFollowRedirects=false
            connectTimeout=6000;readTimeout=12000;useCaches=false
            setRequestProperty("Connection","close")
            setRequestProperty("Accept-Encoding","identity")
        }
    }
}
''')

(src/'PinnedLoopback.kt').write_text(r'''package com.aitronics.cctv
import android.net.Network
import java.io.*
import java.net.*
import java.security.SecureRandom
import java.util.Locale
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean
import javax.net.ssl.SSLException

internal class PinnedLoopback(network:Network,private val origin:URI,pin:String,private val onFailure:(String)->Unit):Closeable{
    private val transport=PinnedHttpsTransport(network,origin,pin)
    private val server=ServerSocket(0,16,InetAddress.getByName("127.0.0.1"))
    val port=server.localPort
    val base="http://127.0.0.1:$port"
    private val token=ByteArray(32).also{SecureRandom().nextBytes(it)}.joinToString(""){"%02x".format(it.toInt() and 255)}
    val cookie="__aitronics_session=$token"
    private val cookies=java.net.CookieManager(null,java.net.CookiePolicy.ACCEPT_ORIGINAL_SERVER)
    private val running=AtomicBoolean(true)
    private val workers=Executors.newFixedThreadPool(4)
    private val active=java.util.concurrent.ConcurrentHashMap.newKeySet<Socket>()
    private val acceptor=Thread{
        while(running.get()){
            try{
                val socket=server.accept()
                if(!running.get() || active.size>=12){socket.close();continue}
                active.add(socket)
                workers.execute{try{socket.use{serve(it)}}catch(_:Exception){}finally{active.remove(socket)}}
            }catch(_:Exception){if(!running.get())break}
        }
    }.apply{isDaemon=true;start()}
    private fun line(input:InputStream):String?{
        val b=ByteArrayOutputStream()
        while(b.size()<8192){
            val n=input.read()
            if(n<0)return if(b.size()==0)null else throw EOFException()
            if(n==10)return b.toString("ISO-8859-1").removeSuffix("\r")
            b.write(n)
        }
        throw IOException("Header too long")
    }
    private fun reply(out:OutputStream,code:Int,text:String){
        val data=text.toByteArray(Charsets.UTF_8)
        out.write(("HTTP/1.1 $code Error\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: "+data.size+"\r\nConnection: close\r\nCache-Control: no-store\r\n\r\n").toByteArray(Charsets.US_ASCII))
        out.write(data);out.flush()
    }
    private fun serve(socket:Socket){
        socket.soTimeout=7000
        val input=BufferedInputStream(socket.getInputStream())
        val out=BufferedOutputStream(socket.getOutputStream())
        val request=line(input)?.split(' ')?:return
        if(request.size!=3 || request[2] !in listOf("HTTP/1.0","HTTP/1.1")){reply(out,400,"Invalid request");return}
        val method=request[0]
        if(method !in listOf("GET","HEAD","POST","PUT","DELETE","OPTIONS")){reply(out,405,"Method unavailable");return}
        val headers=linkedMapOf<String,String>()
        var count=0
        while(true){
            val h=line(input)?:return
            if(h.isEmpty())break
            if(++count>60 || ':' !in h){reply(out,400,"Invalid headers");return}
            val k=h.substringBefore(':').trim().lowercase(Locale.ROOT)
            val v=h.substringAfter(':').trim()
            if(k in headers || v.any{it.code<32 && it!='\t'}){reply(out,400,"Invalid headers");return}
            headers[k]=v
        }
        if(headers["host"]!="127.0.0.1:$port" ||
            headers["cookie"].orEmpty().split(';').none{it.trim()==cookie}){
            reply(out,403,"Session required");return
        }
        if(headers["origin"]?.let{it!=base}==true ||
            headers["sec-fetch-site"]?.let{it !in listOf("same-origin","none")}==true){
            reply(out,403,"Cross-origin request blocked");return
        }
        val target=PinnedOrigin.remote(origin,request[1])?:run{reply(out,403,"Different device blocked");return}
        if(headers.containsKey("transfer-encoding")){reply(out,411,"Chunked upload unsupported");return}
        val len=headers["content-length"]?.toIntOrNull()?:if(headers.containsKey("content-length"))-1 else 0
        if(len !in 0..8388608){reply(out,413,"Request too large");return}
        if(len>0 && method !in listOf("POST","PUT","DELETE")){reply(out,400,"Unexpected request body");return}
        val body=ByteArray(len);var offset=0
        while(offset<len){val n=input.read(body,offset,len-offset);if(n<0)throw EOFException();offset+=n}
        var conn:javax.net.ssl.HttpsURLConnection?=null
        var started=false
        try{
            conn=transport.connection(target)
            conn.requestMethod=method
            for(k in listOf("accept","accept-language","content-type","authorization","x-requested-with","user-agent","if-none-match","if-modified-since","range")){
                headers[k]?.let{conn.setRequestProperty(k,it)}
            }
            if(headers.containsKey("origin"))conn.setRequestProperty("Origin","https://"+origin.host+":"+LocalDevicePolicy.port(origin))
            headers["referer"]?.let{
                if(it.startsWith(base+"/"))conn.setRequestProperty("Referer","https://"+origin.host+":"+LocalDevicePolicy.port(origin)+it.removePrefix(base))
            }
            synchronized(cookies){
                for((k,v) in cookies.get(target,emptyMap()))if(k.equals("Cookie",true))conn.setRequestProperty("Cookie",v.joinToString("; "))
            }
            if(method=="POST" || method=="PUT" || len>0){
                conn.doOutput=true;conn.setFixedLengthStreamingMode(len)
                conn.outputStream.use{it.write(body)}
            }
            val status=conn.responseCode
            synchronized(cookies){cookies.put(target,conn.headerFields)}
            val location=conn.getHeaderField("Location")
            val redirect=location?.let{PinnedOrigin.localPath(origin,target,it)}
            if(location!=null && redirect==null){reply(out,403,"External redirect blocked");return}
            val reason=when(status){200->"OK";201->"Created";204->"No Content";206->"Partial Content";301->"Moved Permanently";302->"Found";303->"See Other";304->"Not Modified";307->"Temporary Redirect";308->"Permanent Redirect";401->"Unauthorized";403->"Forbidden";404->"Not Found";else->"Response"}
            val data=ByteArrayOutputStream()
            if(method!="HEAD" && status !in listOf(204,304)){
                val stream=if(status>=400)conn.errorStream else conn.inputStream
                stream?.use{
                    val buf=ByteArray(8192);val deadline=System.nanoTime()+20_000_000_000L
                    while(true){
                        if(System.nanoTime()>deadline)throw IOException("Response timeout")
                        val n=it.read(buf);if(n<0)break
                        if(data.size()+n>16777216)throw IOException("Response too large")
                        data.write(buf,0,n)
                    }
                }
            }
            val h=StringBuilder("HTTP/1.1 $status $reason\r\nConnection: close\r\nCache-Control: no-store\r\n")
            for(k in listOf("Content-Type","Content-Encoding","Content-Range","Accept-Ranges","WWW-Authenticate")){
                conn.getHeaderField(k)?.takeIf{v->v.none{it=='\r'||it=='\n'}}?.let{h.append(k).append(": ").append(it).append("\r\n")}
            }
            if(redirect!=null && redirect.none{it=='\r'||it=='\n'})h.append("Location: ").append(redirect).append("\r\n")
            h.append("Content-Security-Policy: default-src 'self' data: blob:; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; connect-src 'self'; form-action 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'self'\r\n")
            h.append("Referrer-Policy: no-referrer\r\nX-Content-Type-Options: nosniff\r\n")
            h.append("Content-Length: ").append(data.size()).append("\r\n\r\n")
            started=true
            out.write(h.toString().toByteArray(Charsets.ISO_8859_1));data.writeTo(out);out.flush()
        }catch(e:Exception){
            val ssl=generateSequence<Throwable>(e){it.cause}.any{it is SSLException || it is java.security.cert.CertificateException}
            if(ssl)onFailure("Device certificate changed, expired, or TLS failed. Connection blocked.")
            if(!started)runCatching{reply(out,502,if(ssl)"Device TLS verification failed" else "Device connection unavailable")}
        }finally{conn?.disconnect()}
    }
    override fun close(){
        if(!running.getAndSet(false))return
        runCatching{server.close()}
        for(s in active)runCatching{s.close()}
        workers.shutdownNow()
    }
}
''')

(src/'PinnedDeviceActivity.kt').write_text(r'''package com.aitronics.cctv
import android.app.Activity
import android.app.AlertDialog
import android.net.ConnectivityManager
import android.net.Network
import android.net.http.SslError
import android.os.Build
import android.os.Bundle
import android.view.WindowManager
import android.webkit.*
import android.widget.*
import java.io.ByteArrayInputStream

class PinnedDeviceActivity:Activity(){
    companion object{private var directoryReady=false}
    private var web:WebView?=null
    private var proxy:PinnedLoopback?=null
    private var dialog:AlertDialog?=null
    private var auth:HttpAuthHandler?=null
    private var attempts=0
    private var invalid=false
    override fun onCreate(state:Bundle?){
        super.onCreate(state)
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        val origin=LocalDevicePolicy.parse(intent.getStringExtra("url").orEmpty())?:run{finish();return}
        val pin=DevicePinPolicy.normalize(intent.getStringExtra("pin").orEmpty())?:run{finish();return}
        @Suppress("DEPRECATION")
        val network=intent.getParcelableExtra<Network>("network")?:run{finish();return}
        val cm=getSystemService(ConnectivityManager::class.java)
        val ip=LocalDevicePolicy.ipv4(origin.host)?:run{finish();return}
        if(origin.scheme!="https" || localLinks(cm).none{it.network==network && LocalDevicePolicy.sameSubnet(it.local,ip,it.prefix)}){finish();return}
        val root=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL}
        root.addView(Button(this).apply{text="Back";setOnClickListener{finish()}})
        val status=TextView(this).apply{text="Verified device: "+origin.host+" (certificate-pinned mode)"}
        root.addView(status)
        root.addView(Button(this).apply{text="Reload";setOnClickListener{if(!invalid){attempts=0;web?.reload()}}})
        root.addView(Button(this).apply{text="Forget approved certificate";setOnClickListener{
            getSharedPreferences("approved_device_pins",MODE_PRIVATE).edit().remove(PinnedOrigin.key(origin)).apply();finish()
        }})
        setContentView(root)
        try{
            if(Build.VERSION.SDK_INT>=28 && !directoryReady){WebView.setDataDirectorySuffix("pinnedweb");directoryReady=true}
            val bridge=PinnedLoopback(network,origin,pin){reason->runOnUiThread{
                if(!invalid && !isFinishing && !isDestroyed){
                    invalid=true;status.text=reason;web?.stopLoading();web?.visibility=android.view.View.GONE;proxy?.close()
                }
            }}
            proxy=bridge
            val view=WebView(this);web=view
            view.settings.apply{
                javaScriptEnabled=true;domStorageEnabled=true;allowFileAccess=false;allowContentAccess=false
                javaScriptCanOpenWindowsAutomatically=false;setSupportMultipleWindows(false)
                mixedContentMode=WebSettings.MIXED_CONTENT_NEVER_ALLOW;cacheMode=WebSettings.LOAD_NO_CACHE
                if(Build.VERSION.SDK_INT>=26)safeBrowsingEnabled=true
            }
            if(Build.VERSION.SDK_INT>=24)ServiceWorkerController.getInstance().serviceWorkerWebSettings.blockNetworkLoads=true
            val cmgr=CookieManager.getInstance()
            cmgr.setAcceptThirdPartyCookies(view,false)
            fun allowed(url:String)=PinnedOrigin.localAllowed(url,bridge.port)
            fun blocked()=WebResourceResponse("text/plain","UTF-8",403,"Blocked",emptyMap(),ByteArrayInputStream(ByteArray(0)))
            view.webChromeClient=object:WebChromeClient(){override fun onPermissionRequest(request:PermissionRequest){request.deny()}}
            view.webViewClient=object:WebViewClient(){
                override fun shouldOverrideUrlLoading(v:WebView,r:WebResourceRequest)=invalid || !allowed(r.url.toString())
                override fun shouldInterceptRequest(v:WebView,r:WebResourceRequest):WebResourceResponse? =
                    if(allowed(r.url.toString()))null else blocked()
                override fun onReceivedSslError(v:WebView,h:SslErrorHandler,e:SslError){h.cancel()}
                override fun onReceivedHttpAuthRequest(v:WebView,h:HttpAuthHandler,host:String,realm:String){
                    if(invalid || host!="127.0.0.1" || attempts>=3){h.cancel();return}
                    auth?.cancel();dialog?.dismiss();auth=h
                    val fields=LinearLayout(this@PinnedDeviceActivity).apply{orientation=LinearLayout.VERTICAL}
                    val user=EditText(this@PinnedDeviceActivity).apply{hint="Camera username";isSaveEnabled=false}
                    val pass=EditText(this@PinnedDeviceActivity).apply{hint="Camera password";inputType=129;isSaveEnabled=false}
                    fields.addView(user);fields.addView(pass)
                    dialog=AlertDialog.Builder(this@PinnedDeviceActivity).setTitle("Device login").setView(fields)
                        .setPositiveButton("Sign in"){_,_->if(auth===h){auth=null;attempts++;h.proceed(user.text.toString(),pass.text.toString());pass.text.clear()}}
                        .setNegativeButton("Cancel"){_,_->if(auth===h){auth=null;h.cancel()}}
                        .setOnCancelListener{if(auth===h){auth=null;h.cancel()}}.show()
                }
            }
            root.addView(view,LinearLayout.LayoutParams(-1,0,1f))
            cmgr.removeAllCookies{
                if(!isFinishing && !isDestroyed)cmgr.setCookie(bridge.base,bridge.cookie+"; Path=/; HttpOnly; SameSite=Strict"){
                    if(!isFinishing && !isDestroyed && it==true){
                        val path=origin.rawPath.takeUnless{p->p.isNullOrEmpty()}?:"/"
                        view.loadUrl(bridge.base+path+(origin.rawQuery?.let{q->"?"+q}?:""))
                    }else status.text="Could not create isolated browser session."
                }
            }
        }catch(e:Exception){status.text="Could not start certificate-pinned browser.";proxy?.close()}
    }
    override fun onDestroy(){
        invalid=true;auth?.cancel();auth=null;dialog?.dismiss()
        web?.let{it.stopLoading();(it.parent as? android.view.ViewGroup)?.removeView(it);it.destroy()};web=null
        proxy?.close();proxy=null
        if(directoryReady)CookieManager.getInstance().removeAllCookies(null)
        super.onDestroy()
    }
}
''')

# Retain the existing independently verified fingerprint prompt. Replace browser
# handoff with the separate native TLS-backed browser. Never call SSL proceed.
verifier=src/'DeviceCertificateVerifier.kt'
s=verifier.read_text()
s=s.replace('After verification, open the device in your external browser. The browser may still show a certificate warning; AItronics does not disable it.','After verification, AItronics opens its isolated certificate-pinned device browser.')
start=s.index('                            AlertDialog.Builder(activity).setTitle("Fingerprint verified")')
end=s.index('\n                        }',start)
s=s[:start]+'''                            activity.getSharedPreferences("approved_device_pins",Activity.MODE_PRIVATE).edit()
                                .putString(PinnedOrigin.key(origin),expected).apply()
                            launchPinned(activity,network,origin,expected)'''+s[end:]
s=s.replace('    fun offer(activity:Activity,network:Network?,origin:URI,error:SslError){','''    private fun launchPinned(activity:Activity,network:Network,origin:URI,pin:String){
        runCatching{activity.startActivity(Intent(activity,PinnedDeviceActivity::class.java).apply{
            putExtra("url",origin.toASCIIString());putExtra("network",network);putExtra("pin",pin)
        })}.onFailure{AlertDialog.Builder(activity).setMessage("Unable to open pinned browser.").setPositiveButton("OK",null).show()}
    }

    fun offer(activity:Activity,network:Network?,origin:URI,error:SslError){''')
s=s.replace('        val input=EditText(activity).apply{','''        val saved=activity.getSharedPreferences("approved_device_pins",Activity.MODE_PRIVATE)
            .getString(PinnedOrigin.key(origin),null)
        if(saved!=null && DevicePinPolicy.matches(saved,actual)){
            Thread{
                val ok=verify(network,origin,saved)
                activity.runOnUiThread{
                    if(!activity.isFinishing && !activity.isDestroyed){
                        if(ok)launchPinned(activity,network,origin,saved)
                        else AlertDialog.Builder(activity).setMessage("Saved device certificate could not be verified. Connection blocked.").setPositiveButton("OK",null).show()
                    }
                }
            }.start();return
        }
        val input=EditText(activity).apply{''')
verifier.write_text(s)
(tests/'PinnedOriginTest.kt').write_text(r'''package com.aitronics.cctv
import org.junit.Test
import org.junit.Assert.*
import java.net.URI
class PinnedOriginTest {
    private val origin=URI("https://192.168.1.102:8443/")
    @Test fun staysOnExactDevice(){
        assertEquals("https://192.168.1.102:8443/login",PinnedOrigin.remote(origin,"/login").toString())
        for(path in listOf("//192.168.1.5/","https://8.8.8.8/","/a\\b","/a#x"))
            assertNull(path,PinnedOrigin.remote(origin,path))
        assertEquals("/home",PinnedOrigin.localPath(origin,origin,"https://192.168.1.102:8443/home"))
        assertNull(PinnedOrigin.localPath(origin,origin,"https://192.168.1.102/home"))
        assertNull(PinnedOrigin.localPath(origin,origin,"https://8.8.8.8/"))
    }
    @Test fun isolatedLocalOrigin(){
        assertTrue(PinnedOrigin.localAllowed("http://127.0.0.1:12345/login",12345))
        assertFalse(PinnedOrigin.localAllowed("http://127.0.0.1:12346/",12345))
        assertFalse(PinnedOrigin.localAllowed("http://192.168.1.102:12345/",12345))
        assertNotEquals(PinnedOrigin.key(origin),PinnedOrigin.key(URI("https://192.168.1.102/")))
    }
}
''')
