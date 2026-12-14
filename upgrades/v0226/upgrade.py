from pathlib import Path
import sys
root=Path(sys.argv[1])
src=root/'app/src/main/java/com/aitronics/cctv'
def change(p,a,b):
    s=p.read_text()
    assert s.count(a)==1,(p,a,s.count(a))
    p.write_text(s.replace(a,b))
change(root/'app/build.gradle.kts','versionCode = 27\n        versionName = "0.2.25"','versionCode = 28\n        versionName = "0.2.26"')
main=src/'MainActivity.kt'
main.write_text(main.read_text().replace('"0.2.25",R.drawable.ui_info','"0.2.26",R.drawable.ui_info').replace('"AItronics 0.2.25"','"AItronics 0.2.26"'))

(src/'DeviceLoginUi.kt').write_text(r'''package com.aitronics.cctv

import android.app.Activity
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.os.Build
import android.text.TextUtils
import android.view.Gravity
import android.view.View
import android.view.WindowInsets
import android.view.WindowManager
import android.widget.*
import android.webkit.WebView

internal class DeviceLoginUi(private val activity:Activity){
    private val navy=Color.rgb(20,33,56)
    private val blue=0xff2354d3.toInt()
    private val muted=0xff64748b.toInt()
    private val surface=0xfff2f5fa.toInt()
    private var progress:ProgressBar?=null
    private fun dp(n:Int)=(n*activity.resources.displayMetrics.density+0.5f).toInt()
    private fun rounded(color:Int,radius:Int)=GradientDrawable().apply{
        setColor(color);cornerRadius=dp(radius).toFloat()
    }
    fun root():LinearLayout=LinearLayout(activity).apply{
        orientation=LinearLayout.VERTICAL
        setBackgroundColor(Color.WHITE)
        activity.window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        if(Build.VERSION.SDK_INT>=30){
            activity.window.setDecorFitsSystemWindows(false)
            setOnApplyWindowInsetsListener{v,ins->
                val i=ins.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout() or WindowInsets.Type.ime())
                v.setPadding(i.left,i.top,i.right,i.bottom);ins
            }
        }else fitsSystemWindows=true
    }
    private fun action(label:String,desc:String,click:()->Unit)=TextView(activity).apply{
        text=label;textSize=14f;setTextColor(blue);setTypeface(null,Typeface.BOLD)
        gravity=Gravity.CENTER;minimumHeight=dp(48);minimumWidth=dp(48)
        setPadding(dp(10),dp(6),dp(10),dp(6))
        background=RippleDrawable(ColorStateList.valueOf(0x222354d3),rounded(surface,14),null)
        contentDescription=desc;isFocusable=true;setOnClickListener{click()}
    }
    fun header(root:LinearLayout,endpoint:String,mode:String,back:()->Unit,reload:()->Unit,more:(()->Unit)?=null){
        val bar=LinearLayout(activity).apply{
            orientation=LinearLayout.HORIZONTAL;gravity=Gravity.CENTER_VERTICAL
            setPadding(dp(12),dp(12),dp(12),dp(10));setBackgroundColor(Color.WHITE)
        }
        bar.addView(action("‹","Back",back))
        val labels=LinearLayout(activity).apply{
            orientation=LinearLayout.VERTICAL;setPadding(dp(12),0,dp(8),0)
        }
        labels.addView(TextView(activity).apply{
            text="Device login";textSize=18f;setTypeface(null,Typeface.BOLD);setTextColor(navy)
            maxLines=2
        })
        labels.addView(TextView(activity).apply{
            text=endpoint;textSize=13f;setTextColor(muted)
            maxLines=2;ellipsize=TextUtils.TruncateAt.END
        })
        bar.addView(labels,LinearLayout.LayoutParams(0,-2,1f))
        bar.addView(action("↻","Reload device page",reload).apply{textSize=24f})
        if(more!=null)bar.addView(action("⋯","Device options",more).apply{textSize=22f},
            LinearLayout.LayoutParams(-2,-2).apply{marginStart=dp(4)})
        root.addView(bar)
        val sub=TextView(activity).apply{
            text=mode;textSize=12f;setTextColor(muted);setPadding(dp(16),dp(4),dp(16),dp(10))
        }
        root.addView(sub)
        progress=ProgressBar(activity,null,android.R.attr.progressBarStyleHorizontal).apply{
            max=100;progress=0;progressTintList=ColorStateList.valueOf(blue);visibility=View.INVISIBLE
        }
        root.addView(progress,LinearLayout.LayoutParams(-1,dp(3)))
        root.addView(View(activity).apply{setBackgroundColor(0xffe4e9f2.toInt())},LinearLayout.LayoutParams(-1,dp(1)))
    }
    fun status(text:String)=TextView(activity).apply{
        this.text=text;setTextColor(navy);textSize=13f;setPadding(dp(16),dp(10),dp(16),dp(10))
        setBackgroundColor(surface);visibility=if(text.isBlank())View.GONE else View.VISIBLE
    }
    fun showStatus(view:TextView,text:String){
        view.text=text;view.visibility=if(text.isBlank())View.GONE else View.VISIBLE
    }
    fun loading(value:Int){
        val p=progress?:return
        if(value>=100){p.visibility=View.INVISIBLE;return}
        p.visibility=View.VISIBLE
        if(Build.VERSION.SDK_INT>=24)p.setProgress(value.coerceIn(0,99),true)
        else p.progress=value.coerceIn(0,99)
    }
    fun ready(view:WebView){
        loading(100)
        view.animate().cancel()
        view.alpha=0.85f
        view.animate().alpha(1f).setDuration(140).start()
    }
    fun credentials(fields:LinearLayout,user:EditText,pass:EditText){
        fields.setPadding(dp(24),dp(8),dp(24),dp(12))
        for(field in listOf(user,pass)){
            field.setSingleLine(true);field.textSize=16f;field.minHeight=dp(54)
            field.setPadding(dp(12),dp(8),dp(12),dp(8))
            field.background=rounded(surface,12);field.setTextColor(navy);field.setHintTextColor(muted)
            (field.layoutParams as? LinearLayout.LayoutParams)?.let{it.topMargin=dp(8);field.layoutParams=it}
        }
        user.inputType=android.text.InputType.TYPE_CLASS_TEXT
        user.imeOptions=android.view.inputmethod.EditorInfo.IME_ACTION_NEXT
        pass.imeOptions=android.view.inputmethod.EditorInfo.IME_ACTION_DONE
    }
}
''')

