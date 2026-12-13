from pathlib import Path
import sys
root=Path(sys.argv[1])
src=root/'app/src/main/java/com/aitronics/cctv'
tests=root/'app/src/test/java/com/aitronics/cctv'
main=src/'MainActivity.kt'
panel=src/'RobotLoadingPanel.kt'
def change(path,old,new):
    s=path.read_text(); assert s.count(old)==1,(path,old,s.count(old)); path.write_text(s.replace(old,new))
change(root/'app/build.gradle.kts','versionCode = 13\n        versionName = "0.2.11"','versionCode = 14\n        versionName = "0.2.12"')
s=main.read_text().replace('"0.2.11",R.drawable.ui_info','"0.2.12",R.drawable.ui_info').replace('"AItronics 0.2.11"','"AItronics 0.2.12"')
main.write_text(s)
change(panel,'''    private val robot=ImageView(context).apply {
        setImageResource(R.drawable.loading_robot)
        scaleType=ImageView.ScaleType.FIT_CENTER
        importantForAccessibility=View.IMPORTANT_FOR_ACCESSIBILITY_NO
    }''','''    private val robot=ArticulatedRobotView(context).apply {
        importantForAccessibility=View.IMPORTANT_FOR_ACCESSIBILITY_NO
    }''')
change(panel,'    private var motion:ObjectAnimator?=null','    private var motion:ValueAnimator?=null')
change(panel,'''            motion=ObjectAnimator.ofFloat(robot,View.TRANSLATION_Y,dp(5).toFloat(),-dp(7).toFloat()).apply {
                duration=850L
                repeatCount=ValueAnimator.INFINITE
                repeatMode=ValueAnimator.REVERSE
                interpolator=AccelerateDecelerateInterpolator()
                start()
            }''','''            motion=ValueAnimator.ofFloat(0f,1f).apply {
                duration=4000L
                repeatCount=ValueAnimator.INFINITE
                interpolator=android.view.animation.LinearInterpolator()
                addUpdateListener { robot.setMotionPhase(it.animatedValue as Float) }
                start()
            }''')
change(panel,'        if(isAttachedToWindow) robot.translationY=0f','        if(isAttachedToWindow) robot.setMotionPhase(0f)')
change(panel,'motion?.cancel(); motion=null; robot.translationY=0f; super.onDetachedFromWindow()','motion?.cancel(); motion=null; robot.setMotionPhase(0f); super.onDetachedFromWindow()')
(src/'RobotMotion.kt').write_text('''package com.aitronics.cctv

import kotlin.math.*

/** Local deformations in the original 280 x 320 mascot coordinate system.
 *  The base and resting arm stay still. No whole-image translation. */
object RobotMotion {
    private fun smooth(a:Float,b:Float,x:Float):Float {
        val t=((x-a)/(b-a)).coerceIn(0f,1f)
        return t*t*(3f-2f*t)
    }
    fun deform(x:Float,y:Float,phase:Float,out:FloatArray,index:Int) {
        val t=phase*2f*PI.toFloat()
        // Two gentle waves, with a smooth envelope and stationary shoulder.
        val envelope=0.5f*(1f-cos(t))
        val wave=0.19f*sin(3f*t)*envelope
        val arm=(1f-smooth(46f,79f,x))*smooth(120f,145f,y)*(1f-smooth(218f,245f,y))
        val armX=x-72f; val armY=y-222f
        var dx=((cos(wave)-1f)*armX-sin(wave)*armY)*arm
        var dy=(sin(wave)*armX+(cos(wave)-1f)*armY)*arm
        // Tilt the spherical camera head around its neck, not the whole body.
        val head=smooth(37f,68f,x)*(1f-smooth(178f,213f,y))
        val angle=0.055f*sin(t)
        val hx=x-157f; val hy=y-202f
        dx+=((cos(angle)-1f)*hx-sin(angle)*hy)*head
        dy+=(sin(angle)*hx+(cos(angle)-1f)*hy)*head
        // A quick independent eye-expression change on each side of the lens.
        val blink=(0.5f+0.5f*cos(t-PI.toFloat())).pow(36)
        val eyes=max(1f-smooth(3f,15f,abs(x-86f)),1f-smooth(3f,15f,abs(x-171f)))
        val eyeY=1f-smooth(4f,13f,abs(y-79f))
        dy-=0.68f*(y-79f)*eyes*eyeY*blink
        out[index]=x+dx; out[index+1]=y+dy
    }
}
''')
(src/'ArticulatedRobotView.kt').write_text('''package com.aitronics.cctv

import android.content.Context
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Paint
import android.view.View

/** Animated bitmap mesh preserves the approved robot artwork and transparency. */
class ArticulatedRobotView(context:Context):View(context) {
    private val mascot=BitmapFactory.decodeResource(resources,R.drawable.loading_robot)
    private val columns=40
    private val rows=46
    private val vertices=FloatArray((columns+1)*(rows+1)*2)
    private val paint=Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
    private var phase=0f
    fun setMotionPhase(value:Float) { phase=value; invalidate() }
    override fun onDraw(canvas:Canvas) {
        super.onDraw(canvas)
        val bitmap=mascot ?: return
        // Reserve room around the artwork so the waving hand cannot be clipped.
        val scale=minOf(width/318f,height/354f)
        if(scale<=0f) return
        var i=0
        for(row in 0..rows) for(col in 0..columns) {
            RobotMotion.deform(280f*col/columns,320f*row/rows,phase,vertices,i)
            i+=2
        }
        canvas.save()
        canvas.translate((width-280f*scale)/2f,(height-320f*scale)/2f)
        canvas.scale(scale,scale)
        canvas.drawBitmapMesh(bitmap,columns,rows,vertices,0,null,0,paint)
        canvas.restore()
    }
}
''')
(tests/'RobotMotionTest.kt').write_text('''package com.aitronics.cctv
import org.junit.Test
import org.junit.Assert.*
class RobotMotionTest {
    private fun position(x:Float,y:Float,p:Float)=FloatArray(2).also { RobotMotion.deform(x,y,p,it,0) }
    @Test fun baseIsStationary() {
        for(p in listOf(0f,.2f,.4f,.6f,.8f,1f)) assertArrayEquals(floatArrayOf(150f,300f),position(150f,300f,p),.001f)
    }
    @Test fun armAndHeadActuallyMove() {
        assertTrue(kotlin.math.abs(position(18f,158f,.25f)[0]-18f)>2f)
        assertTrue(kotlin.math.abs(position(140f,38f,.25f)[0]-140f)>5f)
    }
    @Test fun loopSeam() {
        for(y in 0..320 step 20) for(x in 0..280 step 20)
            assertArrayEquals(position(x.toFloat(),y.toFloat(),0f),position(x.toFloat(),y.toFloat(),1f),.001f)
    }
    @Test fun restingArmIsStationary() {
        assertArrayEquals(floatArrayOf(256f,267f),position(256f,267f,.4f),.001f)
    }
}
''')
assert 'ArticulatedRobotView(context)' in panel.read_text()
assert 'ObjectAnimator.ofFloat' not in panel.read_text()
