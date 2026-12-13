from pathlib import Path
import sys
root=Path(sys.argv[1]);src=root/'app/src/main/java/com/aitronics/cctv';tests=root/'app/src/test/java/com/aitronics/cctv'
def change(path,old,new):
    s=path.read_text();assert s.count(old)==1,(path,old,s.count(old));path.write_text(s.replace(old,new))
change(root/'app/build.gradle.kts','versionCode = 20\n        versionName = "0.2.18"','versionCode = 21\n        versionName = "0.2.19"')
main=src/'MainActivity.kt'
main.write_text(main.read_text().replace('"0.2.18",R.drawable.ui_info','"0.2.19",R.drawable.ui_info').replace('"AItronics 0.2.18"','"AItronics 0.2.19"'))
# A malformed saved entry must not hide all subsequent valid entries.
change(main,'        runCatching { val arr = JSONArray(raw); for(i in 0 until arr.length()) { val o = arr.getJSONObject(i); val address = CameraAddress.validate(o.getString("address")).toASCIIString(); cameras.add(Camera(o.getString("name"), address)) } }','''        val arr=runCatching{JSONArray(raw)}.getOrNull()?:return
        for(i in 0 until arr.length()){
            runCatching{
                val o=arr.getJSONObject(i)
                val address=CameraAddress.validate(o.getString("address")).toASCIIString()
                cameras.add(Camera(o.getString("name"),address))
            }
        }''')
# Preserve percent-encoded RTSP paths when attaching credentials; never decode reserved path separators.
p=src/'CameraAddress.kt'
change(p,'        return URI("rtsp", "$username:$password", uri.host, uri.port, uri.path, null, null).toASCIIString()','''        val safe=validate(uri.toASCIIString())
        val authority=URI("rtsp","$username:$password",safe.host,safe.port,null,null,null).toASCIIString()
        return authority+safe.rawPath.orEmpty()''')
# Do not expose a non-verified input URI when credentials are empty.
change(p,'        if (username.isBlank()) return uri.toASCIIString()','        if (username.isBlank()) return validate(uri.toASCIIString()).toASCIIString()')
# Bound read duration in addition to byte cap and per-socket timeout.
p=src/'OnvifMedia.kt'
change(p,'                val out=ByteArrayOutputStream(); val buf=ByteArray(4096)\n                while(true) { val n=input.read(buf); if(n<0) break; require(out.size()+n<=MAX); out.write(buf,0,n) }','''                val out=ByteArrayOutputStream(); val buf=ByteArray(4096)
                val deadline=System.nanoTime()+8_000_000_000L
                while(true) {
                    require(System.nanoTime()<deadline){"ONVIF response deadline exceeded"}
                    val n=input.read(buf); if(n<0) break
                    require(out.size()+n<=MAX); out.write(buf,0,n)
                }''')
# A failed/abandoned auth challenge must be cancelled, including reload and activity destruction.
p=src/'CameraWebActivity.kt'
change(p,'    private var authDialog:AlertDialog?=null','''    private var authDialog:AlertDialog?=null
    private var pendingAuth:HttpAuthHandler?=null
    private var absoluteDeadline=0L
    private fun cancelAuth(){
        pendingAuth?.cancel();pendingAuth=null
        authDialog?.dismiss();authDialog=null
    }
    private fun armPageTimeout(){
        clock.removeCallbacks(timeout)
        val remaining=(absoluteDeadline-android.os.SystemClock.elapsedRealtime()).coerceAtLeast(0L)
        clock.postDelayed(timeout,remaining)
    }''')
change(p,'        clock.removeCallbacks(timeout); authDialog?.dismiss(); authDialog=null','''        clock.removeCallbacks(timeout);cancelAuth()
        val previous=web
        web=null
        previous?.let{it.stopLoading();page.removeView(it);it.destroy()}
        absoluteDeadline=android.os.SystemClock.elapsedRealtime()+25000L''')
change(p,'            clock.postDelayed(timeout,25000)\n            web?.loadUrl("https://$host/")','            armPageTimeout()\n            web?.loadUrl("https://$host/")')
change(p,'        authDialog?.dismiss(); authDialog=null\n        loading.visibility=View.GONE; errorText.text=message; problem.visibility=View.VISIBLE','        cancelAuth()\n        loading.visibility=View.GONE; errorText.text=message; problem.visibility=View.VISIBLE')
change(p,'            if(failed)return\n            if(url==null','            if(failed||web!==view)return\n            if(url==null')
change(p,'            clock.removeCallbacks(timeout); clock.postDelayed(timeout,25000)','            armPageTimeout()')
change(p,'            if(!failed){ clock.removeCallbacks(timeout); loading.visibility=View.GONE }','            if(!failed&&web===view){ clock.removeCallbacks(timeout); loading.visibility=View.GONE; absoluteDeadline=android.os.SystemClock.elapsedRealtime()+25000L }')
change(p,'            handler.cancel()\n            showError("Camera HTTPS certificate is not trusted or valid. Select Certificate help for secure setup.")','            handler.cancel()\n            if(web===view)showError("Camera HTTPS certificate is not trusted or valid. Select Certificate help for secure setup.")')
change(p,'if(request.isForMainFrame && !failed) showError','if(request.isForMainFrame && !failed && web===view) showError')
change(p,'if(request.isForMainFrame && !failed && error.statusCode>=400','if(request.isForMainFrame && !failed && web===view && error.statusCode>=400')
change(p,'            if(failed || authHost!=host || authAttempts>=3){handler.cancel(); showError("Camera login was not accepted.");return}','''            if(web!==view){handler.cancel();return}
            if(failed || authHost!=host || authAttempts>=3){handler.cancel(); showError("Camera login was not accepted.");return}''')
