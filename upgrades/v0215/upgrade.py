from pathlib import Path
import sys
root=Path(sys.argv[1]); src=root/'app/src/main/java/com/aitronics/cctv'; tests=root/'app/src/test/java/com/aitronics/cctv'
def change(path,old,new):
    s=path.read_text(); assert s.count(old)==1,(path,old,s.count(old)); path.write_text(s.replace(old,new))
change(root/'app/build.gradle.kts','versionCode = 16\n        versionName = "0.2.14"','versionCode = 17\n        versionName = "0.2.15"')
main=src/'MainActivity.kt'
main.write_text(main.read_text().replace('"0.2.14",R.drawable.ui_info','"0.2.15",R.drawable.ui_info').replace('"AItronics 0.2.14"','"AItronics 0.2.15"'))
change(root/'app/src/main/AndroidManifest.xml','        <activity android:name=".IpcDiagnosticsActivity" android:exported="false" />','        <activity android:name=".IpcDiagnosticsActivity" android:exported="false" />\n        <activity android:name=".MultiCameraActivity" android:exported="false" />')
change(main,'        root.fill(label("Saved cameras",21f,white,true)); root.space(12)','''        root.fill(button("Live stream diagnostics") { showLiveDiagnostics() }); root.space(8)
        root.fill(button("Multi-camera view") { openMultiCamera() }); root.space(16)
        root.fill(label("Saved cameras",21f,white,true)); root.space(12)''')
change(main,'    private fun openPoeCamera() {','''    private fun openMultiCamera() {
        if(cameras.size<2) {
            Toast.makeText(this,"Save at least two cameras first",Toast.LENGTH_SHORT).show()
            return
        }
        val selected=BooleanArray(cameras.size)
        AlertDialog.Builder(this).setTitle("Choose up to four cameras")
            .setMultiChoiceItems(cameras.map{it.name}.toTypedArray(),selected){_,i,checked->selected[i]=checked}
            .setNegativeButton("Cancel",null)
            .setPositiveButton("Open"){_,_->
                val chosen=cameras.filterIndexed{i,_->selected[i]}
                if(chosen.size !in 2..4) {
                    Toast.makeText(this,"Select two to four cameras",Toast.LENGTH_SHORT).show()
                } else {
                    startActivity(Intent(this,MultiCameraActivity::class.java).apply{
                        putStringArrayListExtra("names",ArrayList(chosen.map{it.name}))
                        putStringArrayListExtra("addresses",ArrayList(chosen.map{it.address}))
                    })
                }
            }.show()
    }

    private fun showLiveDiagnostics() {
        val p=player
        if(p==null || !hasFrame) {
            Toast.makeText(this,"Connect a camera and wait for live video first",Toast.LENGTH_SHORT).show()
            return
        }
        val content=column().apply{setPadding(dp(20),dp(12),dp(20),dp(12))}
        val readings=label("Sampling live stream…",14f,white).apply{setTextIsSelectable(true)}
        content.fill(readings)
        val expected=field("Expected resolution e.g. 1920x1080")
        content.fill(expected)
        val listening=CheckBox(this).apply{text="I heard the camera audio clearly"}
        content.fill(listening)
        content.fill(label("Audio must be checked by the operator. Bitrate is the declared stream value, when available.",12f,muted))
        val dialog=AlertDialog.Builder(this).setTitle("Live stream diagnostics").setView(content)
            .setNegativeButton("Close",null).setPositiveButton("Share report",null).create()
        val timer=android.os.Handler(android.os.Looper.getMainLooper())
        var lastCount=p.videoDecoderCounters?.renderedOutputBufferCount ?: 0
        var lastTime=android.os.SystemClock.elapsedRealtime()
        var measured:Double?=null
        fun report():String {
            if(player!==p || !hasFrame) return "Live stream unavailable. Reconnect and repeat test."
            val v=p.videoFormat;val a=p.audioFormat
            val resolution=if(v!=null && v.width>0 && v.height>0) "$"+"{v.width}x"+"$"+"{v.height}" else "Unavailable"
            val expectedText=expected.text.toString().trim()
            val resolutionCheck=StreamMetrics.resolutionResult(v?.width?:-1,v?.height?:-1,expectedText)
            val fps=measured?.let{String.format(java.util.Locale.US,"%.1f fps (rendered)",it)}?:"Sampling"
            val nominal=v?.frameRate?.takeIf{it>0}?.let{"$it fps (declared)"}?:"Unavailable"
            val rate=v?.bitrate?.takeIf{it>0}?.let{"$it bps (declared)"}?:"Unavailable"
            val audioInfo=if(a!=null) "Audio track: "+(a.sampleMimeType?:"unknown codec") else "No audio track detected"
            return listOf("AItronics live diagnostics",activeName?:"Camera","Resolution: $resolution","Resolution check: $resolutionCheck","Rendered FPS: $fps","Nominal FPS: $nominal","Video bitrate: $rate","Video codec: "+(v?.sampleMimeType?:"Unavailable"),audioInfo,"Audio listening test: "+if(listening.isChecked)"PASS (operator confirmed)" else "NOT_TESTED").joinToString("\\n")
        }
        val sampler=object:Runnable{
            override fun run(){
                if(!dialog.isShowing)return
                val now=android.os.SystemClock.elapsedRealtime()
                if(player===p && hasFrame) {
                    val count=p.videoDecoderCounters?.renderedOutputBufferCount
                    if(count!=null){measured=StreamMetrics.fps(lastCount,count,now-lastTime);lastCount=count;lastTime=now}
                }else measured=null
                readings.text=report()
                timer.postDelayed(this,1000)
            }
        }
        dialog.setOnDismissListener{timer.removeCallbacksAndMessages(null)}
        dialog.setOnShowListener{
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener{
                val output=report()
                dialog.dismiss()
                startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).apply{type="text/plain";putExtra(Intent.EXTRA_TEXT,output)},"Share report"))
            }
            readings.text=report();timer.postDelayed(sampler,1000)
        }
        dialog.show()
    }
    private fun openPoeCamera() {''')
