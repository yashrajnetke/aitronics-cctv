from pathlib import Path
import sys,base64,hashlib
root=Path(sys.argv[1]); src=root/'app/src/main/java/com/aitronics/cctv'
main=src/'MainActivity.kt'; poe=src/'PoeCameraActivity.kt'
def change(path,old,new):
    s=path.read_text(); assert s.count(old)==1,(path,old,s.count(old)); path.write_text(s.replace(old,new))
asset=base64.b64decode((Path(__file__).parent/'robot.webp.b64').read_text(),validate=False)
assert hashlib.sha256(asset).hexdigest()=='298dedf97acde904879ea6fa808d823856fae7e1709c0bbd6e43d471911a9956'
dest=root/'app/src/main/res/drawable-nodpi'; dest.mkdir(exist_ok=True)
(dest/'loading_robot.webp').write_bytes(asset)
change(root/'app/build.gradle.kts','versionCode = 12\n        versionName = "0.2.10"','versionCode = 13\n        versionName = "0.2.11"')
change(main,'private var discoveryDialog: android.app.ProgressDialog? = null','private var discoveryDialog: android.app.Dialog? = null\n    private var snapshotDialog: android.app.Dialog? = null\n    private var streamLoading: RobotLoadingPanel? = null')
for message in ['Looking for cameras on connected Wi-Fi…','Finding camera video stream…']:
    change(main,'val progress=android.app.ProgressDialog(this).apply {\n            setMessage("'+message+'"); setCancelable(true)','val progress=RobotLoadingPanel.dialog(this,"'+message+'",true).apply {\n            setCancelable(true)')
change(main,'        root.addView(playerView, LinearLayout.LayoutParams(-1, dp(224)))','''        root.addView(playerView, LinearLayout.LayoutParams(-1, dp(224)))
        playerView.setShowBuffering(PlayerView.SHOW_BUFFERING_NEVER)
        streamLoading=RobotLoadingPanel(this,true).apply { visibility=View.GONE }
        playerView.overlayFrameLayout?.addView(streamLoading,FrameLayout.LayoutParams(-1,-1))''')
change(main,'    private fun releasePlayer() {','''    private fun showStreamLoading(message:String) {
        streamLoading?.apply { setMessage(message); visibility=View.VISIBLE }
    }
    private fun hideStreamLoading() { streamLoading?.visibility=View.GONE }
    private fun releasePlayer() {
        hideStreamLoading()''')
change(main,'        status.text=if(attempt==0) "Connecting…" else "Reconnecting ($attempt/${Reliability.MAX_RETRIES})…"','''        status.text=if(attempt==0) "Connecting…" else "Reconnecting ($attempt/${Reliability.MAX_RETRIES})…"
        showStreamLoading(if(attempt==0) "Connecting to camera…" else "Reconnecting…")''')
change(main,'            status.text="Reconnecting • $reason"','            status.text="Reconnecting • $reason"; showStreamLoading("Reconnecting…")')
change(main,'status.text=if(hasFrame) "Buffering • stream interrupted" else "Connecting / buffering…"; armTimeout()','status.text=if(hasFrame) "Buffering • stream interrupted" else "Connecting / buffering…"; showStreamLoading(if(hasFrame) "Buffering video…" else "Connecting to camera…"); armTimeout()')
change(main,'status.text="Stream ready • video previously verified"; snap.isEnabled=true','status.text="Stream ready • video previously verified"; snap.isEnabled=true; hideStreamLoading()')
change(main,'status.text="Stream ready • awaiting first video frame"; armTimeout()','status.text="Stream ready • awaiting first video frame"; showStreamLoading("Waiting for video…"); armTimeout()')
change(main,'status.text="Live • video received"; snap.isEnabled=true','status.text="Live • video received"; snap.isEnabled=true; hideStreamLoading()')
change(main,'''            val ok=runCatching { contentResolver.openOutputStream(data.data!!)?.use { bmp.compress(Bitmap.CompressFormat.JPEG,92,it) } == true }.getOrDefault(false)
            status.text=if(ok) "Snapshot saved" else "Snapshot save failed"
        }
        bmp?.recycle()''','''            val destination=data.data!!
            val saving=RobotLoadingPanel.dialog(this,"Saving snapshot…",false)
            snapshotDialog=saving; saving.show()
            Thread {
                val ok=runCatching { contentResolver.openOutputStream(destination)?.use { bmp.compress(Bitmap.CompressFormat.JPEG,92,it) } == true }.getOrDefault(false)
                bmp.recycle()
                runOnUiThread {
                    if(snapshotDialog===saving) { saving.dismiss(); snapshotDialog=null }
                    if(!isFinishing && !isDestroyed) status.text=if(ok) "Snapshot saved" else "Snapshot save failed"
                }
            }.start()
            return
        }
        bmp?.recycle()''')
