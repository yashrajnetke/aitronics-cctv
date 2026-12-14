from pathlib import Path
import sys,re
root=Path(sys.argv[1])
src=root/'app/src/main/java/com/aitronics/cctv'
tests=root/'app/src/test/java/com/aitronics/cctv'
def change(p,a,b):
    s=p.read_text()
    assert s.count(a)==1,(p,a,s.count(a))
    p.write_text(s.replace(a,b))
change(root/'app/build.gradle.kts','versionCode = 28\n        versionName = "0.2.26"','versionCode = 29\n        versionName = "0.2.27"')
main=src/'MainActivity.kt'
s=main.read_text().replace('"0.2.26",R.drawable.ui_info','"0.2.27",R.drawable.ui_info').replace('"AItronics 0.2.26"','"AItronics 0.2.27"')
a=s.index('    private fun addDevice() {')
b=s.index('    private fun showDiscoveryOptions(',a)
s=s[:a]+r'''    private fun addDevice() {
        startActivityForResult(Intent(this,LocalDevicesActivity::class.java),2714)
    }

    private fun handleEasySetupResult(result:Int,data:Intent?){
        if(result!=android.app.Activity.RESULT_OK)return
        window.decorView.post {
            if(isFinishing || isDestroyed)return@post
            if(data?.getBooleanExtra("advanced",false)==true){
                showDiscoveryOptions("Choose an advanced camera connection method.")
                return@post
            }
            val ip=data?.getStringExtra("cameraIp")?:return@post
            val name=data.getStringExtra("cameraName").orEmpty().ifBlank{"Camera"}
            val service=data.getStringExtra("cameraService")
            val numeric=LocalDevicePolicy.ipv4(ip)?:return@post
            val cm=getSystemService(android.net.ConnectivityManager::class.java)
            val link=localLinks(cm).firstOrNull{LocalDevicePolicy.sameSubnet(it.local,numeric,it.prefix)}?:return@post
            val device=LanDiscovery.Device(ip,name,service)
            val saved=cameras.filter{runCatching{java.net.URI(it.address).host==ip}.getOrDefault(false)}
            if(saved.size==1)connectDialog(saved[0])
            else if(saved.size>1)AlertDialog.Builder(this).setTitle("Choose camera stream")
                .setItems(saved.map{it.name}.toTypedArray()){_,i->connectDialog(saved[i])}.setNegativeButton("Cancel",null).show()
            else resolveDiscoveredCamera(device,link.network)
        }
    }

'''+s[b:]
m=re.search(r'override\s+fun\s+onActivityResult\s*\(\s*(\w+)\s*:\s*Int\s*,\s*(\w+)\s*:\s*Int\s*,\s*(\w+)\s*:\s*(?:android\.content\.)?Intent\?\s*\)\s*(?::\s*Unit\s*)?\{',s)
if m:
    q,r,d=m.groups()
    s=s[:m.end()]+f'\n        if({q}==2714){{handleEasySetupResult({r},{d});return}}\n'+s[m.end():]
else:
    assert 'fun onActivityResult(' not in s, 'Unexpected activity result implementation'
    i=s.index('    private fun handleEasySetupResult(')
    s=s[:i]+'''    override fun onActivityResult(requestCode:Int,resultCode:Int,data:Intent?){
        super.onActivityResult(requestCode,resultCode,data)
        if(requestCode==2714)handleEasySetupResult(resultCode,data)
    }

'''+s[i:]
main.write_text(s)

(src/'EasySetupPolicy.kt').write_text(r'''package com.aitronics.cctv
import java.net.URI

object EasySetupPolicy {
    fun preferred(urls:List<String>):List<String> = urls.distinct().sortedWith(
        compareBy<String>{if(LocalDevicePolicy.parse(it)?.scheme=="https")0 else 1}
            .thenBy{LocalDevicePolicy.parse(it)?.let{u->if(LocalDevicePolicy.port(u) in listOf(80,443))0 else 1}?:2}
            .thenBy{LocalDevicePolicy.parse(it)?.let(LocalDevicePolicy::port)?:65536}
    )
    fun displayName(raw:String?,fallback:String):String =
        raw.orEmpty().filterNot{it.isISOControl() || Character.getType(it)==Character.FORMAT.toInt()}
            .trim().take(70).ifBlank{fallback}
    fun isHttpResponse(line:String):Boolean = Regex("^HTTP/1\\.[01] [1-5][0-9][0-9]( .*)?$").matches(line)
}
''')