# Convert the Kotlin interpolation assembled above into standard Kotlin syntax.
s=main.read_text().replace('"$"+"{v.width}x"+"$"+"{v.height}"','"${v.width}x${v.height}"')
main.write_text(s)
(src/'StreamMetrics.kt').write_text('''package com.aitronics.cctv
object StreamMetrics{
    fun fps(previous:Int,current:Int,elapsedMs:Long):Double? =
        if(elapsedMs<=0 || current<previous) null else (current-previous)*1000.0/elapsedMs
    fun resolutionResult(width:Int,height:Int,expected:String):String {
        if(width<=0||height<=0||expected.isBlank())return "NOT_TESTED"
        val m=Regex("([0-9]{1,5})[xX×]([0-9]{1,5})").matchEntire(expected.replace(" ",""))?:return "INVALID_SPECIFICATION"
        val w=m.groupValues[1].toInt();val h=m.groupValues[2].toInt()
        if(w<=0||h<=0)return "INVALID_SPECIFICATION"
        return if(w==width&&h==height)"PASS" else "FAIL"
    }
}
''')
(src/'MultiCameraActivity.kt').write_text('''package com.aitronics.cctv

import android.app.Activity
import android.app.AlertDialog
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.InputType
import android.view.View
import android.widget.*
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.rtsp.RtspMediaSource
import androidx.media3.ui.PlayerView

@UnstableApi
class MultiCameraActivity:Activity(){
    private data class Tile(val name:String,val address:String,val view:PlayerView,val status:TextView,val loader:RobotLoadingPanel){
        var player:ExoPlayer?=null
        var deadline:Runnable?=null
        var seen=false
    }
    private val tiles=mutableListOf<Tile>()
    private val timer=Handler(Looper.getMainLooper())
    private var foreground=false
    private var login:AlertDialog?=null
    private fun dp(n:Int)=(n*resources.displayMetrics.density+.5f).toInt()
    override fun onCreate(state:Bundle?){
        super.onCreate(state)
        val names=intent.getStringArrayListExtra("names").orEmpty()
        val addresses=intent.getStringArrayListExtra("addresses").orEmpty()
        if(names.size!=addresses.size||names.size !in 2..4){finish();return}
        val validated=addresses.map{runCatching{CameraAddress.validate(it).toASCIIString()}.getOrNull()}
        if(validated.any{it==null}){finish();return}
        val page=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL;setPadding(dp(12),dp(48),dp(12),dp(32));setBackgroundColor(Color.rgb(247,249,253))}
        page.addView(Button(this).apply{text="Back";setOnClickListener{finish()}})
        page.addView(TextView(this).apply{text="Multi-camera monitoring";textSize=22f;setTextColor(Color.rgb(20,33,56))})
        page.addView(TextView(this).apply{text="Tap Connect for each camera. Streams are muted and stop when you leave this screen.";setTextColor(Color.DKGRAY)})
        var row:LinearLayout?=null
        for(i in names.indices){
            if(i%2==0){row=LinearLayout(this).apply{orientation=LinearLayout.HORIZONTAL};page.addView(row)}
            val cell=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL;setPadding(dp(4),dp(8),dp(4),dp(8))}
            row!!.addView(cell,LinearLayout.LayoutParams(0,-2,1f))
            cell.addView(TextView(this).apply{text=names[i];maxLines=2;setTextColor(Color.rgb(20,33,56))})
            val frame=FrameLayout(this).apply{setBackgroundColor(Color.BLACK)}
            val video=layoutInflater.inflate(R.layout.player,frame,false) as PlayerView
            video.useController=false;video.setShowBuffering(PlayerView.SHOW_BUFFERING_NEVER)
            frame.addView(video,FrameLayout.LayoutParams(-1,-1))
            val loader=RobotLoadingPanel(this,true).apply{visibility=View.GONE;setMessage("Connecting…")}
            frame.addView(loader,FrameLayout.LayoutParams(-1,-1))
            cell.addView(frame,LinearLayout.LayoutParams(-1,dp(160)))
            val status=TextView(this).apply{text="Not connected";textSize=12f;setTextColor(Color.DKGRAY)}
            cell.addView(status)
            val tile=Tile(names[i],validated[i]!!,video,status,loader);tiles.add(tile)
            cell.addView(Button(this).apply{text="Connect";isAllCaps=false;setOnClickListener{askLogin(tile)}})
            cell.addView(Button(this).apply{text="Stop";isAllCaps=false;setOnClickListener{release(tile);status.text="Stopped"}})
        }
        setContentView(ScrollView(this).apply{addView(page)})
    }
    private fun askLogin(tile:Tile){
        if(!foreground)return
        val form=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL;setPadding(dp(20),dp(8),dp(20),dp(8))}
        val user=EditText(this).apply{hint="Username (if required)";setSingleLine(true);isSaveEnabled=false}
        val pass=EditText(this).apply{hint="Password (if required)";inputType=InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD;isSaveEnabled=false;importantForAutofill=View.IMPORTANT_FOR_AUTOFILL_NO}
        form.addView(user);form.addView(pass)
        login=AlertDialog.Builder(this).setTitle(tile.name).setView(form).setNegativeButton("Cancel",null).setPositiveButton("Connect",null).create().also{d->
            d.setOnShowListener{d.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener{
                val url=runCatching{CameraAddress.withCredentials(CameraAddress.validate(tile.address),user.text.toString(),pass.text.toString())}.getOrElse{user.error="Check credentials";return@setOnClickListener}
                pass.text.clear();d.dismiss();connect(tile,url)
            }}
            d.show()
        }
    }
    private fun release(tile:Tile){
        tile.deadline?.let{timer.removeCallbacks(it)};tile.deadline=null
        val old=tile.player;tile.player=null;tile.view.player=null
        old?.release();tile.seen=false;tile.loader.visibility=View.GONE
    }
    private fun connect(tile:Tile,url:String){
        if(!foreground)return
        release(tile);tile.status.text="Connecting…";tile.loader.visibility=View.VISIBLE
        try{
            val p=ExoPlayer.Builder(this).build();tile.player=p;tile.view.player=p;p.volume=0f
            fun fail(msg:String){if(tile.player===p){release(tile);tile.status.text=msg}}
            fun arm(){tile.deadline?.let{timer.removeCallbacks(it)};tile.deadline=Runnable{fail("Video timeout; tap Connect to retry")}.also{timer.postDelayed(it,15000)}}
            p.addListener(object:Player.Listener{
                override fun onRenderedFirstFrame(){if(tile.player===p){tile.seen=true;tile.deadline?.let{timer.removeCallbacks(it)};tile.loader.visibility=View.GONE;tile.status.text="Live video received"}}
                override fun onPlaybackStateChanged(state:Int){
                    if(tile.player!==p)return
                    when(state){
                        Player.STATE_BUFFERING->{tile.loader.visibility=View.VISIBLE;tile.loader.setMessage("Buffering…");tile.status.text="Buffering";arm()}
                        Player.STATE_READY->if(tile.seen){tile.deadline?.let{timer.removeCallbacks(it)};tile.loader.visibility=View.GONE;tile.status.text="Live • ready"}else arm()
                        Player.STATE_ENDED->fail("Stream ended")
                    }
                }
                override fun onPlayerError(error:PlaybackException){fail("Connection failed; check camera and credentials")}
            })
            p.setMediaSource(RtspMediaSource.Factory().setForceUseRtpTcp(true).createMediaSource(MediaItem.fromUri(Uri.parse(url))))
            arm();p.prepare();p.playWhenReady=true
        }catch(e:Exception){release(tile);tile.status.text="Unable to initialize video"}
    }
    override fun onStart(){super.onStart();foreground=true}
    override fun onStop(){foreground=false;login?.dismiss();login=null;tiles.forEach{release(it);it.status.text="Stopped"};timer.removeCallbacksAndMessages(null);super.onStop()}
}
''')
(tests/'StreamMetricsTest.kt').write_text('''package com.aitronics.cctv
import org.junit.Assert.*
import org.junit.Test
class StreamMetricsTest{
    @Test fun renderedRate(){assertEquals(25.0,StreamMetrics.fps(100,150,2000)!!,.001);assertNull(StreamMetrics.fps(100,50,1000));assertNull(StreamMetrics.fps(10,20,0))}
    @Test fun resolution(){assertEquals("PASS",StreamMetrics.resolutionResult(1920,1080,"1920x1080"));assertEquals("FAIL",StreamMetrics.resolutionResult(1280,720,"1920x1080"));assertEquals("NOT_TESTED",StreamMetrics.resolutionResult(-1,720,"1920x1080"));assertEquals("INVALID_SPECIFICATION",StreamMetrics.resolutionResult(1920,1080,"2MP"))}
}
''')