# Polish the native chrome, not vendor-owned web content.
camera=src/'CameraWebActivity.kt'
s=camera.read_text()
s=s.replace('    private lateinit var host:String','    private val loginUi by lazy { DeviceLoginUi(this) }\n    private lateinit var host:String',1)
a=s.index('        val root=LinearLayout(this).apply {')
b=s.index('        page=FrameLayout(this)',a)
s=s[:a]+'''        val root=loginUi.root()
        loginUi.header(root,host,"Camera web interface", {finish()}, {startPage()})
'''+s[b:]
s=s.replace('        failed=false; authAttempts=0; problem.visibility=View.GONE','        failed=false; authAttempts=0; problem.visibility=View.GONE\n        loginUi.loading(5)')
s=s.replace('        failed=true; clock.removeCallbacks(timeout)','        failed=true; clock.removeCallbacks(timeout);loginUi.loading(100)')
s=s.replace('                view.webChromeClient=object:WebChromeClient(){','''                view.webChromeClient=object:WebChromeClient(){
                    override fun onProgressChanged(v:WebView,p:Int){if(web===v && !failed)loginUi.loading(p)}''')
s=s.replace('loading.visibility=View.GONE; absoluteDeadline=android.os.SystemClock.elapsedRealtime()+25000L','loading.visibility=View.GONE; loginUi.ready(view); absoluteDeadline=android.os.SystemClock.elapsedRealtime()+25000L')
s=s.replace('            fields.addView(user); fields.addView(pass)','            fields.addView(user); fields.addView(pass);loginUi.credentials(fields,user,pass)')
camera.write_text(s)

local=src/'LocalDeviceWebActivity.kt'
s=local.read_text()
a=s.index('        val root=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL}')
b=s.index('        setContentView(root)',a)
s=s[:a]+'''        val loginUi=DeviceLoginUi(this)
        val root=loginUi.root()
        loginUi.header(root,origin.host+":"+LocalDevicePolicy.port(origin),if(origin.scheme=="https")"HTTPS device interface" else "Unencrypted HTTP interface",
            {finish()},{loginUi.loading(5);web?.visibility=View.VISIBLE;web?.loadUrl(origin.toASCIIString())})
        message=loginUi.status("Opening device…")
        root.addView(message)
'''+s[b:]
s=s.replace('            view.webChromeClient=object:WebChromeClient(){','''            view.webChromeClient=object:WebChromeClient(){
                override fun onProgressChanged(v:WebView,p:Int){if(v.visibility==View.VISIBLE)loginUi.loading(p)}''')
s=s.replace('                override fun onReceivedSslError(v:WebView,h:SslErrorHandler,e:SslError){','''                override fun onPageFinished(v:WebView,url:String?){
                    if(v.visibility==View.VISIBLE && message.text=="Opening device…"){
                        loginUi.showStatus(message,"");loginUi.ready(v)
                    }
                }
                override fun onReceivedSslError(v:WebView,h:SslErrorHandler,e:SslError){''')