(src/'EasyDeviceDiscovery.kt').write_text(r'''package com.aitronics.cctv
import android.net.Network
import java.io.ByteArrayOutputStream
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Socket
import java.security.SecureRandom
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import javax.net.ssl.*

internal object EasyDeviceDiscovery {
    private fun socket(link:LocalLink,host:Long,port:Int):Socket{
        val address=InetAddress.getByAddress(ByteArray(4){i->((host shr (24-8*i)) and 255).toByte()})
        val s=link.network.socketFactory.createSocket()
        try{s.connect(InetSocketAddress(address,port),400);s.soTimeout=900;return s}
        catch(e:Exception){runCatching{s.close()};throw e}
    }
    // Discovery sends no credentials. TLS discovery deliberately rejects the
    // certificate after detecting it; actual access uses the existing trust flow.
    private fun tls(link:LocalLink,host:Long,port:Int):Boolean{
        var presented=false
        val reject=object:X509TrustManager{
            override fun getAcceptedIssuers():Array<X509Certificate> = emptyArray()
            override fun checkClientTrusted(c:Array<X509Certificate>?,a:String?){throw CertificateException("Discovery only")}
            override fun checkServerTrusted(c:Array<X509Certificate>?,a:String?){
                presented=!c.isNullOrEmpty()
                throw CertificateException("Discovery only; no certificate trusted")
            }
        }
        runCatching{
            socket(link,host,port).use{plain->
                val context=SSLContext.getInstance("TLS")
                context.init(null,arrayOf<TrustManager>(reject),SecureRandom())
                (context.socketFactory.createSocket(plain,LocalDevicePolicy.ip(host),port,true) as SSLSocket).use{ssl->
                    ssl.soTimeout=900
                    ssl.startHandshake()
                }
            }
        }
        return presented
    }
    private fun http(link:LocalLink,host:Long,port:Int):Boolean=runCatching{
        socket(link,host,port).use{s->
            val ip=LocalDevicePolicy.ip(host)
            s.getOutputStream().apply{
                write(("HEAD / HTTP/1.1\r\nHost: "+ip+":"+port+"\r\nConnection: close\r\n\r\n").toByteArray(Charsets.US_ASCII));flush()
            }
            val input=s.getInputStream()
            val line=ByteArrayOutputStream()
            val deadline=System.nanoTime()+1_200_000_000L
            while(line.size()<256 && System.nanoTime()<deadline){
                val b=input.read()
                if(b<0 || b==10)break
                line.write(b)
            }
            EasySetupPolicy.isHttpResponse(line.toString("US-ASCII").trimEnd('\r'))
        }
    }.getOrDefault(false)
    fun probe(link:LocalLink,host:Long,cancelled:()->Boolean):List<String>{
        if(!LocalDevicePolicy.privateIp(host) || !LocalDevicePolicy.sameSubnet(link.local,host,link.prefix))return emptyList()
        val urls=mutableListOf<String>()
        for(port in listOf(443,80,8443,8080)){
            if(cancelled() || Thread.currentThread().isInterrupted)break
            if(!runCatching{socket(link,host,port).close();true}.getOrDefault(false))continue
            if(cancelled())break
            val firstTls=port==443 || port==8443
            val scheme=if(firstTls){
                if(tls(link,host,port))"https" else if(!cancelled() && http(link,host,port))"http" else null
            }else{
                if(http(link,host,port))"http" else if(!cancelled() && tls(link,host,port))"https" else null
            }
            if(scheme!=null)urls.add(scheme+"://"+LocalDevicePolicy.ip(host)+":"+port+"/")
        }
        return EasySetupPolicy.preferred(urls)
    }
}
''')

