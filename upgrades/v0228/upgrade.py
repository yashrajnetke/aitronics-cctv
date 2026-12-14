from pathlib import Path
import sys
root=Path(sys.argv[1])
src=root/'app/src/main/java/com/aitronics/cctv'
tests=root/'app/src/test/java/com/aitronics/cctv'
def change(p,a,b):
    s=p.read_text()
    assert s.count(a)==1,(p,a,s.count(a))
    p.write_text(s.replace(a,b))
change(root/'app/build.gradle.kts','versionCode = 29\n        versionName = "0.2.27"','versionCode = 30\n        versionName = "0.2.28"')
main=src/'MainActivity.kt'
main.write_text(main.read_text().replace('"0.2.27",R.drawable.ui_info','"0.2.28",R.drawable.ui_info').replace('"AItronics 0.2.27"','"AItronics 0.2.28"'))

(src/'CameraSetupGate.kt').write_text(r'''package com.aitronics.cctv

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.net.Uri
import java.net.URI

/** Do not infer activation from a login page or successful TLS handshake.
 * A new device must be initialized using its own supported activation UI.
 * No invented vendor API, credentials, or activation requests. */
internal object CameraSetupGate {
    fun choose(activity:Activity,origin:URI?,onReady:()->Unit,onCancel:()->Unit={}){
        if(activity.isFinishing || activity.isDestroyed)return
        AlertDialog.Builder(activity).setTitle("Set up your device")
            .setMessage("Is this a new camera or a device you have already set up? AItronics will never create a password or activate a camera automatically.")
            .setItems(arrayOf("New device — create username and password","Already set up — sign in","Locked or forgotten password")){_,i->
                when(i){
                    0->activation(activity,origin,onReady,onCancel)
                    1->onReady()
                    else->recovery(activity,onCancel)
                }
            }.setNegativeButton("Cancel"){_,_->onCancel()}
            .setOnCancelListener{onCancel()}.show()
    }
    private fun activation(activity:Activity,origin:URI?,onReady:()->Unit,onCancel:()->Unit){
        val dialog=AlertDialog.Builder(activity).setTitle("Activate new camera first")
            .setMessage("Create your own username and password on the camera's original activation screen, or use the manufacturer's official IPC Tool. If the original page only shows Login or the certificate is not trusted, stop and use the official tool. AItronics cannot determine activation status for every model. Return here only after setup succeeds.")
            .setNegativeButton("Cancel"){_,_->onCancel()}
            .setOnCancelListener{onCancel()}
            .setPositiveButton("Activation completed",null)
        if(origin!=null && origin.scheme=="https" && LocalDevicePolicy.parse(origin.toASCIIString())!=null)
            dialog.setNeutralButton("Original setup page",null)
        val prompt=dialog.create()
        prompt.setOnShowListener{
            prompt.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener{
                AlertDialog.Builder(activity).setTitle("Confirm activation")
                    .setMessage("Have you successfully created the credentials on the camera? Continue only if the manufacturer's setup confirmed success.")
                    .setNegativeButton("Not yet",null)
                    .setPositiveButton("Yes, continue"){_,_->prompt.dismiss();onReady()}.show()
            }
            if(origin!=null && origin.scheme=="https"){
                prompt.getButton(AlertDialog.BUTTON_NEUTRAL)?.setOnClickListener{
                    runCatching{activity.startActivity(Intent(Intent.ACTION_VIEW,Uri.parse(origin.toASCIIString())).addCategory(Intent.CATEGORY_BROWSABLE))}
                        .onFailure{AlertDialog.Builder(activity).setMessage("Use the manufacturer's IPC Tool on a trusted computer.").setPositiveButton("OK",null).show()}
                }
            }
        }
        prompt.show()
    }
    private fun recovery(activity:Activity,onCancel:()->Unit){
        AlertDialog.Builder(activity).setTitle("Camera recovery")
            .setMessage("Stop repeated login attempts. Check activation and lock status using the manufacturer's IPC Tool. Ask the administrator for the correct credentials or follow the authorized password recovery procedure. AItronics will not guess passwords, reset or unlock the camera.")
            .setPositiveButton("OK"){_,_->onCancel()}.setOnCancelListener{onCancel()}.show()
    }
    fun cleanWebView(view:android.webkit.WebView){
        @Suppress("DEPRECATION")
        view.settings.saveFormData=false
        @Suppress("DEPRECATION")
        view.settings.savePassword=false
        if(android.os.Build.VERSION.SDK_INT>=26)
            view.importantForAutofill=android.view.View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS
        view.clearFormData()
    }
}
''')