change(p,'            authDialog?.dismiss()\n            authDialog=AlertDialog.Builder','            cancelAuth();pendingAuth=handler\n            authDialog=AlertDialog.Builder')
change(p,'                    handler.proceed(user.text.toString(),secret); clock.postDelayed(timeout,25000)','''                    if(pendingAuth!==handler)return@setPositiveButton
                    pendingAuth=null;authDialog=null
                    absoluteDeadline=android.os.SystemClock.elapsedRealtime()+25000L
                    handler.proceed(user.text.toString(),secret);armPageTimeout()''')
change(p,'}.setNegativeButton("Cancel"){_,_->handler.cancel();showError("Camera login cancelled.")}\n                .setOnCancelListener {handler.cancel();showError("Camera login cancelled.")}','}.setNegativeButton("Cancel"){_,_->showError("Camera login cancelled.")}\n                .setOnCancelListener {showError("Camera login cancelled.")}')
change(p,'        clock.removeCallbacksAndMessages(null); authDialog?.dismiss()','        clock.removeCallbacksAndMessages(null);cancelAuth()')
change(p,'            page.removeView(view); view.destroy(); web=null; showError("WebView stopped. Close this screen and open the camera again."); return true','''            val current=web===view
            page.removeView(view);if(current)web=null;view.destroy()
            if(current)showError("WebView stopped. Close this screen and open the camera again.")
            return true''')
# Prevent stale report export after changing expected values or manual results.
p=src/'IpcDiagnosticsActivity.kt'
change(p,'    private val operatorChecks=linkedMapOf<String,Spinner>()','''    private val operatorChecks=linkedMapOf<String,Spinner>()
    private var verifiedInputs:List<String>?=null
    private fun inputs()=listOf(expectedModel.text.toString().trim(),expectedSerial.text.toString().trim(),expectedFirmware.text.toString().trim())+
        operatorChecks.values.map{it.selectedItemPosition.toString()}''')
change(p,'            if(report.isNotEmpty()) startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).apply{type="text/plain";putExtra(Intent.EXTRA_TEXT,report)},"Share report"))','''            if(report.isNotEmpty()&&verifiedInputs==inputs()) startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).apply{type="text/plain";putExtra(Intent.EXTRA_TEXT,report)},"Share report"))
            else Toast.makeText(this@IpcDiagnosticsActivity,"Inputs changed. Run camera tests again before sharing.",Toast.LENGTH_LONG).show()''')
change(p,'        val ticket=++generation','        val ticket=++generation\n        verifiedInputs=null\n        val inputSnapshot=inputs()')
change(p,'                report=formatted;result.text=formatted;loader.visibility=View.GONE;run.isEnabled=true;share.isEnabled=true','                verifiedInputs=inputSnapshot\n                report=formatted;result.text=formatted;loader.visibility=View.GONE;run.isEnabled=true;share.isEnabled=true')
# Ensure temporary clip output is nonempty, finalized, and readable by the platform before claiming success.
p=src/'VideoClipRecorder.kt'
change(p,'                m.stop();muxStarted=false;success=file.length()>0','''                m.stop();muxStarted=false
                val extractor=android.media.MediaExtractor()
                try{
                    extractor.setDataSource(file.absolutePath)
                    val videoTrack=(0 until extractor.trackCount).firstOrNull{i->extractor.getTrackFormat(i).getString(MediaFormat.KEY_MIME)?.startsWith("video/")==true}
                    if(videoTrack!=null){extractor.selectTrack(videoTrack);success=file.length()>0&&extractor.sampleTime>=0}
                }finally{extractor.release()}''')
(tests/'ProductionRegressionTest.kt').write_text('''package com.aitronics.cctv
import org.junit.Test
import org.junit.Assert.*
class ProductionRegressionTest {
    @Test fun credentialsPreserveEncodedStreamPath(){
        val uri=CameraAddress.validate("rtsp://192.168.1.88:8554/live%2Fmain%2520")
        val encoded=java.net.URI(CameraAddress.withCredentials(uri,"operator","p@ss word"))
        assertEquals(uri.rawPath,encoded.rawPath)
        assertEquals(uri.host,encoded.host)
        assertEquals(uri.port,encoded.port)
        assertEquals("operator:p@ss word",encoded.userInfo)
    }
    @Test fun rejectsInvalidUriEvenWithoutCredentials(){
        assertTrue(runCatching{CameraAddress.withCredentials(java.net.URI("rtsp://8.8.8.8/live"),"","")}.isFailure)
    }
}
''')
