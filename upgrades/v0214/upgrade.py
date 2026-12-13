from pathlib import Path
import sys
root=Path(sys.argv[1]); src=root/'app/src/main/java/com/aitronics/cctv'; tests=root/'app/src/test/java/com/aitronics/cctv'
def change(path,old,new):
    s=path.read_text(); assert s.count(old)==1,(path,old,s.count(old)); path.write_text(s.replace(old,new))
change(root/'app/build.gradle.kts','versionCode = 15\n        versionName = "0.2.13"','versionCode = 16\n        versionName = "0.2.14"')
main=src/'MainActivity.kt'
main.write_text(main.read_text().replace('"0.2.13",R.drawable.ui_info','"0.2.14",R.drawable.ui_info').replace('"AItronics 0.2.13"','"AItronics 0.2.14"'))
change(root/'app/src/main/AndroidManifest.xml','        <activity android:name=".PoeCameraActivity" android:exported="false" />','        <activity android:name=".PoeCameraActivity" android:exported="false" />\n        <activity android:name=".IpcDiagnosticsActivity" android:exported="false" />')
change(src/'PoeCameraActivity.kt','        add(button("Open Wi-Fi settings / choose network") { openWifiSettings() })','''        add(button("Open Wi-Fi settings / choose network") { openWifiSettings() })
        add(button("IPC diagnostics and test report") {
            startActivity(Intent(this,IpcDiagnosticsActivity::class.java).putExtra("cameraHost",cameraHost))
        })''')
change(src/'OnvifMedia.kt','    fun resolve(ip:String,discovered:String?,open:(URI)->HttpURLConnection):String? {','''    fun deviceInformation(ip:String,open:(URI)->HttpURLConnection):Map<String,String> {
        require(CameraAddress.isPrivateIpv4(ip))
        val doc=parse(request("http://$ip/onvif/device_service",ip,DEVICE,"GetDeviceInformation","<d:GetDeviceInformation/>",open))
        val response=element(doc,"GetDeviceInformationResponse") ?: error("No device information response")
        return listOf("Manufacturer","Model","FirmwareVersion","SerialNumber","HardwareId").mapNotNull { key ->
            element(response,key)?.textContent?.trim()?.take(160)?.filterNot { it.isISOControl() }?.takeIf { it.isNotBlank() }?.let { key to it }
        }.toMap()
    }
    fun resolve(ip:String,discovered:String?,open:(URI)->HttpURLConnection):String? {''')
