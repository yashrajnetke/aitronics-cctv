from pathlib import Path
import sys
root=Path(sys.argv[1])
src=root/'app/src/main/java/com/aitronics/cctv'
tests=root/'app/src/test/java/com/aitronics/cctv'
def change(p,a,b):
    s=p.read_text()
    assert s.count(a)==1,(p,a,s.count(a))
    p.write_text(s.replace(a,b))
change(root/'app/build.gradle.kts','versionCode = 22\n        versionName = "0.2.20"','versionCode = 23\n        versionName = "0.2.21"')
main=src/'MainActivity.kt'
main.write_text(main.read_text().replace('"0.2.20",R.drawable.ui_info','"0.2.21",R.drawable.ui_info').replace('"AItronics 0.2.20"','"AItronics 0.2.21"'))
change(main,'    private fun addDevice() { discoverDevices() }','''    private fun addDevice() {
        AlertDialog.Builder(this).setTitle("Add device")
            .setItems(arrayOf("Discover CCTV cameras","Local Wi-Fi devices")) { _, index ->
                if(index==0) discoverDevices()
                else startActivity(Intent(this, LocalDevicesActivity::class.java))
            }.setNegativeButton("Cancel",null).show()
    }''')
change(root/'app/src/main/AndroidManifest.xml','        <activity android:name=".CameraWebActivity" android:exported="false" android:process=":cameraweb" />','''        <activity android:name=".CameraWebActivity" android:exported="false" android:process=":cameraweb" />
        <activity android:name=".LocalDevicesActivity" android:exported="false" />
        <activity android:name=".LocalDeviceWebActivity" android:exported="false" android:process=":localdeviceweb" />''')