change(main,'        discoveryDialog?.dismiss(); discoveryDialog=null','        discoveryDialog?.dismiss(); discoveryDialog=null\n        snapshotDialog?.dismiss(); snapshotDialog=null')
s=main.read_text().replace('"0.2.10",R.drawable.ui_info','"0.2.11",R.drawable.ui_info').replace('"AItronics 0.2.10"','"AItronics 0.2.11"')
main.write_text(s)
# Visual-only indicator for existing PoE network check: leave socket checks, URL and Wi-Fi logic untouched.
change(poe,'    private var checking = false','    private var checking = false\n    private lateinit var networkLoading: RobotLoadingPanel')
change(poe,'status.accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE; add(status)','''status.accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE; add(status)
        networkLoading=RobotLoadingPanel(this).apply { setMessage("Checking camera connection…"); visibility=View.GONE }
        add(networkLoading)''')
change(poe,'        checking = true; open.isEnabled = false; connect.isEnabled = false','        checking = true; open.isEnabled = false; connect.isEnabled = false\n        networkLoading.visibility=View.VISIBLE')
change(poe,'                open.isEnabled = true; connect.isEnabled = true','                networkLoading.visibility=View.GONE\n                open.isEnabled = true; connect.isEnabled = true')
(src/'RobotLoadingPanel.kt').write_text('''package com.aitronics.cctv

import android.animation.ObjectAnimator
import android.animation.ValueAnimator
import android.app.Activity
import android.app.AlertDialog
import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.view.Gravity
import android.view.View
import android.view.animation.AccelerateDecelerateInterpolator
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView

/** One brand mascot for loading only. Animation never represents camera status or progress. */
class RobotLoadingPanel(context:Context, private val video:Boolean=false):LinearLayout(context) {
    private fun dp(n:Int)=(n*resources.displayMetrics.density+0.5f).toInt()
    private val robot=ImageView(context).apply {
        setImageResource(R.drawable.loading_robot)
        scaleType=ImageView.ScaleType.FIT_CENTER
        importantForAccessibility=View.IMPORTANT_FOR_ACCESSIBILITY_NO
    }
    private val message=TextView(context).apply {
        textSize=14f
        setTextColor(if(video) Color.WHITE else Color.rgb(20,33,56))
        gravity=Gravity.CENTER
        typeface=Typeface.create("sans-serif-medium",Typeface.NORMAL)
        accessibilityLiveRegion=View.ACCESSIBILITY_LIVE_REGION_POLITE
    }
    private var motion:ObjectAnimator?=null
    init {
        orientation=VERTICAL
        gravity=Gravity.CENTER
        setPadding(dp(16),dp(if(video) 8 else 20),dp(16),dp(if(video) 8 else 18))
        if(video) setBackgroundColor(0xC9111C2F.toInt())
        addView(robot,LayoutParams(dp(if(video) 84 else 112),dp(if(video) 84 else 112)))
        addView(message,LayoutParams(-1,-2).apply { topMargin=dp(14) })
    }
    fun setMessage(text:String) { message.text=text }
    private fun syncMotion() {
        if(!isAttachedToWindow || !isShown || windowVisibility!=View.VISIBLE || !ValueAnimator.areAnimatorsEnabled()) { stopMotion(); return }
        if(motion==null) {
            motion=ObjectAnimator.ofFloat(robot,View.TRANSLATION_Y,dp(5).toFloat(),-dp(7).toFloat()).apply {
                duration=850L
                repeatCount=ValueAnimator.INFINITE
                repeatMode=ValueAnimator.REVERSE
                interpolator=AccelerateDecelerateInterpolator()
                start()
            }
        }
    }
    private fun stopMotion() {
        motion?.cancel(); motion=null
        if(isAttachedToWindow) robot.translationY=0f
    }
    override fun onAttachedToWindow() { super.onAttachedToWindow(); syncMotion() }
    override fun onDetachedFromWindow() { motion?.cancel(); motion=null; robot.translationY=0f; super.onDetachedFromWindow() }
    override fun onWindowVisibilityChanged(visibility:Int) { super.onWindowVisibilityChanged(visibility); if(isAttachedToWindow) syncMotion() }
    override fun onVisibilityChanged(changedView:View,visibility:Int) { super.onVisibilityChanged(changedView,visibility); if(isAttachedToWindow) syncMotion() }
    companion object {
        fun dialog(activity:Activity,text:String,cancellable:Boolean):AlertDialog {
            val panel=RobotLoadingPanel(activity).apply { setMessage(text) }
            return AlertDialog.Builder(activity).setView(panel).setCancelable(cancellable).apply {
                if(cancellable) setNegativeButton("Cancel") { dialog,_-> dialog.cancel() }
            }.create()
        }
    }
}
''')
assert 'ProgressDialog' not in main.read_text()
assert 'AnimatedCameraView(this)' in main.read_text()
