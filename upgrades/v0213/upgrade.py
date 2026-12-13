from pathlib import Path
import sys
root=Path(sys.argv[1]); src=root/'app/src/main/java/com/aitronics/cctv'; tests=root/'app/src/test/java/com/aitronics/cctv'
main=src/'MainActivity.kt'; poe=src/'PoeCameraActivity.kt'; manifest=root/'app/src/main/AndroidManifest.xml'
def change(path,old,new):
    s=path.read_text(); assert s.count(old)==1,(path,old,s.count(old)); path.write_text(s.replace(old,new))
change(root/'app/build.gradle.kts','versionCode = 14\n        versionName = "0.2.12"','versionCode = 15\n        versionName = "0.2.13"')
main.write_text(main.read_text().replace('"0.2.12",R.drawable.ui_info','"0.2.13",R.drawable.ui_info').replace('"AItronics 0.2.12"','"AItronics 0.2.13"'))
change(manifest,'    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />','    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />\n    <uses-permission android:name="android.permission.CHANGE_NETWORK_STATE" />')
change(manifest,'        <activity android:name=".PoeCameraActivity" android:exported="false" />','        <activity android:name=".PoeCameraActivity" android:exported="false" />\n        <activity android:name=".CameraWebActivity" android:exported="false" android:process=":cameraweb" />')
# Explicit, scoped opt-in to system-installed trust anchors for the default camera only.
change(manifest,'android:usesCleartextTraffic="true"','android:usesCleartextTraffic="true" android:networkSecurityConfig="@xml/camera_network_security"')
xml=root/'app/src/main/res/xml'; xml.mkdir(exist_ok=True)
(xml/'camera_network_security.xml').write_text('''<?xml version="1.0" encoding="utf-8"?>
<network-security-config>
    <base-config cleartextTrafficPermitted="true">
        <trust-anchors><certificates src="system"/></trust-anchors>
    </base-config>
    <domain-config cleartextTrafficPermitted="true">
        <domain includeSubdomains="false">192.168.1.88</domain>
        <trust-anchors><certificates src="system"/><certificates src="user"/></trust-anchors>
    </domain-config>
</network-security-config>
''')
# Leave default IP, network search and Wi-Fi selection unchanged; transfer the verified network to a dedicated web process.
change(poe,'        Thread {\n            val result = runCatching {','        Thread {\n            var chosen: android.net.Network? = null\n            val result = runCatching {')
change(poe,'                val reachable = networks.any { network ->','                val reachable = networks.firstOrNull { network ->')
change(poe,'                if (reachable) null else "Camera port unreachable on connected Wi-Fi/Ethernet. Check PoE power, IP address and network isolation."','                chosen=reachable\n                if (reachable!=null) null else "Camera port unreachable on connected Wi-Fi/Ethernet. Check PoE power, IP address and network isolation."')
change(poe,'status.text = result ?: "Camera port reachable on connected network. Browser will verify HTTPS."','status.text = result ?: "Camera port reachable. Opening secure in-app login."')
change(poe,'''                    runCatching { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://$target"))) }
                        .onFailure { status.text = "No browser available to open the camera URL." }''','''                    runCatching {
                        startActivity(Intent(this,CameraWebActivity::class.java).apply {
                            putExtra("cameraHost",target); putExtra("cameraNetwork",chosen)
                        })
                    }.onFailure { status.text="Unable to open in-app camera login." }''')
