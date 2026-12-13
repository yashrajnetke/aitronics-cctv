from pathlib import Path
import sys
root=Path(sys.argv[1]);src=root/'app/src/main/java/com/aitronics/cctv';tests=root/'app/src/test/java/com/aitronics/cctv'
def change(path,old,new):
    s=path.read_text();assert s.count(old)==1,(path,old,s.count(old));path.write_text(s.replace(old,new))
change(root/'app/build.gradle.kts','versionCode = 17\n        versionName = "0.2.15"','versionCode = 18\n        versionName = "0.2.16"')
main=src/'MainActivity.kt'
main.write_text(main.read_text().replace('"0.2.15",R.drawable.ui_info','"0.2.16",R.drawable.ui_info').replace('"AItronics 0.2.15"','"AItronics 0.2.16"'))
change(main,'        root.fill(button("Multi-camera view") { openMultiCamera() }); root.space(16)','''        root.fill(button("Multi-camera view") { openMultiCamera() }); root.space(8)
        root.fill(button("PTZ controls") { openPtz() }); root.space(8)
        root.fill(button("Motion test") { startMotionTest() }); root.space(16)''')
change(main,'    private fun openMultiCamera() {','''    private var motionTimer:android.os.Handler?=null
    private var motionOutput:TextView?=null
    private fun stopMotionTest(){
        motionTimer?.removeCallbacksAndMessages(null);motionTimer=null
        motionOutput?.text="Motion test stopped";motionOutput=null
    }
    private fun startMotionTest(){
        val p=player
        val surface=playerView.videoSurfaceView as? TextureView
        if(p==null||!hasFrame||surface==null||!surface.isAvailable){
            Toast.makeText(this,"Connect to a live camera first",Toast.LENGTH_SHORT).show();return
        }
        stopMotionTest()
        val output=label("Sampling camera image…",14f,white).apply{setPadding(dp(20),dp(16),dp(20),dp(16))}
        motionOutput=output
        val dialog=AlertDialog.Builder(this).setTitle("Foreground motion test").setView(output)
            .setMessage("Image-change detection only. Camera movement and lighting may trigger it. Not a security alarm.")
            .setPositiveButton("Stop",null).create()
        val detector=MotionTest()
        val timer=android.os.Handler(android.os.Looper.getMainLooper())
        motionTimer=timer
        val sampler=object:Runnable{
            override fun run(){
                if(!dialog.isShowing||motionTimer!==timer)return
                if(player!==p||!hasFrame||!foreground||p.playbackState!=Player.STATE_READY){
                    detector.reset();output.text="Waiting for live video…"
                }else{
                    val bitmap=runCatching{surface.getBitmap(64,36)}.getOrNull()
                    if(bitmap!=null){
                        val pixels=IntArray(64*36)
                        try{bitmap.getPixels(pixels,0,64,0,0,64,36)
                            val sample=detector.sample(pixels)
                            output.text=if(sample==null)"Establishing baseline…" else
                                String.format(java.util.Locale.US,"Changed image area: %.1f%%\\n%s",sample.changed*100,if(sample.motion)"Image motion detected" else "No sustained image motion")
                        }finally{bitmap.recycle()}
                    }else{detector.reset();output.text="Frame not available"}
                }
                timer.postDelayed(this,1000)
            }
        }
        dialog.setOnDismissListener{if(motionTimer===timer)stopMotionTest()}
        dialog.show();timer.post(sampler)
    }
    private fun openPtz(){
        val address=requestedAddress
        if(address==null||!hasFrame){Toast.makeText(this,"Connect to a live PTZ camera first",Toast.LENGTH_SHORT).show();return}
        val camera=player
        val content=column().apply{setPadding(dp(16),dp(8),dp(16),dp(8))}
        val result=label("Checking PTZ support…",14f,white)
        content.fill(result)
        val loader=RobotLoadingPanel(this).apply{setMessage("Checking PTZ capability…")}
        content.fill(loader)
        val buttons=mutableListOf<Button>()
        var controller:OnvifMedia.PtzTarget?=null
        var network:android.net.Network?=null
        val dialog=AlertDialog.Builder(this).setTitle("PTZ camera controls").setView(content).setNegativeButton("Close",null).create()
        var generation=0
        fun available()=dialog.isShowing && player===camera && foreground && !isFinishing
        fun move(x:Float,y:Float){
            val target=controller?:return
            val n=network?:return
            if(!available())return
            val ticket=++generation
            buttons.forEach{it.isEnabled=false};loader.visibility=View.VISIBLE;loader.setMessage("Moving camera…")
            Thread{
                val ok=runCatching{OnvifMedia.relativeStep(target,x,y){u->n.openConnection(u.toURL()) as java.net.HttpURLConnection}}.isSuccess
                runOnUiThread{
                    if(ticket!=generation||!available())return@runOnUiThread
                    loader.visibility=View.GONE
                    result.text=if(ok)"Camera acknowledged the move. Check the live image." else "Move failed or unsupported. No automatic retry."
                    buttons.forEach{it.isEnabled=ok}
                }
            }.start()
        }
        for((name,axis) in listOf("Up" to (0f to .1f),"Left" to (-.1f to 0f),"Right" to (.1f to 0f),"Down" to (0f to -.1f))){
            val b=button(name){move(axis.first,axis.second)};b.isEnabled=false;buttons.add(b);content.fill(b)
        }
        dialog.setOnDismissListener{generation++}
        dialog.show()
        val host=CameraAddress.validate(address).host
        val cm=getSystemService(android.net.ConnectivityManager::class.java)
        Thread{
            val selected=runCatching{
                (listOfNotNull(cm.activeNetwork)+cm.allNetworks.toList()).distinct().filter{n->
                    val c=cm.getNetworkCapabilities(n)
                    c!=null&&!c.hasTransport(android.net.NetworkCapabilities.TRANSPORT_VPN)&&
                    (c.hasTransport(android.net.NetworkCapabilities.TRANSPORT_WIFI)||c.hasTransport(android.net.NetworkCapabilities.TRANSPORT_ETHERNET))
                }.take(4).firstOrNull{n->
                    runCatching{n.socketFactory.createSocket().use{it.connect(java.net.InetSocketAddress(host,80),1500)}}.isSuccess
                }
            }.getOrNull()
            val target=selected?.let{n->runCatching{OnvifMedia.ptzTarget(address){u->n.openConnection(u.toURL()) as java.net.HttpURLConnection}}.getOrNull()}
            runOnUiThread{
                if(!available())return@runOnUiThread
                loader.visibility=View.GONE;controller=target;network=selected
                result.text=if(target!=null)"PTZ relative pan/tilt available. Each press moves one small step." else "PTZ unavailable: fixed camera, unmatched profile, unsupported space or ONVIF authentication required."
                buttons.forEach{it.isEnabled=target!=null}
            }
        }.start()
    }
    private fun openMultiCamera() {''')
