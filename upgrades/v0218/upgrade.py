from pathlib import Path
import sys
root=Path(sys.argv[1]);src=root/'app/src/main/java/com/aitronics/cctv';tests=root/'app/src/test/java/com/aitronics/cctv'
def change(path,old,new):
    s=path.read_text();assert s.count(old)==1,(path,old,s.count(old));path.write_text(s.replace(old,new))
change(root/'app/build.gradle.kts','versionCode = 19\n        versionName = "0.2.17"','versionCode = 20\n        versionName = "0.2.18"')
main=src/'MainActivity.kt'
main.write_text(main.read_text().replace('"0.2.17",R.drawable.ui_info','"0.2.18",R.drawable.ui_info').replace('"AItronics 0.2.17"','"AItronics 0.2.18"'))
p=src/'IpcDiagnosticsActivity.kt'
change(p,'    private var report=""','''    private var report=""
    private lateinit var expectedModel:EditText
    private lateinit var expectedSerial:EditText
    private lateinit var expectedFirmware:EditText
    private val operatorChecks=linkedMapOf<String,Spinner>()''')
change(p,'        run=Button(this).apply{text="Run camera tests";setOnClickListener{testCamera()}}','''        content.addView(TextView(this).apply{text="Expected values from approved model specification / product label";setTextColor(Color.DKGRAY);textSize=14f})
        fun expected(hintText:String)=EditText(this).apply{
            hint=hintText;setSingleLine(true);isSaveEnabled=false
        }
        expectedModel=expected("Expected model");content.addView(expectedModel)
        expectedSerial=expected("Expected serial number");content.addView(expectedSerial)
        expectedFirmware=expected("Approved firmware version");content.addView(expectedFirmware)
        content.addView(TextView(this).apply{text="Operator functional checks — only select PASS after performing the test";setTextColor(Color.DKGRAY)})
        for(name in listOf("Video focus and image quality","Microphone audio heard","Speaker output heard","IR / day-night switching","PTZ movement","Video recording")){
            content.addView(TextView(this).apply{text=name;setTextColor(Color.DKGRAY)})
            val spinner=Spinner(this).apply{
                adapter=ArrayAdapter(this@IpcDiagnosticsActivity,android.R.layout.simple_spinner_dropdown_item,listOf("NOT TESTED","PASS","FAIL"))
                isSaveEnabled=false
            }
            operatorChecks[name]=spinner;content.addView(spinner)
        }
        run=Button(this).apply{text="Run camera tests";setOnClickListener{testCamera()}}''')
change(p,'        val ticket=++generation','''        val ticket=++generation
        val expected=mapOf("Model" to expectedModel.text.toString().trim(),"SerialNumber" to expectedSerial.text.toString().trim(),"FirmwareVersion" to expectedFirmware.text.toString().trim())
        val manual=operatorChecks.mapValues{(_,s)->when(s.selectedItemPosition){1->TestResult.PASS;2->TestResult.FAIL;else->TestResult.NOT_TESTED}}
        val factoryInputs=listOf(expectedModel,expectedSerial,expectedFirmware)+operatorChecks.values
        factoryInputs.forEach{it.isEnabled=false}''')
change(p,'                val stream=runCatching{OnvifMedia.resolve(host,null){u->n.openConnection(u.toURL()) as HttpURLConnection}}.getOrNull()','''                for((key,wanted) in expected){
                    rows.add(FactoryChecks.compare(key,info[key],wanted))
                }
                val stream=runCatching{OnvifMedia.resolve(host,null){u->n.openConnection(u.toURL()) as HttpURLConnection}}.getOrNull()''')