(src/'IpcReport.kt').write_text('''package com.aitronics.cctv
enum class TestResult { PASS, FAIL, NOT_TESTED }
data class IpcCheck(val name:String,val result:TestResult,val detail:String)
object IpcReport {
    fun overall(rows:List<IpcCheck>):String=when {
        rows.any{it.result==TestResult.FAIL}->"FAIL"
        rows.isEmpty() || rows.any{it.result==TestResult.NOT_TESTED}->"INCOMPLETE"
        else->"PASS"
    }
    fun format(host:String,rows:List<IpcCheck>):String =
        "AItronics IPC diagnostic report\\nCamera: $host\\nOverall: "+overall(rows)+"\\n\\n"+
            rows.joinToString("\\n"){ it.name+": "+it.result+" — "+it.detail }
}
''')
(src/'IpcDiagnosticsActivity.kt').write_text('''package com.aitronics.cctv
import android.app.Activity
import android.content.Intent
import android.graphics.Color
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.os.Bundle
import android.os.SystemClock
import android.view.View
import android.widget.*
import java.net.InetSocketAddress
import java.net.HttpURLConnection

class IpcDiagnosticsActivity:Activity() {
    private lateinit var host:String
    private lateinit var result:TextView
    private lateinit var run:Button
    private lateinit var share:Button
    private lateinit var loader:RobotLoadingPanel
    private var report=""
    @Volatile private var generation=0
    private fun dp(n:Int)=(n*resources.displayMetrics.density+.5f).toInt()
    override fun onCreate(state:Bundle?) {
        super.onCreate(state)
        host=intent.getStringExtra("cameraHost").orEmpty()
        if(!CameraAddress.isPrivateIpv4(host)){finish();return}
        val content=LinearLayout(this).apply { orientation=LinearLayout.VERTICAL;setPadding(dp(20),dp(48),dp(20),dp(40));setBackgroundColor(Color.WHITE) }
        content.addView(Button(this).apply{text="Back";setOnClickListener{finish()}})
        content.addView(TextView(this).apply{text="IPC Diagnostics\\n$host";textSize=22f;setTextColor(Color.rgb(20,33,56))})
        content.addView(TextView(this).apply{text="Read-only camera diagnostics. Unverified functions and factory specifications are not marked PASS.";setTextColor(Color.DKGRAY)})
        run=Button(this).apply{text="Run camera tests";setOnClickListener{testCamera()}}
        content.addView(run)
        loader=RobotLoadingPanel(this).apply{setMessage("Testing camera…");visibility=View.GONE}
        content.addView(loader)
        result=TextView(this).apply{textSize=15f;setTextIsSelectable(true);setTextColor(Color.rgb(20,33,56));setPadding(0,dp(16),0,dp(16))}
        content.addView(result)
        share=Button(this).apply{text="Share diagnostic report";isEnabled=false;setOnClickListener{
            if(report.isNotEmpty()) startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).apply{type="text/plain";putExtra(Intent.EXTRA_TEXT,report)},"Share report"))
        }}
        content.addView(share)
        setContentView(ScrollView(this).apply{addView(content)})
    }
    private fun testCamera(){
        val ticket=++generation
        run.isEnabled=false;share.isEnabled=false;loader.visibility=View.VISIBLE;result.text="";report=""
        val cm=getSystemService(ConnectivityManager::class.java)
        Thread {
            val rows=mutableListOf<IpcCheck>()
            fun check(n:String,r:TestResult,d:String){rows.add(IpcCheck(n,r,d))}
            val networks=runCatching{(listOfNotNull(cm.activeNetwork)+cm.allNetworks.toList()).distinct().filter{
                val c=cm.getNetworkCapabilities(it)
                c!=null && !c.hasTransport(NetworkCapabilities.TRANSPORT_VPN) &&
                (c.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)||c.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET))
            }}.getOrDefault(emptyList())
            check("Connected local network",if(networks.isEmpty())TestResult.FAIL else TestResult.PASS,if(networks.isEmpty())"Connect Wi-Fi or Ethernet" else "Local transport available")
            fun tcp(n:Network,port:Int):Long?=runCatching {
                val start=SystemClock.elapsedRealtime()
                n.socketFactory.createSocket().use{it.connect(InetSocketAddress(host,port),1500)}
                SystemClock.elapsedRealtime()-start
            }.getOrNull()
            var chosen:Network?=null
            for(n in networks.take(4)){
                if(ticket!=generation)return@Thread
                if(tcp(n,443)!=null||tcp(n,554)!=null||tcp(n,80)!=null){chosen=n;break}
            }
            val n=chosen
            if(n!=null){
                val https=tcp(n,443);val rtsp=tcp(n,554)
                check("Camera HTTPS TCP port 443",if(https!=null)TestResult.PASS else TestResult.NOT_TESTED,https?.let{"$it ms TCP connect; not TLS or login verification"}?:"Default port unavailable")
                check("Camera RTSP TCP port 554",if(rtsp!=null)TestResult.PASS else TestResult.NOT_TESTED,rtsp?.let{"$it ms TCP connect; not stream verification"}?:"Default port unavailable")
                if(ticket!=generation)return@Thread
                val info=runCatching{OnvifMedia.deviceInformation(host){u->n.openConnection(u.toURL()) as HttpURLConnection}}.getOrDefault(emptyMap())
                for(key in listOf("Manufacturer","Model","SerialNumber","FirmwareVersion","HardwareId")){
                    val value=info[key]
                    check(key,if(value!=null)TestResult.PASS else TestResult.NOT_TESTED,value?.let{"Reported by camera: $it (not compared to specification)"}?:"No unauthenticated ONVIF response")
                }
                if(ticket!=generation)return@Thread
                val stream=runCatching{OnvifMedia.resolve(host,null){u->n.openConnection(u.toURL()) as HttpURLConnection}}.getOrNull()
                check("ONVIF stream discovery",if(stream!=null)TestResult.PASS else TestResult.NOT_TESTED,if(stream!=null)"Same-host RTSP URI received; playback not verified" else "Unavailable or requires authentication")
            }else{
                check("Camera network reachability",TestResult.FAIL,"No response on default HTTPS/HTTP/RTSP ports")
                check("ONVIF device information",TestResult.NOT_TESTED,"No reachable network")
            }
            for(name in listOf("Video resolution / FPS / bitrate","Microphone and speaker","Approved firmware and serial match","PTZ motion","Recording","Motion detection")){
                check(name,TestResult.NOT_TESTED,"Requires live functional test or approved specification")
            }
            val formatted=IpcReport.format(host,rows)
            runOnUiThread {
                if(ticket!=generation||isDestroyed||isFinishing)return@runOnUiThread
                report=formatted;result.text=formatted;loader.visibility=View.GONE;run.isEnabled=true;share.isEnabled=true
            }
        }.start()
    }
    override fun onDestroy(){generation++;super.onDestroy()}
}
''')
(tests/'IpcReportTest.kt').write_text('''package com.aitronics.cctv
import org.junit.Test
import org.junit.Assert.*
class IpcReportTest{
    @Test fun neverPassUntested(){
        assertEquals("INCOMPLETE",IpcReport.overall(emptyList()))
        assertEquals("INCOMPLETE",IpcReport.overall(listOf(IpcCheck("Audio",TestResult.NOT_TESTED,""))))
        assertEquals("FAIL",IpcReport.overall(listOf(IpcCheck("Audio",TestResult.NOT_TESTED,""),IpcCheck("Network",TestResult.FAIL,""))))
    }
    @Test fun reportExplicitResults(){
        val s=IpcReport.format("192.168.1.88",listOf(IpcCheck("Firmware",TestResult.NOT_TESTED,"Requires comparison")))
        assertTrue(s.contains("INCOMPLETE"));assertTrue(s.contains("Firmware: NOT_TESTED"))
    }
}
''')