# Easy Mode: explicit setup or sign-in selection before any web browser opens.
local=src/'LocalDevicesActivity.kt'
s=local.read_text()
s=s.replace('private fun open(raw:String){','''private fun open(raw:String){
        val uri=LocalDevicePolicy.parse(raw)?:return
        cancelScan()
        CameraSetupGate.choose(this,uri,{openReady(raw)})
    }
    private fun openReady(raw:String){''')
s=s.replace('    private fun live(item:Found){\n        val cam=item.camera?:return','''    private fun live(item:Found){
        val uri=item.urls.firstOrNull()?.let(LocalDevicePolicy::parse)
        cancelScan()
        CameraSetupGate.choose(this,uri,{liveReady(item)})
    }
    private fun liveReady(item:Found){
        val cam=item.camera?:return''')
local.write_text(s)

# PoE camera web path: require explicit confirmation before starting its WebView.
camera=src/'CameraWebActivity.kt'
s=camera.read_text()
assert '        startPage()\n    }\n    private fun startPage()' in s
s=s.replace('        startPage()\n    }\n    private fun startPage()', '''        loading.visibility=View.GONE
        CameraSetupGate.choose(this,java.net.URI("https://$host/"),{startPage()},{finish()})
    }
    private fun startPage()''',1)
camera.write_text(s)

# Prevent Android autofill and stale HTTP auth cache from supplying credentials.
# Do not clear device-wide cookies outside the already-isolated pinned browser.
for name in ('CameraWebActivity.kt','LocalDeviceWebActivity.kt','PinnedDeviceActivity.kt'):
    p=src/name
    s=p.read_text()
    s=s.replace('val view=WebView(this); web=view','val view=WebView(this); web=view\n                CameraSetupGate.cleanWebView(view)\n                WebViewDatabase.getInstance(this).clearHttpAuthUsernamePassword()')
    s=s.replace('val view=WebView(this);web=view','val view=WebView(this);web=view\n            CameraSetupGate.cleanWebView(view)\n            WebViewDatabase.getInstance(this).clearHttpAuthUsernamePassword()')
    assert 'CameraSetupGate.cleanWebView(view)' in s,name
    p.write_text(s)

# Report resource loading failures instead of silently showing an incomplete form.
# Never guess a vendor activation URL or weaken the original security policy.
p=src/'PinnedDeviceActivity.kt'
s=p.read_text()
needle='                override fun onReceivedSslError(v:WebView,h:SslErrorHandler,e:SslError){h.cancel()}'
assert needle in s
s=s.replace(needle,'''                override fun onReceivedHttpError(v:WebView,r:WebResourceRequest,e:WebResourceResponse){
                    val path=r.url.path.orEmpty().lowercase(java.util.Locale.ROOT)
                    if(!invalid && e.statusCode>=400 && (r.isForMainFrame ||
                        path.endsWith(".js") || path.endsWith(".css") || path.endsWith(".json"))){
                        loginUi.showStatus(status,"Camera page incomplete (HTTP "+e.statusCode+"). Do not enter credentials if the form is incomplete. Use the original camera setup tool.")
                        loginUi.loading(100)
                    }
                }
'''+needle)
s=s.replace('            root.addView(view,LinearLayout.LayoutParams(-1,0,1f))','''            root.addView(view,LinearLayout.LayoutParams(-1,0,1f))
            view.postDelayed({
                if(!invalid && !isFinishing && !isDestroyed && status.text=="Opening device…"){
                    loginUi.showStatus(status,"Camera page is taking too long. If activation or login controls are missing, use the original camera setup tool.")
                    loginUi.loading(100)
                }
            },25000L)''')
p.write_text(s)

# Disable autofill for explicitly entered native credentials as well.
ui=src/'DeviceLoginUi.kt'
change(ui,'            field.setSingleLine(true);field.textSize=16f;field.minHeight=dp(54)','''            field.setSingleLine(true);field.textSize=16f;field.minHeight=dp(54)
            if(Build.VERSION.SDK_INT>=26)field.importantForAutofill=View.IMPORTANT_FOR_AUTOFILL_NO
            field.isSaveEnabled=false''')
assert 'CameraSetupGate.choose' in camera.read_text()
assert 'CameraSetupGate.choose' in local.read_text()
assert 'DeviceCertificateVerifier.openApproved' in (src/'LocalDeviceWebActivity.kt').read_text()
assert 'onReceivedHttpError' in p.read_text()
print('Activation-first selection, explicit user confirmation, autofill prevention, and incomplete-page warnings added. Vendor activation remains in official tools.')