change(p,'            for(name in listOf("Video resolution / FPS / bitrate","Microphone and speaker","Approved firmware and serial match","PTZ motion","Recording","Motion detection")){\n                check(name,TestResult.NOT_TESTED,"Requires live functional test or approved specification")\n            }\n            val formatted=IpcReport.format(host,rows)','''            if(n==null)for((key,wanted) in expected)rows.add(FactoryChecks.compare(key,null,wanted))
            for((name,state) in manual)check(name,state,if(state==TestResult.NOT_TESTED)"Operator has not performed this test" else "Operator-entered result; not automatically verified")
            check("Video resolution / FPS / bitrate",TestResult.NOT_TESTED,"Use Live stream diagnostics while playing video")
            check("Motion detection",TestResult.NOT_TESTED,"Use Motion test with a live stream")
            val formatted=IpcReport.format(host,rows)+"\\n\\nRule-based diagnostic suggestions (not AI):\\n"+FactoryChecks.suggestions(rows).joinToString("\\n")''')
change(p,'                report=formatted;result.text=formatted;loader.visibility=View.GONE;run.isEnabled=true;share.isEnabled=true','''                report=formatted;result.text=formatted;loader.visibility=View.GONE;run.isEnabled=true;share.isEnabled=true
                factoryInputs.forEach{it.isEnabled=true}''')
(src/'FactoryChecks.kt').write_text('''package com.aitronics.cctv

object FactoryChecks{
    fun compare(name:String,actual:String?,expected:String):IpcCheck{
        val wanted=expected.trim()
        val observed=actual?.trim()
        if(wanted.isBlank())return IpcCheck("$name specification match",TestResult.NOT_TESTED,"Expected value not provided")
        if(observed.isNullOrBlank())return IpcCheck("$name specification match",TestResult.NOT_TESTED,"No camera-reported value")
        return IpcCheck("$name specification match",if(wanted==observed)TestResult.PASS else TestResult.FAIL,"Expected: $wanted; camera reported: $observed")
    }
    fun suggestions(rows:List<IpcCheck>):List<String>{
        val out=mutableListOf<String>()
        if(rows.any{it.name=="Camera network reachability"&&it.result==TestResult.FAIL}||rows.any{it.name=="Connected local network"&&it.result==TestResult.FAIL})
            out.add("Check PoE power, Ethernet cable, camera IP and connected Wi-Fi.")
        if(rows.any{it.name=="Camera HTTPS TCP port 443"&&it.result!=TestResult.PASS})
            out.add("Check HTTPS service and configured camera port; TCP checks do not verify certificates.")
        if(rows.any{it.name=="ONVIF stream discovery"&&it.result!=TestResult.PASS})
            out.add("Check ONVIF enablement, ONVIF account and compatible media profiles.")
        if(rows.any{it.name.endsWith("specification match")&&it.result==TestResult.FAIL})
            out.add("Hold the unit for authorized review of model, serial or firmware mismatch. Do not automatically change firmware.")
        if(rows.any{it.result==TestResult.NOT_TESTED})
            out.add("Complete all untested items before accepting the camera.")
        if(rows.any{it.result==TestResult.FAIL})
            out.add("Investigate failed checks and repeat after corrective action.")
        if(out.isEmpty())out.add("Recorded checks passed; review all required factory acceptance criteria.")
        return out
    }
}
''')
(tests/'FactoryChecksTest.kt').write_text('''package com.aitronics.cctv
import org.junit.Test
import org.junit.Assert.*
class FactoryChecksTest{
    @Test fun exactComparison(){
        assertEquals(TestResult.PASS,FactoryChecks.compare("FirmwareVersion"," 1.2 ","1.2").result)
        assertEquals(TestResult.FAIL,FactoryChecks.compare("SerialNumber","ABC","abc").result)
        assertEquals(TestResult.NOT_TESTED,FactoryChecks.compare("Model",null,"X").result)
        assertEquals(TestResult.NOT_TESTED,FactoryChecks.compare("Model","X","").result)
    }
    @Test fun mismatchAdvice(){
        assertTrue(FactoryChecks.suggestions(listOf(FactoryChecks.compare("FirmwareVersion","1","2"))).any{it.contains("Hold the unit")})
    }
}
''')