# Retain shared network helper and the existing manual and secure web-opening paths.
p=src/'LocalDevicesActivity.kt'
old=p.read_text()
prefix=old[:old.index('class LocalDevicesActivity:Activity(){')]
prefix=prefix.replace('import java.util.concurrent.Future','import java.util.concurrent.Future\nimport java.util.concurrent.ExecutorCompletionService\nimport java.util.concurrent.TimeUnit\nimport android.graphics.Color\nimport android.graphics.Typeface\nimport android.graphics.drawable.GradientDrawable\nimport android.view.View\nimport android.view.Gravity\nimport android.provider.Settings')
prefix=prefix.replace('if(caps==null || (!caps.hasTransport','if(caps==null || caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN) || (!caps.hasTransport')
suffix=old[old.index('    private fun manual(){'):old.index('    override fun onStop(){')]
suffix=suffix.replace('message.text="Address is not on a directly connected Wi-Fi/Ethernet subnet."','message.text="This device is not on your connected Wi-Fi. Check the connection."')
# Do not lose the originally selected Wi-Fi on dual-network devices.
suffix=suffix.replace('val link=localLinks(cm).firstOrNull{LocalDevicePolicy.sameSubnet(it.local,host,it.prefix)}','val links=localLinks(cm)\n        val link=links.firstOrNull{it.network==selectedNetwork && LocalDevicePolicy.sameSubnet(it.local,host,it.prefix)}\n            ?:links.firstOrNull{LocalDevicePolicy.sameSubnet(it.local,host,it.prefix)}')
p.write_text(prefix+r'''class LocalDevicesActivity:Activity(){
    private data class Found(val ip:String,val urls:List<String>,val camera:LanDiscovery.Device?)
    private lateinit var cm:ConnectivityManager
    private lateinit var message:TextView
    private lateinit var results:LinearLayout
    private lateinit var scan:Button
    private lateinit var stop:Button
    private lateinit var progress:ProgressBar
    private lateinit var advancedPanel:LinearLayout
    private val executor=Executors.newSingleThreadExecutor()
    @Volatile private var generation=0
    private var task:Future<*>?=null
    private var selectedNetwork:Network?=null
    private var advanced=false
    private val found=linkedMapOf<String,Found>()
    private var cameraNames=emptyMap<String,LanDiscovery.Device>()
    private val blue=0xff2354d3.toInt()
    private val navy=0xff142138.toInt()
    private val muted=0xff64748b.toInt()
    private val bg=0xfff2f5fa.toInt()
    private fun dp(n:Int)=(n*resources.displayMetrics.density+0.5f).toInt()
    private fun rounded(color:Int,r:Int)=GradientDrawable().apply{setColor(color);cornerRadius=dp(r).toFloat()}
    private fun button(label:String,primary:Boolean=false,action:()->Unit)=Button(this).apply{
        text=label;isAllCaps=false;minHeight=dp(48);minimumHeight=dp(48)
        setTextColor(if(primary)Color.WHITE else blue)
        background=android.graphics.drawable.RippleDrawable(android.content.res.ColorStateList.valueOf(0x332354d3),
            rounded(if(primary)blue else Color.WHITE,14),null)
        setPadding(dp(12),dp(8),dp(12),dp(8))
        setOnClickListener{action()}
    }
    private fun text(value:String,size:Float,color:Int=navy,bold:Boolean=false)=TextView(this).apply{
        text=value;textSize=size;setTextColor(color)
        if(bold)setTypeface(null,Typeface.BOLD)
    }
    private fun LinearLayout.space(n:Int){addView(View(this@LocalDevicesActivity),LinearLayout.LayoutParams(1,dp(n)))}
    override fun onCreate(state:Bundle?){
        super.onCreate(state)
        cm=getSystemService(ConnectivityManager::class.java)
        val root=DeviceLoginUi(this).root().apply{setBackgroundColor(bg)}
        val scroll=ScrollView(this).apply{isFillViewport=true}
        val body=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL;setPadding(dp(16),dp(12),dp(16),dp(20))}
        scroll.addView(body);root.addView(scroll,LinearLayout.LayoutParams(-1,0,1f))
        val bar=LinearLayout(this).apply{orientation=LinearLayout.HORIZONTAL;gravity=Gravity.CENTER_VERTICAL}
        bar.addView(button("Back"){finish()})
        bar.addView(text("Find devices",22f,navy,true),LinearLayout.LayoutParams(0,-2,1f).apply{marginStart=dp(12)})
        body.addView(bar);body.space(16)
        val intro=LinearLayout(this).apply{
            orientation=LinearLayout.VERTICAL;background=rounded(Color.WHITE,20);setPadding(dp(16),dp(16),dp(16),dp(16))
        }
        intro.addView(text("Connect automatically",21f,navy,true))
        intro.space(6)
        intro.addView(text("Connect your phone to the same Wi-Fi as your camera or device. Select it when it appears.",14f,muted))
        intro.space(12)
        message=text("Ready to find devices on your Wi-Fi.",14f)
        intro.addView(message)
        progress=ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal).apply{
            max=100;progressTintList=android.content.res.ColorStateList.valueOf(blue);visibility=View.GONE
        }
        intro.addView(progress,LinearLayout.LayoutParams(-1,dp(5)).apply{topMargin=dp(8)})
        intro.space(8)
        scan=button("Find devices",true){startScan()}
        intro.addView(scan)
        stop=button("Stop search"){cancelScan();message.text="Search stopped.";render()}
        stop.visibility=View.GONE;intro.addView(stop)
        intro.addView(button("Wi-Fi settings"){startActivity(Intent(Settings.ACTION_WIFI_SETTINGS))})
        body.addView(intro);body.space(16)
        body.addView(text("Available devices",19f,navy,true));body.space(8)
        results=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL}
        body.addView(results)
        val more=button("Advanced settings"){
            advanced=!advanced
            advancedPanel.visibility=if(advanced)View.VISIBLE else View.GONE
            render()
        }
        body.space(12);body.addView(more)
        advancedPanel=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL;visibility=View.GONE}
        advancedPanel.addView(button("Enter IP address / port / URL"){manual()})
        advancedPanel.addView(button("Manual camera setup (RTSP / PoE)"){
            setResult(RESULT_OK,Intent().putExtra("advanced",true));finish()
        })
        advancedPanel.addView(text("Automatic search checks the current local IPv4 subnet (up to 254 addresses) and common web ports. Only use it on networks you are allowed to access.",12f,muted))
        body.addView(advancedPanel)
        setContentView(root);root.requestApplyInsets()
        render()
        // Opening Add Device is the deliberate user action that starts a local search.
        if(state==null)root.post{if(!isFinishing && !isDestroyed)startScan()}
    }
    private fun cancelScan(){
        generation++;task?.cancel(true);task=null
        if(::scan.isInitialized)scan.isEnabled=true
        if(::stop.isInitialized)stop.visibility=View.GONE
        if(::progress.isInitialized)progress.visibility=View.GONE
    }
    private fun startScan(){
        cancelScan()
        val link=localLinks(cm).firstOrNull()
        if(link==null){message.text="Connect to Wi-Fi, then tap Find devices.";return}
        selectedNetwork=link.network
        val current=generation
        val hosts=LocalDevicePolicy.candidates(link.local,link.prefix)
        if(hosts.isEmpty()){message.text="No other local addresses available.";return}
        found.clear();cameraNames=emptyMap();render()
        scan.isEnabled=false;stop.visibility=View.VISIBLE;progress.visibility=View.VISIBLE;progress.progress=0
        message.text="Looking for devices…"
        task=executor.submit{
            val workers=Executors.newFixedThreadPool(20)
            val discovery=Executors.newSingleThreadExecutor()
            try{
                val onvif=discovery.submit<List<LanDiscovery.Device>>{
                    runCatching{LanDiscovery.discover{link.network.bindSocket(it)}}.getOrDefault(emptyList())
                }
                val completion=ExecutorCompletionService<Pair<Long,List<String>>>(workers)
                for(host in hosts)completion.submit(java.util.concurrent.Callable{
                    host to EasyDeviceDiscovery.probe(link,host){generation!=current}
                })
                // ONVIF runs concurrently. The bounded scan continues while names arrive.
                val names=runCatching{onvif.get(5,TimeUnit.SECONDS)}.getOrDefault(emptyList())
                    .filter{d->LocalDevicePolicy.ipv4(d.ip)?.let{LocalDevicePolicy.sameSubnet(link.local,it,link.prefix)}==true}
                    .associateBy{it.ip}
                runOnUiThread{
                    if(generation==current && !isFinishing){
                        cameraNames=names
                        for((ip,cam) in names)found[ip]=Found(ip,emptyList(),cam)
                        render()
                    }
                }
                var done=0
                val deadline=System.nanoTime()+65_000_000_000L
                while(done<hosts.size && generation==current && System.nanoTime()<deadline){
                    val job=completion.poll(300,TimeUnit.MILLISECONDS)?:continue
                    val (host,urls)=job.get();done++
                    val ip=LocalDevicePolicy.ip(host)
                    val percentage=done*100/hosts.size
                    runOnUiThread{
                        if(generation==current && !isFinishing){
                            progress.progress=percentage
                            if(urls.isNotEmpty()){
                                found[ip]=Found(ip,urls,cameraNames[ip]);render()
                            }
                            message.text=if(found.isEmpty())"Looking for devices…" else "Found "+found.size+" device(s). Searching…"
                        }
                    }
                }
                val complete=done==hosts.size
                runOnUiThread{
                    if(generation==current && !isFinishing){
                        scan.isEnabled=true;scan.text="Search again";stop.visibility=View.GONE;progress.visibility=View.GONE
                        message.text=if(found.isEmpty())"No compatible devices found. Check Wi-Fi and device power."
                            else if(complete)"Found "+found.size+" device(s). Tap Open to connect."
                            else "Search ended. Showing devices found so far."
                        render()
                    }
                }
            }catch(e:Exception){
                runOnUiThread{if(generation==current && !isFinishing){
                    scan.isEnabled=true;stop.visibility=View.GONE;progress.visibility=View.GONE
                    message.text="Search interrupted. Try again."
                }}
            }finally{workers.shutdownNow();discovery.shutdownNow()}
        }
    }
    private fun render(){
        results.removeAllViews()
        if(found.isEmpty()){
            results.addView(text("Discovered devices will appear here.",14f,muted));return
        }
        found.values.forEachIndexed{index,item->
            val card=LinearLayout(this).apply{
                orientation=LinearLayout.VERTICAL;background=rounded(Color.WHITE,16);setPadding(dp(14),dp(12),dp(14),dp(12))
            }
            val row=LinearLayout(this).apply{orientation=LinearLayout.HORIZONTAL;gravity=Gravity.CENTER_VERTICAL}
            val labels=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL}
            val title=EasySetupPolicy.displayName(item.camera?.name,if(item.camera!=null)"Camera "+(index+1) else "Device "+(index+1))
            labels.addView(text(title,16f,navy,true))
            labels.addView(text(if(item.camera!=null)"Camera" else "Local web device",13f,muted))
            if(advanced)labels.addView(text(item.ip,12f,muted))
            row.addView(labels,LinearLayout.LayoutParams(0,-2,1f))
            row.addView(button("Open",true){
                if(item.urls.isNotEmpty())open(EasySetupPolicy.preferred(item.urls).first())
                else live(item)
            })
            card.addView(row)
            if(item.camera!=null && item.urls.isNotEmpty())card.addView(button("Live view"){live(item)})
            if(advanced && item.urls.size>1)card.addView(button("Other connection options"){
                val urls=EasySetupPolicy.preferred(item.urls)
                AlertDialog.Builder(this).setTitle("Connection options").setItems(urls.toTypedArray()){_,i->open(urls[i])}
                    .setNegativeButton("Cancel",null).show()
            })
            results.addView(card,LinearLayout.LayoutParams(-1,-2).apply{bottomMargin=dp(10)})
        }
    }
    private fun live(item:Found){
        val cam=item.camera?:return
        setResult(RESULT_OK,Intent().putExtra("cameraIp",cam.ip).putExtra("cameraName",cam.name).putExtra("cameraService",cam.service))
        finish()
    }
'''+suffix+r'''
    override fun onStop(){cancelScan();super.onStop()}
    override fun onDestroy(){cancelScan();executor.shutdownNow();super.onDestroy()}
}
''')