change(main,'    private fun releasePlayer() {','    private fun releasePlayer() {\n        stopMotionTest()')
change(src/'OnvifMedia.kt','    fun deviceInformation(ip:String,open:(URI)->HttpURLConnection):Map<String,String> {','''    private const val PTZ="http://www.onvif.org/ver20/ptz/wsdl"
    private const val SPACE="http://www.onvif.org/ver10/tptz/PanTiltSpaces/TranslationGenericSpace"
    data class PtzTarget(val ip:String,val endpoint:String,val profile:String,val xmin:Float,val xmax:Float,val ymin:Float,val ymax:Float)
    fun ptzTarget(address:String,open:(URI)->HttpURLConnection):PtzTarget? {
        val stream=CameraAddress.validate(address)
        val ip=stream.host
        val caps=parse(request("http://$ip/onvif/device_service",ip,DEVICE,"GetCapabilities","<d:GetCapabilities><d:Category>All</d:Category></d:GetCapabilities>",open))
        val ptz=element(caps,"PTZ")?.let{element(it,"XAddr")?.textContent?.trim()}?.takeIf{validEndpoint(it,ip)}?:return null
        val media=element(caps,"Media")?.let{element(it,"XAddr")?.textContent?.trim()}?.takeIf{validEndpoint(it,ip)}?:return null
        val profiles=parse(request(media,ip,MEDIA,"GetProfiles","<m:GetProfiles/>",open)).getElementsByTagNameNS(MEDIA,"Profiles")
        val matching=mutableListOf<Pair<String,String>>()
        for(i in 0 until minOf(profiles.length,4)){
            val profile=profiles.item(i) as? Element?:continue
            val token=profile.getAttribute("token").takeIf{it.isNotBlank()&&it.length<=256}?:continue
            val config=element(profile,"PTZConfiguration")?.getAttribute("token")?.takeIf{it.isNotBlank()&&it.length<=256}?:continue
            val body="<m:GetStreamUri><m:StreamSetup><t:Stream>RTP-Unicast</t:Stream><t:Transport><t:Protocol>RTSP</t:Protocol></t:Transport></m:StreamSetup><m:ProfileToken>${escape(token)}</m:ProfileToken></m:GetStreamUri>"
            val found=runCatching{streamAddress(request(media,ip,MEDIA,"GetStreamUri",body,open),ip)}.getOrNull()
            if(found!=null && Reliability.streamKey(found)==Reliability.streamKey(address))matching.add(token to config)
        }
        val match=matching.singleOrNull()?:return null
        val options=parse(request(ptz,ip,PTZ,"GetConfigurationOptions","<p:GetConfigurationOptions xmlns:p='$PTZ'><p:ConfigurationToken>${escape(match.second)}</p:ConfigurationToken></p:GetConfigurationOptions>",open))
        val spaces=options.getElementsByTagNameNS("*","RelativePanTiltTranslationSpace")
        for(i in 0 until spaces.length){
            val node=spaces.item(i) as? Element?:continue
            if(element(node,"URI")?.textContent?.trim()!=SPACE)continue
            fun limit(axis:String,side:String):Float?=element(node,axis)?.let{element(it,side)?.textContent?.toFloatOrNull()}?.takeIf{it.isFinite()}
            val xmin=limit("XRange","Min")?:continue;val xmax=limit("XRange","Max")?:continue
            val ymin=limit("YRange","Min")?:continue;val ymax=limit("YRange","Max")?:continue
            if(xmin<=-.1f&&xmax>=.1f&&ymin<=-.1f&&ymax>=.1f)return PtzTarget(ip,ptz,match.first,xmin,xmax,ymin,ymax)
        }
        return null
    }
    fun relativeStep(target:PtzTarget,x:Float,y:Float,open:(URI)->HttpURLConnection){
        require(PtzPolicy.allowed(x,y,target.xmin,target.xmax,target.ymin,target.ymax))
        val body="<p:RelativeMove xmlns:p='$PTZ'><p:ProfileToken>${escape(target.profile)}</p:ProfileToken><p:Translation><t:PanTilt x='$x' y='$y' space='$SPACE'/></p:Translation></p:RelativeMove>"
        val response=parse(request(target.endpoint,target.ip,PTZ,"RelativeMove",body,open))
        require(element(response,"RelativeMoveResponse")!=null){"No move acknowledgement"}
    }
    fun deviceInformation(ip:String,open:(URI)->HttpURLConnection):Map<String,String> {''')