s=poe.read_text().replace('Your browser verifies HTTPS and camera login.','AItronics verifies HTTPS and opens the camera login inside the app.')
poe.write_text(s)
(src/'CameraWebPolicy.kt').write_text('''package com.aitronics.cctv
import java.net.URI
object CameraWebPolicy {
    fun allowed(raw:String,host:String):Boolean=runCatching {
        val u=URI(raw)
        CameraAddress.isPrivateIpv4(host) && u.scheme.equals("https",true) &&
            u.host==host && u.rawUserInfo==null && (u.port==-1 || u.port==443)
    }.getOrDefault(false)
}
''')
(src/'CameraWebActivity.kt').write_text('''package com.aitronics.cctv

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.graphics.Color
import android.net.ConnectivityManager
import android.net.Network
import android.net.http.SslError
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.webkit.*
import android.widget.*
import java.io.ByteArrayInputStream

/** Camera-owned web UI, not a guessed login API. TLS errors always fail closed. */
class CameraWebActivity:Activity() {
    companion object { private var webDirectoryReady=false }
    private lateinit var host:String
    private lateinit var cm:ConnectivityManager
    private lateinit var page:FrameLayout
    private lateinit var loading:RobotLoadingPanel
    private lateinit var problem:LinearLayout
    private lateinit var errorText:TextView
    private var web:WebView?=null
    private var network:Network?=null
    private var failed=false
    private var bound=false
    private var authDialog:AlertDialog?=null
    private var authAttempts=0
    private val clock=Handler(Looper.getMainLooper())
    private val timeout=Runnable { if(!isFinishing && !isDestroyed) showError("Camera page timed out. Check Wi-Fi and camera power.") }
    private fun dp(n:Int)=(n*resources.displayMetrics.density+0.5f).toInt()
    private fun button(title:String,action:()->Unit)=Button(this).apply { text=title; isAllCaps=false; minHeight=dp(48); setOnClickListener { action() } }
    override fun onCreate(state:Bundle?) {
        super.onCreate(state)
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        host=intent.getStringExtra("cameraHost").orEmpty()
        if(!CameraAddress.isPrivateIpv4(host)){ finish(); return }
        cm=getSystemService(ConnectivityManager::class.java)
        @Suppress("DEPRECATION")
        network=intent.getParcelableExtra<Network>("cameraNetwork")
        val root=LinearLayout(this).apply {
            orientation=LinearLayout.VERTICAL; setBackgroundColor(Color.WHITE)
            setOnApplyWindowInsetsListener { v,ins ->
                if(Build.VERSION.SDK_INT>=30) {
                    val i=ins.getInsets(android.view.WindowInsets.Type.systemBars() or android.view.WindowInsets.Type.displayCutout() or android.view.WindowInsets.Type.ime())
                    v.setPadding(i.left,i.top,i.right,i.bottom)
                }; ins
            }
        }
        if(Build.VERSION.SDK_INT>=30) window.setDecorFitsSystemWindows(false)
        val header=LinearLayout(this).apply { orientation=LinearLayout.HORIZONTAL; gravity=Gravity.CENTER_VERTICAL; setPadding(dp(8),dp(4),dp(8),dp(4)) }
        header.addView(button("Back"){ finish() })
        header.addView(TextView(this).apply { text="Camera login\\n$host"; textSize=16f; setTextColor(Color.rgb(20,33,56)); setPadding(dp(8),0,0,0) },LinearLayout.LayoutParams(0,-2,1f))
        header.addView(button("Reload"){ startPage() })
        root.addView(header)
        page=FrameLayout(this); root.addView(page,LinearLayout.LayoutParams(-1,0,1f))
        loading=RobotLoadingPanel(this).apply { setMessage("Opening camera login…"); setBackgroundColor(Color.WHITE) }
        problem=LinearLayout(this).apply {
            orientation=LinearLayout.VERTICAL; gravity=Gravity.CENTER; setPadding(dp(24),dp(20),dp(24),dp(20)); setBackgroundColor(Color.WHITE); visibility=View.GONE
        }
        errorText=TextView(this).apply { textSize=15f; gravity=Gravity.CENTER; setTextColor(Color.rgb(20,33,56)) }
        problem.addView(errorText,LinearLayout.LayoutParams(-1,-2))
        problem.addView(button("Retry"){ startPage() })
        problem.addView(button("Wi-Fi settings"){ startActivity(Intent(Settings.ACTION_WIFI_SETTINGS)) })
        problem.addView(button("Certificate help"){
            AlertDialog.Builder(this@CameraWebActivity).setTitle("Secure camera setup")
                .setMessage("Use a valid HTTPS certificate matching the camera IP. For 192.168.1.88 only, AItronics also accepts an explicitly installed trusted camera CA from Android settings. Obtain that CA from your camera administrator, not an unverified network connection. An expired certificate or incorrect IP identity must be corrected on the camera. AItronics never bypasses certificate errors.")
                .setPositiveButton("OK",null).show()
        })
        page.addView(loading,FrameLayout.LayoutParams(-1,-1))
        page.addView(problem,FrameLayout.LayoutParams(-1,-1))
        setContentView(root); root.requestApplyInsets()
        startPage()
    }
    private fun startPage() {
        clock.removeCallbacks(timeout); authDialog?.dismiss(); authDialog=null
        failed=false; authAttempts=0; problem.visibility=View.GONE
        loading.visibility=View.VISIBLE; loading.setMessage("Opening camera login…")
        try {
            val n=network ?: throw IllegalStateException("No camera network")
            val caps=cm.getNetworkCapabilities(n) ?: throw IllegalStateException("Wi-Fi disconnected")
            require(caps.hasTransport(android.net.NetworkCapabilities.TRANSPORT_WIFI)||caps.hasTransport(android.net.NetworkCapabilities.TRANSPORT_ETHERNET))
            require(!caps.hasTransport(android.net.NetworkCapabilities.TRANSPORT_VPN))
            if(!cm.bindProcessToNetwork(n)) throw IllegalStateException("Network unavailable")
            bound=true
            if(web==null) {
                if(Build.VERSION.SDK_INT>=28 && !webDirectoryReady) {
                    WebView.setDataDirectorySuffix("cameraweb"); webDirectoryReady=true
                }
                val view=WebView(this); web=view
                view.settings.apply {
                    javaScriptEnabled=true; domStorageEnabled=true
                    allowFileAccess=false; allowContentAccess=false
                    javaScriptCanOpenWindowsAutomatically=false
                    setSupportMultipleWindows(false)
                    mixedContentMode=WebSettings.MIXED_CONTENT_NEVER_ALLOW
                    cacheMode=WebSettings.LOAD_NO_CACHE
                    saveFormData=false
                }
                if(Build.VERSION.SDK_INT>=26) view.settings.safeBrowsingEnabled=true
                CookieManager.getInstance().setAcceptThirdPartyCookies(view,false)
                view.webChromeClient=object:WebChromeClient(){
                    override fun onPermissionRequest(request:PermissionRequest){ request.deny() }
                }
                view.webViewClient=client
                page.addView(view,0,FrameLayout.LayoutParams(-1,-1))
            }
            web?.visibility=View.VISIBLE
            clock.postDelayed(timeout,25000)
            web?.loadUrl("https://$host/")
        } catch(e:Exception){ showError("Cannot open the camera page. Check connected Wi-Fi and Android System WebView, then return and retry.") }
    }
    private fun showError(message:String) {
        failed=true; clock.removeCallbacks(timeout)
        web?.stopLoading(); web?.visibility=View.GONE
        authDialog?.dismiss(); authDialog=null
        loading.visibility=View.GONE; errorText.text=message; problem.visibility=View.VISIBLE
    }
    private fun blocked()=WebResourceResponse("text/plain","UTF-8",403,"Blocked",emptyMap(),ByteArrayInputStream(ByteArray(0)))
    private val client=object:WebViewClient(){
        override fun shouldOverrideUrlLoading(view:WebView,request:WebResourceRequest):Boolean {
            if(CameraWebPolicy.allowed(request.url.toString(),host)) return false
            if(request.isForMainFrame) showError("Camera requested an insecure or different address. AItronics blocked it.")
            return true
        }
        override fun shouldInterceptRequest(view:WebView,request:WebResourceRequest):WebResourceResponse? =
            if(CameraWebPolicy.allowed(request.url.toString(),host)) null else blocked()
        override fun onPageStarted(view:WebView,url:String?,favicon:android.graphics.Bitmap?) {
            if(failed)return
            if(url==null || !CameraWebPolicy.allowed(url,host)) { showError("The camera tried to open an unsupported or insecure address."); return }
            loading.setMessage("Loading camera page…"); loading.visibility=View.VISIBLE
            clock.removeCallbacks(timeout); clock.postDelayed(timeout,25000)
        }
        override fun onPageFinished(view:WebView,url:String?) {
            if(!failed){ clock.removeCallbacks(timeout); loading.visibility=View.GONE }
        }
        override fun onReceivedSslError(view:WebView,handler:SslErrorHandler,error:SslError) {
            handler.cancel()
            showError("Camera HTTPS certificate is not trusted or valid. Select Certificate help for secure setup.")
        }
        override fun onReceivedError(view:WebView,request:WebResourceRequest,error:WebResourceError) {
            if(request.isForMainFrame && !failed) showError("Camera page unavailable (error ${error.errorCode}). Check Wi-Fi, HTTPS and camera settings.")
        }
        override fun onReceivedHttpError(view:WebView,request:WebResourceRequest,error:WebResourceResponse) {
            if(request.isForMainFrame && !failed && error.statusCode>=400 && error.statusCode!=401) showError("Camera returned HTTP ${error.statusCode}. Retry or check camera settings.")
        }
        override fun onReceivedHttpAuthRequest(view:WebView,handler:HttpAuthHandler,authHost:String,realm:String) {
            if(failed || authHost!=host || authAttempts>=3){handler.cancel(); showError("Camera login was not accepted.");return}
            clock.removeCallbacks(timeout); loading.visibility=View.GONE
            val fields=LinearLayout(this@CameraWebActivity).apply { orientation=LinearLayout.VERTICAL; setPadding(dp(20),dp(8),dp(20),0) }
            val user=EditText(this@CameraWebActivity).apply { hint="Camera username"; setSingleLine(true); isSaveEnabled=false }
            val pass=EditText(this@CameraWebActivity).apply { hint="Camera password"; inputType=InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD; isSaveEnabled=false; importantForAutofill=View.IMPORTANT_FOR_AUTOFILL_NO }
            fields.addView(user); fields.addView(pass)
            authDialog?.dismiss()
            authDialog=AlertDialog.Builder(this@CameraWebActivity).setTitle("Camera login").setView(fields)
                .setPositiveButton("Login"){_,_->
                    authAttempts++; val secret=pass.text.toString(); pass.text.clear()
                    handler.proceed(user.text.toString(),secret); clock.postDelayed(timeout,25000)
                }.setNegativeButton("Cancel"){_,_->handler.cancel();showError("Camera login cancelled.")}
                .setOnCancelListener {handler.cancel();showError("Camera login cancelled.")}.create().also { it.show() }
        }
        override fun onRenderProcessGone(view:WebView,detail:RenderProcessGoneDetail):Boolean {
            page.removeView(view); view.destroy(); web=null; showError("WebView stopped. Close this screen and open the camera again."); return true
        }
    }
    override fun onBackPressed() {
        val w=web
        if(!failed && w!=null && w.canGoBack()) w.goBack() else finish()
    }
    override fun onDestroy() {
        clock.removeCallbacksAndMessages(null); authDialog?.dismiss()
        web?.let { w->w.stopLoading();page.removeView(w);w.destroy() };web=null
        if(bound) cm.bindProcessToNetwork(null)
        super.onDestroy()
    }
}
''')
# Ensure Kotlin newline escape survives Python source generation.
p=src/'CameraWebActivity.kt'
(tests/'CameraWebPolicyTest.kt').write_text('''package com.aitronics.cctv
import org.junit.Test
import org.junit.Assert.*
class CameraWebPolicyTest {
    private val host="192.168.1.88"
    @Test fun validCameraOrigin() {
        assertTrue(CameraWebPolicy.allowed("https://192.168.1.88/login",host))
        assertTrue(CameraWebPolicy.allowed("https://192.168.1.88:443/login?next=home",host))
    }
    @Test fun rejectsInsecureOrForeignTargets(){
        for(url in listOf("http://192.168.1.88","https://192.168.1.89/","https://192.168.1.88:444/","https://192.168.1.88@8.8.8.8/","https://user:pass@192.168.1.88/","file:///etc/passwd","javascript:alert(1)","https://192.168.1.88.evil.example")) assertFalse(url,CameraWebPolicy.allowed(url,host))
    }
    @Test fun rejectsPublicHosts(){assertFalse(CameraWebPolicy.allowed("https://8.8.8.8/","8.8.8.8"))}
}
''')
assert 'handler.cancel()' in p.read_text()
assert 'Intent.ACTION_VIEW' not in poe.read_text()