(src/'LocalDevicePolicy.kt').write_text('''package com.aitronics.cctv
import java.net.URI
object LocalDevicePolicy {
    fun ipv4(s:String):Long? {
        val parts=s.split('.')
        if(parts.size!=4)return null
        var n=0L
        for(p in parts){
            if(p.isEmpty() || p.length>3 || p.any{it !in '0'..'9'} || (p.length>1 && p[0]=='0'))return null
            val v=p.toIntOrNull()?:return null
            if(v !in 0..255)return null
            n=(n shl 8) or v.toLong()
        }
        return n
    }
    fun ip(n:Long)=listOf(24,16,8,0).joinToString("."){((n shr it) and 255).toString()}
    fun privateIp(n:Long):Boolean {
        val a=n shr 24; val b=(n shr 16) and 255
        return a==10L || (a==172L && b in 16L..31L) || (a==192L && b==168L) || (a==169L && b==254L)
    }
    fun sameSubnet(a:Long,b:Long,prefix:Int):Boolean =
        prefix in 1..32 && (a shr (32-prefix))==(b shr (32-prefix))
    fun candidates(local:Long,prefix:Int):List<Long> {
        if(prefix !in 1..32 || !privateIp(local))return emptyList()
        val scanPrefix=maxOf(prefix,24)
        val base=(local shr (32-scanPrefix)) shl (32-scanPrefix)
        val count=1L shl (32-scanPrefix)
        return (base until base+count).filter {
            it!=local && privateIp(it) && (prefix>=31 || (it!=base && it!=base+count-1))
        }
    }
    fun parse(raw:String):URI?=runCatching{
        val value=raw.trim()
        val u=URI(if(value.contains("://"))value else "https://$value")
        val host=u.host?:return null
        val n=ipv4(host)?:return null
        if(!privateIp(n) || u.rawUserInfo!=null || u.scheme !in listOf("https","http") ||
            (u.port!=-1 && u.port !in 1..65535))return null
        u
    }.getOrNull()
    fun port(u:URI)=if(u.port!=-1)u.port else if(u.scheme=="https")443 else 80
    fun allowed(raw:String,origin:URI):Boolean {
        if(!raw.startsWith("https://") && !raw.startsWith("http://"))return false
        val u=parse(raw)?:return false
        return u.scheme==origin.scheme && u.host==origin.host && port(u)==port(origin)
    }
}
''')
(src/'LocalDevicesActivity.kt').write_text('''package com.aitronics.cctv
import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.os.Bundle
import android.widget.*
import java.net.Inet4Address
import java.net.InetAddress
import java.net.InetSocketAddress
import java.util.concurrent.Executors
import java.util.concurrent.Future

internal data class LocalLink(val network:Network,val local:Long,val prefix:Int)
internal fun localLinks(cm:ConnectivityManager):List<LocalLink> =
    (listOfNotNull(cm.activeNetwork)+cm.allNetworks.toList()).distinct().flatMap { n ->
        val caps=cm.getNetworkCapabilities(n)
        if(caps==null || (!caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) &&
            !caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET)))emptyList()
        else cm.getLinkProperties(n)?.linkAddresses.orEmpty().mapNotNull { address ->
            if(address.address !is Inet4Address)null else
                LocalDevicePolicy.ipv4(address.address.hostAddress.orEmpty())?.takeIf{
                    LocalDevicePolicy.privateIp(it)
                }?.let { LocalLink(n,it,address.prefixLength) }
        }
    }
class LocalDevicesActivity:Activity(){
    private lateinit var cm:ConnectivityManager
    private lateinit var message:TextView
    private lateinit var results:LinearLayout
    private lateinit var scan:Button
    private val executor=Executors.newSingleThreadExecutor()
    @Volatile private var generation=0
    private var task:Future<*>?=null
    private fun dp(n:Int)=(n*resources.displayMetrics.density+0.5f).toInt()
    private fun button(label:String,action:()->Unit)=Button(this).apply{
        text=label;isAllCaps=false;setOnClickListener{action()}
    }
    override fun onCreate(state:Bundle?){
        super.onCreate(state)
        cm=getSystemService(ConnectivityManager::class.java)
        val root=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL;setPadding(dp(16),dp(16),dp(16),dp(16))}
        root.addView(button("Back"){finish()})
        root.addView(TextView(this).apply{text="Local Wi-Fi devices";textSize=24f})
        message=TextView(this).apply{text="Find web ports on your own local network. Only scan devices you are authorized to access."}
        root.addView(message)
        scan=button("Discover web devices"){startScan()}
        root.addView(scan)
        root.addView(button("Enter IP / port / URL"){manual()})
        root.addView(button("Cancel scan"){cancelScan();message.text="Scan cancelled."})
        results=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL}
        root.addView(ScrollView(this).apply{addView(results)},LinearLayout.LayoutParams(-1,0,1f))
        setContentView(root)
    }
    private fun cancelScan(){
        generation++;task?.cancel(true);task=null
        if(::scan.isInitialized)scan.isEnabled=true
    }
    private fun startScan(){
        val link=localLinks(cm).firstOrNull()
        if(link==null){message.text="Connect to Wi-Fi or Ethernet first.";return}
        cancelScan()
        val current=generation
        val hosts=LocalDevicePolicy.candidates(link.local,link.prefix)
        if(hosts.isEmpty()){message.text="No other IPv4 addresses available. Try manual connection.";return}
        scan.isEnabled=false;results.removeAllViews()
        message.text="Checking "+hosts.size+" addresses. Large networks: current /24 only. Use manual entry for other directly connected addresses."
        task=executor.submit{
            val workers=Executors.newFixedThreadPool(16)
            try{
                val jobs=hosts.map{host->
                    workers.submit<List<String>>{
                        val ip=LocalDevicePolicy.ip(host)
                        val address=InetAddress.getByAddress(ByteArray(4){i->((host shr (24-8*i)) and 255).toByte()})
                        val found=mutableListOf<String>()
                        for(port in listOf(443,80,8443,8080)){
                            if(generation!=current || Thread.currentThread().isInterrupted)break
                            val open=runCatching{
                                link.network.socketFactory.createSocket().use{socket->
                                    socket.connect(InetSocketAddress(address,port),350)
                                };true
                            }.getOrDefault(false)
                            if(open)found.add((if(port==443 || port==8443)"https://" else "http://")+"$ip:$port/")
                        }
                        found
                    }
                }
                var count=0
                for(job in jobs){
                    if(generation!=current || Thread.currentThread().isInterrupted)break
                    for(url in job.get()){
                        count++
                        runOnUiThread{if(generation==current && !isFinishing)results.addView(button(url){open(url)})}
                    }
                }
                val total=count
                runOnUiThread{
                    if(generation==current && !isFinishing){
                        scan.isEnabled=true
                        message.text="Found $total candidate web ports (not verified web services). Tap a result or enter a custom address."
                    }
                }
            }catch(e:Exception){
                runOnUiThread{if(generation==current && !isFinishing){scan.isEnabled=true;message.text="Discovery interrupted. Try again or enter an address."}}
            }finally{workers.shutdownNow()}
        }
    }
    private fun manual(){
        val field=EditText(this).apply{hint="https://192.168.1.20:8443";setSingleLine(true)}
        val dialog=AlertDialog.Builder(this).setTitle("Local device address").setView(field)
            .setPositiveButton("Open",null).setNegativeButton("Cancel",null).create()
        dialog.setOnShowListener{
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener{
                val url=field.text.toString()
                if(LocalDevicePolicy.parse(url)==null){field.error="Enter a private IPv4 address or HTTP(S) URL";return@setOnClickListener}
                dialog.dismiss();open(url)
            }
        };dialog.show()
    }
    private fun open(raw:String){
        val uri=LocalDevicePolicy.parse(raw)?:return
        val host=LocalDevicePolicy.ipv4(uri.host)?:return
        val link=localLinks(cm).firstOrNull{LocalDevicePolicy.sameSubnet(it.local,host,it.prefix)}
        if(link==null){message.text="Address is not on a directly connected Wi-Fi/Ethernet subnet.";return}
        val launch={
            cancelScan()
            startActivity(Intent(this,LocalDeviceWebActivity::class.java).apply{
                putExtra("url",uri.toASCIIString());putExtra("network",link.network)
            })
        }
        if(uri.scheme=="http")AlertDialog.Builder(this).setTitle("Unencrypted HTTP")
            .setMessage("This connection is not encrypted. Do not enter passwords or sensitive information. Use HTTPS if available.")
            .setNegativeButton("Cancel",null).setPositiveButton("Open HTTP"){_,_->launch()}.show()
        else launch()
    }
    override fun onStop(){cancelScan();super.onStop()}
    override fun onDestroy(){cancelScan();executor.shutdownNow();super.onDestroy()}
}
''')
(src/'LocalDeviceWebActivity.kt').write_text('''package com.aitronics.cctv
import android.app.Activity
import android.app.AlertDialog
import android.net.ConnectivityManager
import android.net.Network
import android.net.http.SslError
import android.os.Build
import android.os.Bundle
import android.webkit.*
import android.widget.*
import android.view.View
import android.view.WindowManager
import java.io.ByteArrayInputStream
import java.net.URI

class LocalDeviceWebActivity:Activity(){
    companion object{private var directoryReady=false}
    private var web:WebView?=null
    private lateinit var cm:ConnectivityManager
    private var bound=false
    private lateinit var origin:URI
    private lateinit var message:TextView
    private fun blocked()=WebResourceResponse("text/plain","UTF-8",403,"Blocked",emptyMap(),ByteArrayInputStream(ByteArray(0)))
    override fun onCreate(state:Bundle?){
        super.onCreate(state)
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        origin=LocalDevicePolicy.parse(intent.getStringExtra("url").orEmpty())?:run{finish();return}
        cm=getSystemService(ConnectivityManager::class.java)
        @Suppress("DEPRECATION")
        val network=intent.getParcelableExtra<Network>("network")?:run{finish();return}
        val host=LocalDevicePolicy.ipv4(origin.host)?:run{finish();return}
        if(localLinks(cm).none{it.network==network && LocalDevicePolicy.sameSubnet(it.local,host,it.prefix)}){finish();return}
        val root=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL}
        root.addView(Button(this).apply{text="Back";setOnClickListener{finish()}})
        message=TextView(this).apply{text=origin.toASCIIString()}
        root.addView(message)
        root.addView(Button(this).apply{text="Reload";setOnClickListener{web?.visibility=View.VISIBLE;web?.loadUrl(origin.toASCIIString())}})
        setContentView(root)
        try{
            bound=cm.bindProcessToNetwork(network)
            if(!bound){message.text="Wi-Fi network unavailable.";return}
            if(Build.VERSION.SDK_INT>=28 && !directoryReady){
                WebView.setDataDirectorySuffix("localdeviceweb");directoryReady=true
            }
            if(Build.VERSION.SDK_INT>=24)ServiceWorkerController.getInstance().serviceWorkerWebSettings.blockNetworkLoads=true
            val view=WebView(this);web=view
            view.settings.apply{
                javaScriptEnabled=true;domStorageEnabled=true;allowFileAccess=false;allowContentAccess=false
                javaScriptCanOpenWindowsAutomatically=false;setSupportMultipleWindows(false)
                mixedContentMode=WebSettings.MIXED_CONTENT_NEVER_ALLOW
                if(Build.VERSION.SDK_INT>=26)safeBrowsingEnabled=true
            }
            CookieManager.getInstance().setAcceptThirdPartyCookies(view,false)
            view.webChromeClient=object:WebChromeClient(){
                override fun onPermissionRequest(request:PermissionRequest){request.deny()}
            }
            view.webViewClient=object:WebViewClient(){
                override fun shouldOverrideUrlLoading(v:WebView,r:WebResourceRequest):Boolean =
                    !LocalDevicePolicy.allowed(r.url.toString(),origin)
                override fun shouldInterceptRequest(v:WebView,r:WebResourceRequest):WebResourceResponse? =
                    if(LocalDevicePolicy.allowed(r.url.toString(),origin))null else blocked()
                override fun onPageStarted(v:WebView,url:String?,icon:android.graphics.Bitmap?){
                    if(url==null || !LocalDevicePolicy.allowed(url,origin)){v.stopLoading();message.text="Blocked a different or insecure address."}
                }
                override fun onReceivedSslError(v:WebView,h:SslErrorHandler,e:SslError){
                    h.cancel();v.stopLoading();v.visibility=View.GONE
                    message.text="Invalid or untrusted HTTPS certificate. Configure a trusted certificate matching this IP. Certificate validation cannot be bypassed."
                }
                override fun onReceivedError(v:WebView,r:WebResourceRequest,e:WebResourceError){
                    if(r.isForMainFrame)message.text="Device page unavailable: "+e.description
                }
                override fun onReceivedHttpAuthRequest(v:WebView,h:HttpAuthHandler,host:String,realm:String){
                    if(host!=origin.host || origin.scheme!="https"){h.cancel();return}
                    val fields=LinearLayout(this@LocalDeviceWebActivity).apply{orientation=LinearLayout.VERTICAL}
                    val user=EditText(this@LocalDeviceWebActivity).apply{hint="Username";isSaveEnabled=false}
                    val pass=EditText(this@LocalDeviceWebActivity).apply{hint="Password";inputType=129;isSaveEnabled=false}
                    fields.addView(user);fields.addView(pass)
                    AlertDialog.Builder(this@LocalDeviceWebActivity).setTitle("Device login").setView(fields)
                        .setPositiveButton("Sign in"){_,_->h.proceed(user.text.toString(),pass.text.toString());pass.text.clear()}
                        .setNegativeButton("Cancel"){_,_->h.cancel()}.setOnCancelListener{h.cancel()}.show()
                }
            }
            root.addView(view,LinearLayout.LayoutParams(-1,0,1f));view.loadUrl(origin.toASCIIString())
        }catch(e:Exception){message.text="Could not open local browser. Check Wi-Fi and Android WebView."}
    }
    override fun onPause(){web?.onPause();super.onPause()}
    override fun onResume(){super.onResume();web?.onResume()}
    override fun onDestroy(){
        web?.let{it.stopLoading();(it.parent as? android.view.ViewGroup)?.removeView(it);it.destroy()};web=null
        if(bound)cm.bindProcessToNetwork(null)
        super.onDestroy()
    }
}
''')
(tests/'LocalDevicePolicyTest.kt').write_text('''package com.aitronics.cctv
import org.junit.Test
import org.junit.Assert.*
class LocalDevicePolicyTest {
    @Test fun scopesToConnectedNetwork(){
        val a=LocalDevicePolicy.ipv4("10.2.4.17")!!
        assertEquals(253,LocalDevicePolicy.candidates(a,16).size)
        assertTrue(LocalDevicePolicy.sameSubnet(a,LocalDevicePolicy.ipv4("10.2.5.1")!!,16))
        assertFalse(LocalDevicePolicy.sameSubnet(a,LocalDevicePolicy.ipv4("10.3.5.1")!!,16))
        assertEquals(5,LocalDevicePolicy.candidates(LocalDevicePolicy.ipv4("192.168.1.2")!!,29).size)
    }
    @Test fun handlesPrivateNetworksAndCustomPorts(){
        for(ip in listOf("192.168.5.1","10.4.2.1","172.31.1.9","169.254.1.2"))
            assertNotNull(LocalDevicePolicy.parse("https://$ip:8443/login"))
        val base=LocalDevicePolicy.parse("https://10.2.4.5:8443")!!
        assertTrue(LocalDevicePolicy.allowed("https://10.2.4.5:8443/login",base))
        for(url in listOf("http://10.2.4.5:8443/","https://10.2.4.5:443/","https://10.2.4.6:8443/","https://8.8.8.8/","https://user:pass@10.2.4.5:8443/","file:///etc/passwd"))
            assertFalse(url,LocalDevicePolicy.allowed(url,base))
    }
}
''')