(src/'PtzPolicy.kt').write_text('''package com.aitronics.cctv
object PtzPolicy{
    fun allowed(x:Float,y:Float,xmin:Float,xmax:Float,ymin:Float,ymax:Float):Boolean =
        x.isFinite()&&y.isFinite()&&kotlin.math.abs(x)<=.1f&&kotlin.math.abs(y)<=.1f&&
            (x==0f)!=(y==0f)&&x in xmin..xmax&&y in ymin..ymax
}
''')
# Explicit parentheses avoid ambiguity around Kotlin infix equality.
p=src/'PtzPolicy.kt'
p.write_text(p.read_text().replace('(x==0f)!=(y==0f)&&','((x==0f)!=(y==0f))&&'))
(src/'MotionTest.kt').write_text('''package com.aitronics.cctv
class MotionTest{
    data class Sample(val changed:Double,val motion:Boolean)
    private var previous:IntArray?=null
    private var streak=0
    fun reset(){previous=null;streak=0}
    fun sample(pixels:IntArray):Sample? {
        require(pixels.isNotEmpty()&&pixels.size<=4096)
        val current=IntArray(pixels.size){i->val c=pixels[i];(77*((c ushr 16) and 255)+150*((c ushr 8) and 255)+29*(c and 255)) ushr 8}
        val old=previous;previous=current
        if(old==null||old.size!=current.size){streak=0;return null}
        val offset=current.indices.sumOf{current[it]-old[it]}.toDouble()/current.size
        val changed=current.indices.count{kotlin.math.abs(current[it]-old[it]-offset)>=24}.toDouble()/current.size
        streak=if(changed>=.12)(streak+1).coerceAtMost(2) else 0
        return Sample(changed,streak>=2)
    }
}
''')
(tests/'PtzMotionTest.kt').write_text('''package com.aitronics.cctv
import org.junit.Test
import org.junit.Assert.*
class PtzMotionTest{
    @Test fun safeSteps(){
        assertTrue(PtzPolicy.allowed(.1f,0f,-1f,1f,-1f,1f))
        assertFalse(PtzPolicy.allowed(1f,0f,-1f,1f,-1f,1f))
        assertFalse(PtzPolicy.allowed(.1f,.1f,-1f,1f,-1f,1f))
        assertFalse(PtzPolicy.allowed(Float.NaN,0f,-1f,1f,-1f,1f))
    }
    @Test fun motionRequiresSustainedLocalChange(){
        val d=MotionTest();val black=IntArray(100){0xff000000.toInt()}
        val white=IntArray(100){0xffffffff.toInt()}
        assertNull(d.sample(black));assertFalse(d.sample(white)!!.motion)
        d.reset();d.sample(black)
        val pattern=IntArray(100){if(it<30)0xffffffff.toInt() else 0xff000000.toInt()}
        assertFalse(d.sample(pattern)!!.motion);assertTrue(d.sample(black)!!.motion)
        d.reset();assertNull(d.sample(black))
    }
}
''')