(tests/'EasySetupPolicyTest.kt').write_text(r'''package com.aitronics.cctv
import org.junit.Test
import org.junit.Assert.*
class EasySetupPolicyTest {
    @Test fun prefersEncryptedStandardEndpoint(){
        val urls=listOf("http://192.168.1.102:80/","https://192.168.1.102:8443/","https://192.168.1.102:443/")
        assertEquals(listOf(urls[2],urls[1],urls[0]),EasySetupPolicy.preferred(urls))
    }
    @Test fun validatesHttpResponse(){
        assertTrue(EasySetupPolicy.isHttpResponse("HTTP/1.1 405 Method Not Allowed"))
        assertTrue(EasySetupPolicy.isHttpResponse("HTTP/1.0 401 Unauthorized"))
        assertFalse(EasySetupPolicy.isHttpResponse("SSH-2.0-test"))
        assertFalse(EasySetupPolicy.isHttpResponse("HTTP/1.1 999 bogus"))
    }
    @Test fun labelsHaveFallback(){
        assertEquals("Device 1",EasySetupPolicy.displayName(null,"Device 1"))
        assertEquals("Camera A",EasySetupPolicy.displayName("Camera A","Device 1"))
    }
}
''')
assert 'startActivityForResult(Intent(this,LocalDevicesActivity::class.java),2714)' in main.read_text()
assert 'DeviceLoginUi(this).root()' in p.read_text()
assert 'DeviceCertificateVerifier.openApproved' in (src/'LocalDeviceWebActivity.kt').read_text()
print('Easy setup default, protocol discovery, ONVIF identification and advanced fallback implemented.')
