from pathlib import Path
import sys
root=Path(sys.argv[1]);src=root/'app/src/main/java/com/aitronics/cctv';tests=root/'app/src/test/java/com/aitronics/cctv'
def change(path,old,new):
    s=path.read_text();assert s.count(old)==1,(path,old,s.count(old));path.write_text(s.replace(old,new))
change(root/'app/build.gradle.kts','versionCode = 18\n        versionName = "0.2.16"','versionCode = 19\n        versionName = "0.2.17"')
main=src/'MainActivity.kt'
main.write_text(main.read_text().replace('"0.2.16",R.drawable.ui_info','"0.2.17",R.drawable.ui_info').replace('"AItronics 0.2.16"','"AItronics 0.2.17"'))
change(main,'        root.fill(button("Motion test") { startMotionTest() }); root.space(16)','''        root.fill(button("Motion test") { startMotionTest() }); root.space(8)
        clipButton=button("Record video clip") { toggleClipRecording() }
        root.fill(clipButton!!);root.space(16)''')
change(main,'    private var motionTimer:android.os.Handler?=null','''    private var clipRecorder:VideoClipRecorder?=null
    private var clipButton:Button?=null
    private var pendingClip:java.io.File?=null
    private fun cancelClip(){
        val old=clipRecorder;clipRecorder=null;old?.cancel()
        clipButton?.text="Record video clip"
    }
    private fun toggleClipRecording(){
        val existing=clipRecorder
        if(existing!=null){existing.finish();clipButton?.isEnabled=false;clipButton?.text="Finalizing clip…";return}
        val texture=playerView.videoSurfaceView as? TextureView
        val p=player
        if(texture==null||!texture.isAvailable||p==null||!hasFrame||p.playbackState!=Player.STATE_READY){
            Toast.makeText(this,"Connect to live video first",Toast.LENGTH_SHORT).show();return
        }
        if(pendingClip!=null){Toast.makeText(this,"Finish saving the previous clip first",Toast.LENGTH_SHORT).show();return}
        val size=ClipPolicy.size(texture.width,texture.height)
        if(size==null){Toast.makeText(this,"Video surface not ready",Toast.LENGTH_SHORT).show();return}
        val file=runCatching{java.io.File.createTempFile("aitronics_clip_",".mp4",cacheDir)}.getOrElse{
            Toast.makeText(this,"Unable to create recording file",Toast.LENGTH_SHORT).show();return
        }
        lateinit var recorder:VideoClipRecorder
        recorder=VideoClipRecorder(file,size.first,size.second,{
            foreground&&player===p&&hasFrame&&p.playbackState==Player.STATE_READY&&texture.isAvailable
        },{
            texture.getBitmap(size.first,size.second)
        }){saved,message->
            if(clipRecorder!==recorder || isDestroyed || isFinishing || !foreground){saved?.delete();return@VideoClipRecorder}
            clipRecorder=null;clipButton?.isEnabled=true;clipButton?.text="Record video clip"
            if(saved==null){Toast.makeText(this,message,Toast.LENGTH_LONG).show();return@VideoClipRecorder}
            pendingClip=saved
            try{
                startActivityForResult(Intent(Intent.ACTION_CREATE_DOCUMENT).apply{
                    addCategory(Intent.CATEGORY_OPENABLE);type="video/mp4";putExtra(Intent.EXTRA_TITLE,"AItronics_${System.currentTimeMillis()}.mp4")
                },43)
            }catch(e:Exception){pendingClip=null;saved.delete();Toast.makeText(this,"File picker unavailable",Toast.LENGTH_LONG).show()}
        }
        clipRecorder=recorder;clipButton?.text="Stop & save (video only)"
        Toast.makeText(this,"Recording up to 15 seconds of video without audio",Toast.LENGTH_SHORT).show()
        recorder.start()
    }
    private fun saveClipResult(resultCode:Int,data:Intent?){
        val file=pendingClip?:return
        pendingClip=null
        val uri=data?.data
        if(resultCode!=RESULT_OK||uri==null){file.delete();return}
        val dialog=RobotLoadingPanel.dialog(this,"Saving video clip…",false)
        snapshotDialog=dialog;dialog.show()
        Thread{
            val success=runCatching{
                contentResolver.openOutputStream(uri,"w")?.use{out->file.inputStream().use{it.copyTo(out)}}!=null
            }.getOrDefault(false)
            file.delete()
            runOnUiThread{
                if(snapshotDialog===dialog){dialog.dismiss();snapshotDialog=null}
                if(!isDestroyed&&!isFinishing)Toast.makeText(this,if(success)"Video clip saved" else "Video clip save failed",Toast.LENGTH_LONG).show()
            }
        }.start()
    }
    private var motionTimer:android.os.Handler?=null''')