# Status always becomes visible after errors; reload restores the opening label.
s=s.replace('message.text="Wi-Fi network unavailable."','loginUi.showStatus(message,"Wi-Fi network unavailable.");loginUi.loading(100)')
s=s.replace('message.text="Blocked a different or insecure address."','loginUi.showStatus(message,"Blocked a different or insecure address.");loginUi.loading(100)')
s=s.replace('message.text="Invalid or untrusted HTTPS certificate. Verify the device certificate or configure a valid certificate."','loginUi.showStatus(message,"Invalid or untrusted HTTPS certificate. Verify the device certificate or configure a valid certificate.");loginUi.loading(100)')
s=s.replace('if(r.isForMainFrame)message.text="Device page unavailable: "+e.description','if(r.isForMainFrame){loginUi.showStatus(message,"Device page unavailable: "+e.description);loginUi.loading(100)}')
s=s.replace('message.text="Could not open local browser. Check Wi-Fi and Android WebView."','loginUi.showStatus(message,"Could not open local browser. Check Wi-Fi and Android WebView.");loginUi.loading(100)')
s=s.replace('fields.addView(user);fields.addView(pass)','fields.addView(user);fields.addView(pass);loginUi.credentials(fields,user,pass)')
s=s.replace('{loginUi.loading(5);web?.visibility','{loginUi.showStatus(message,"Opening device…");loginUi.loading(5);web?.visibility')
s=s.replace('        setContentView(root)\n','        setContentView(root);root.requestApplyInsets()\n',1)
local.write_text(s)

pinned=src/'PinnedDeviceActivity.kt'
s=pinned.read_text()
a=s.index('        val root=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL}')
b=s.index('        setContentView(root)',a)
s=s[:a]+'''        val loginUi=DeviceLoginUi(this)
        val root=loginUi.root()
        val status=loginUi.status("Opening device…")
        loginUi.header(root,origin.host+":"+LocalDevicePolicy.port(origin),"Approved device • certificate checked",
            {finish()},{if(!invalid){attempts=0;loginUi.showStatus(status,"Opening device…");loginUi.loading(5);web?.reload()}},{
                AlertDialog.Builder(this).setTitle("Device options")
                    .setItems(arrayOf("Forget approved certificate")){_,_->
                        AlertDialog.Builder(this).setTitle("Forget device approval?")
                            .setMessage("Only reset after confirming that this is your device. Next connection requires a new approval.")
                            .setNegativeButton("Cancel",null).setPositiveButton("Forget"){_,_->
                                runCatching{ApprovedDevicePins.forget(this,origin)}
                                    .onSuccess{finish()}
                                    .onFailure{loginUi.showStatus(status,"Unable to forget device approval.")}
                            }.show()
                    }.setNegativeButton("Cancel",null).show()
            })
        root.addView(status)
'''+s[b:]
s=s.replace('invalid=true;status.text=reason;web?.stopLoading()','invalid=true;loginUi.showStatus(status,reason);loginUi.loading(100);web?.stopLoading()')
s=s.replace('            view.webChromeClient=object:WebChromeClient(){override fun onPermissionRequest(request:PermissionRequest){request.deny()}}','''            view.webChromeClient=object:WebChromeClient(){
                override fun onPermissionRequest(request:PermissionRequest){request.deny()}
                override fun onProgressChanged(v:WebView,p:Int){if(!invalid)loginUi.loading(p)}
            }''')
s=s.replace('                override fun onReceivedSslError(v:WebView,h:SslErrorHandler,e:SslError){h.cancel()}','''                override fun onPageFinished(v:WebView,url:String?){
                    if(!invalid && status.text=="Opening device…"){loginUi.showStatus(status,"");loginUi.ready(v)}
                }
                override fun onReceivedError(v:WebView,r:WebResourceRequest,e:WebResourceError){
                    if(r.isForMainFrame && !invalid){loginUi.showStatus(status,"Device page unavailable: "+e.description);loginUi.loading(100)}
                }
                override fun onReceivedSslError(v:WebView,h:SslErrorHandler,e:SslError){h.cancel()}''')
s=s.replace('fields.addView(user);fields.addView(pass)','fields.addView(user);fields.addView(pass);loginUi.credentials(fields,user,pass)')
s=s.replace('status.text="Could not create isolated browser session."','loginUi.showStatus(status,"Could not create isolated browser session.")')
s=s.replace('status.text="Could not start certificate-pinned browser."','loginUi.showStatus(status,"Could not start certificate-pinned browser.");loginUi.loading(100)')
s=s.replace('        setContentView(root)\n','        setContentView(root);root.requestApplyInsets()\n',1)
pinned.write_text(s)

for p in (camera,local,pinned):
    s=p.read_text()
    assert 'loginUi.header(' in s
    assert 'loginUi.credentials(' in s
    assert 'window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)' in s
    assert 'window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)' in s
    assert 'onReceivedSslError' in s
print('Device login chrome, progress, keyboard layout, and credential form styling updated. Existing TLS and native credential dialog protection retained.')