change(main,'    private fun releasePlayer() {\n        stopMotionTest()','    private fun releasePlayer() {\n        cancelClip()\n        stopMotionTest()')
change(main,'        if(requestCode!=41) return','        if(requestCode==43){saveClipResult(resultCode,data);return}\n        if(requestCode!=41) return')
change(main,'    override fun onDestroy() { pendingSnapshot?.recycle(); pendingSnapshot=null; super.onDestroy() }','    override fun onDestroy() { cancelClip();pendingClip?.delete();pendingClip=null;pendingSnapshot?.recycle();pendingSnapshot=null;super.onDestroy() }')
# Ensure controls recover after a cancelled recording.
change(main,'        clipButton?.text="Record video clip"\n    }','        clipButton?.text="Record video clip";clipButton?.isEnabled=true\n    }')
(src/'ClipPolicy.kt').write_text('''package com.aitronics.cctv
object ClipPolicy{
    const val MAX_MS=15000L
    const val FPS=8
    fun size(w:Int,h:Int):Pair<Int,Int>?{
        if(w<16||h<16)return null
        val scale=minOf(1.0,480.0/w,480.0/h)
        val width=(w*scale).toInt()/2*2;val height=(h*scale).toInt()/2*2
        return if(width<16||height<16)null else width to height
    }
}
''')
(src/'VideoClipRecorder.kt').write_text('''package com.aitronics.cctv

import android.graphics.Bitmap
import android.media.MediaCodec
import android.media.MediaCodecInfo
import android.media.MediaFormat
import android.media.MediaMuxer
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import java.io.File
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

/** Explicit, short, foreground video-only recording of decoded frames. No microphone capture. */
class VideoClipRecorder(
    private val file:File,private val width:Int,private val height:Int,
    private val live:()->Boolean,private val capture:()->Bitmap?,
    private val complete:(File?,String)->Unit
){
    private data class Frame(val pixels:IntArray,val pts:Long)
    private val queue=ArrayBlockingQueue<Frame>(2)
    private val accepting=AtomicBoolean(true)
    private val cancelled=AtomicBoolean(false)
    private val handler=Handler(Looper.getMainLooper())
    private var startTime=0L
    private val sample=object:Runnable{
        override fun run(){
            if(!accepting.get()||cancelled.get())return
            val elapsed=SystemClock.elapsedRealtime()-startTime
            if(elapsed>=ClipPolicy.MAX_MS){finish();return}
            if(!live()){cancel();return}
            if(queue.remainingCapacity()>0){
                val bitmap=runCatching{capture()}.getOrNull()
                if(bitmap!=null){
                    try{
                        val pixels=IntArray(width*height)
                        bitmap.getPixels(pixels,0,width,0,0,width,height)
                        queue.offer(Frame(pixels,elapsed*1000L))
                    }catch(e:Exception){cancel();return}finally{bitmap.recycle()}
                }
            }
            handler.postDelayed(this,1000L/ClipPolicy.FPS)
        }
    }
    fun start(){startTime=SystemClock.elapsedRealtime();Thread{encode()}.start();handler.post(sample)}
    fun finish(){accepting.set(false);handler.removeCallbacks(sample)}
    fun cancel(){cancelled.set(true);finish();queue.clear()}
    private fun encode(){
        var codec:MediaCodec?=null;var muxer:MediaMuxer?=null
        var started=false;var muxStarted=false;var success=false
        var track=-1;var count=0;var written=0;var lastPts=-1L;var eos=false
        var message="Video recording failed or encoder unsupported"
        try{
            val format=MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_AVC,width,height)
            format.setInteger(MediaFormat.KEY_COLOR_FORMAT,MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420Flexible)
            format.setInteger(MediaFormat.KEY_BIT_RATE,500000)
            format.setInteger(MediaFormat.KEY_FRAME_RATE,ClipPolicy.FPS)
            format.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL,1)
            val c=MediaCodec.createEncoderByType(MediaFormat.MIMETYPE_VIDEO_AVC);codec=c
            c.configure(format,null,null,MediaCodec.CONFIGURE_FLAG_ENCODE);c.start();started=true
            val m=MediaMuxer(file.absolutePath,MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4);muxer=m
            val info=MediaCodec.BufferInfo()
            val deadline=startTime+ClipPolicy.MAX_MS+12000
            var pending:Frame?=null
            var sentEos=false
            while(!cancelled.get()&&!eos&&SystemClock.elapsedRealtime()<deadline){
                if(pending==null&& !sentEos)pending=queue.poll(10,TimeUnit.MILLISECONDS)
                if(!sentEos&&(pending!=null||(!accepting.get()&&queue.isEmpty()))){
                    val index=c.dequeueInputBuffer(5000)
                    if(index>=0){
                        val frame=pending
                        if(frame!=null){
                            val image=c.getInputImage(index)?:error("Flexible YUV input unavailable")
                            require(image.planes.size>=3)
                            val planes=image.planes
                            fun put(plane:Int,x:Int,y:Int,value:Int){
                                val p=planes[plane]
                                val position=p.buffer.position()+y*p.rowStride+x*p.pixelStride
                                require(position<p.buffer.limit())
                                p.buffer.put(position,value.coerceIn(0,255).toByte())
                            }
                            for(y in 0 until height)for(x in 0 until width){
                                val rgb=frame.pixels[y*width+x]
                                val r=(rgb ushr 16) and 255;val g=(rgb ushr 8) and 255;val b=rgb and 255
                                put(0,x,y,((66*r+129*g+25*b+128) shr 8)+16)
                                if(x%2==0&&y%2==0){
                                    put(1,x/2,y/2,((-38*r-74*g+112*b+128) shr 8)+128)
                                    put(2,x/2,y/2,((112*r-94*g-18*b+128) shr 8)+128)
                                }
                            }
                            lastPts=maxOf(lastPts+1,frame.pts)
                            c.queueInputBuffer(index,0,width*height*3/2,lastPts,0)
                            count++;pending=null
                        }else{
                            c.queueInputBuffer(index,0,0,maxOf(0L,lastPts+125000L),MediaCodec.BUFFER_FLAG_END_OF_STREAM)
                            sentEos=true
                        }
                    }
                }
                var output=c.dequeueOutputBuffer(info,5000)
                while(output!=MediaCodec.INFO_TRY_AGAIN_LATER){
                    if(output==MediaCodec.INFO_OUTPUT_FORMAT_CHANGED){
                        require(!muxStarted);track=m.addTrack(c.outputFormat);m.start();muxStarted=true
                    }else if(output>=0){
                        try{
                            val buffer=c.getOutputBuffer(output)
                            if(info.size>0&&(info.flags and MediaCodec.BUFFER_FLAG_CODEC_CONFIG)==0){
                                require(muxStarted&&buffer!=null)
                                buffer.position(info.offset);buffer.limit(info.offset+info.size)
                                m.writeSampleData(track,buffer,info);written++
                            }
                            if((info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM)!=0)eos=true
                        }finally{c.releaseOutputBuffer(output,false)}
                    }
                    if(eos)break
                    output=c.dequeueOutputBuffer(info,0)
                }
            }
            if(!cancelled.get()&&eos&&muxStarted&&written>=4&&count>=4){
                m.stop();muxStarted=false;success=file.length()>0
                if(success)message="Video clip ready"
            }else if(!cancelled.get())message="Clip incomplete: record at least one second of stable video"
        }catch(e:Exception){success=false}
        finally{
            accepting.set(false)
            if(started)runCatching{codec?.stop()}
            runCatching{codec?.release()}
            if(muxStarted)runCatching{muxer?.stop()}
            runCatching{muxer?.release()}
            queue.clear()
            if(cancelled.get()||!success)file.delete()
            handler.post{
                handler.removeCallbacks(sample)
                if(cancelled.get()){file.delete();complete(null,"Recording cancelled")}
                else complete(if(success)file else null,message)
            }
        }
    }
}
''')
(tests/'ClipPolicyTest.kt').write_text('''package com.aitronics.cctv
import org.junit.Assert.*
import org.junit.Test
class ClipPolicyTest{
    @Test fun boundedSize(){
        assertEquals(480 to 270,ClipPolicy.size(1920,1080))
        assertEquals(270 to 480,ClipPolicy.size(1080,1920))
        assertNull(ClipPolicy.size(0,100))
        val size=ClipPolicy.size(639,479)!!
        assertTrue(size.first<=480&&size.second<=480&&size.first%2==0&&size.second%2==0)
    }
}
''')
