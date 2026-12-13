from pathlib import Path
import sys
root=Path(sys.argv[1])
src=root/'app/src/main/java/com/aitronics/cctv'
tests=root/'app/src/test/java/com/aitronics/cctv'
main=src/'MainActivity.kt'
def change(path,old,new):
    s=path.read_text(); assert s.count(old)==1,(path,old,s.count(old)); path.write_text(s.replace(old,new))
change(root/'app/build.gradle.kts','versionCode = 11\n        versionName = "0.2.9"','versionCode = 12\n        versionName = "0.2.10"')
change(main,'private fun dp(n: Int) = (n * resources.displayMetrics.density).toInt()','private fun dp(n: Int) = (n * resources.displayMetrics.density + 0.5f).toInt()')
change(main,'        text = s; isAllCaps = false; textSize = if(stacked) 12f else 14f','''        text = s; isAllCaps = false; textSize = if(stacked) 12f else 14f
        gravity = android.view.Gravity.CENTER
        includeFontPadding = false
        maxLines = 3''')
change(main,'        minHeight = dp(if(stacked) 72 else 48); minimumWidth=0; minWidth=0','        minHeight = dp(if(stacked) 72 else 52); minimumWidth=0; minWidth=0')
change(main,'            if(stacked) setCompoundDrawablesRelative(null,d,null,null) else setCompoundDrawablesRelative(d,null,null,null)','''            if(stacked) setCompoundDrawablesRelative(null,d,null,null) else {
                setCompoundDrawablesRelative(d,null,null,null)
                // Keep icon and single-line text centered as a single visual group.
                // On narrow or large-font screens retain standard padding and wrap.
                addOnLayoutChangeListener { _,left,_,right,_,_,_,_,_ ->
                    val w=right-left
                    val desired=dp(20+6)+kotlin.math.ceil(paint.measureText(text.toString()).toDouble()).toInt()
                    val side=((w-desired)/2).coerceAtLeast(dp(12))
                    if(w>0 && (paddingStart!=side || paddingEnd!=side))
                        setPaddingRelative(side,dp(10),side,dp(10))
                }
            }''')
change(main,'        nav = horizontal().apply { setBackgroundColor(Color.WHITE); elevation = dp(5).toFloat(); setPadding(dp(8),dp(7),dp(8),dp(7)) }','''        nav = horizontal().apply {
            setBackgroundColor(Color.WHITE); elevation = dp(4).toFloat()
            gravity=android.view.Gravity.CENTER
            setPadding(dp(8),dp(4),dp(8),dp(4))
            setBaselineAligned(false)
        }''')
change(main,'''            val item = column().apply { gravity=android.view.Gravity.CENTER; minimumHeight=dp(58); isFocusable=true; setOnClickListener { selectTab(i) }; contentDescription=name }
            val symbol = icon(listOf(R.drawable.ui_home,R.drawable.ui_devices,R.drawable.ui_person)[i]).apply { setPadding(dp(20),dp(4),dp(20),dp(4)); importantForAccessibility=View.IMPORTANT_FOR_ACCESSIBILITY_NO }; navIcons.add(symbol); item.addView(symbol,LinearLayout.LayoutParams(dp(64),dp(32)))
            item.space(3); val title=label(name,12f,muted,true); navLabels.add(title); item.addView(title); nav.addView(item,LinearLayout.LayoutParams(0,-2,1f))''','''            val item = column().apply {
                gravity=android.view.Gravity.CENTER
                minimumHeight=dp(64); setPadding(dp(4),dp(4),dp(4),dp(4))
                isFocusable=true; setOnClickListener { selectTab(i) }; contentDescription=name
                background=android.graphics.drawable.RippleDrawable(android.content.res.ColorStateList.valueOf(0x122354D3),null,round(Color.WHITE,16))
            }
            val symbol = icon(listOf(R.drawable.ui_home,R.drawable.ui_devices,R.drawable.ui_person)[i]).apply {
                setPadding(dp(20),dp(4),dp(20),dp(4))
                importantForAccessibility=View.IMPORTANT_FOR_ACCESSIBILITY_NO
            }
            navIcons.add(symbol)
            item.addView(symbol,LinearLayout.LayoutParams(dp(64),dp(32)).apply { gravity=android.view.Gravity.CENTER_HORIZONTAL })
            item.space(4)
            val title=label(name,12f,muted,true).apply {
                gravity=android.view.Gravity.CENTER
                includeFontPadding=false
                maxLines=2
                importantForAccessibility=View.IMPORTANT_FOR_ACCESSIBILITY_NO
            }
            navLabels.add(title)
            item.addView(title,LinearLayout.LayoutParams(-1,-2).apply { gravity=android.view.Gravity.CENTER_HORIZONTAL })
            nav.addView(item,LinearLayout.LayoutParams(0,-2,1f))''')
# A wrap-content parent with match-parent children needs a definite minimum height.
change(main,'            setBaselineAligned(false)','            setBaselineAligned(false); minimumHeight=dp(72)')
change(main,'        buildHome(); buildDevices(); buildMe(); renderCameras(); selectTab(0)','''        buildHome(); buildDevices(); buildMe(); renderCameras(); selectTab(0)
        page.addOnLayoutChangeListener { _,l,t,r,b,ol,ot,oright,ob ->
            if(r-l!=oright-ol || b-t!=ob-ot) applyResponsiveSizing()
        }
        page.post { applyResponsiveSizing() }''')
change(main,'    private fun buildHome() {','''    private fun applyResponsiveSizing() {
        val width=page.width
        if(width<=0) return
        val density=resources.displayMetrics.density
        val widthDp=(width/density).toInt()
        val gutter=dp(UiSizing.gutterDp(widthDp))
        val horizontal=maxOf(gutter,(width-dp(UiSizing.MAX_CONTENT_DP))/2)
        for(screen in listOf(home,root,me)) {
            if(screen.paddingLeft!=horizontal || screen.paddingRight!=horizontal)
                screen.setPadding(horizontal,dp(20),horizontal,dp(20))
        }
        val contentWidth=(width-horizontal*2).coerceAtLeast(1)
        val height=if(fullscreen) (page.height-dp(120)).coerceAtLeast(dp(120))
            else UiSizing.videoHeight(contentWidth)
        if(playerView.layoutParams.height!=height) {
            playerView.layoutParams=LinearLayout.LayoutParams(-1,height)
        }
    }
    private fun buildHome() {''')
change(main,'        playerView.layoutParams = LinearLayout.LayoutParams(-1, if(fullscreen) (resources.displayMetrics.heightPixels - dp(180)).coerceAtLeast(dp(224)) else dp(224))','        applyResponsiveSizing()')
change(main,'        tab=index; page.removeAllViews(); page.addView(listOf(home,root,me)[index]); page.scrollTo(0,0)','        tab=index; page.removeAllViews(); page.addView(listOf(home,root,me)[index]); page.scrollTo(0,0); applyResponsiveSizing()')
s=main.read_text().replace('"0.2.9",R.drawable.ui_info','"0.2.10",R.drawable.ui_info').replace('"AItronics 0.2.9"','"AItronics 0.2.10"')
main.write_text(s)
(src/'UiSizing.kt').write_text('''package com.aitronics.cctv

object UiSizing {
    const val MAX_CONTENT_DP=600
    fun gutterDp(widthDp:Int):Int=if(widthDp<360) 16 else 20
    fun videoHeight(widthPx:Int):Int=((widthPx.coerceAtLeast(1).toLong()*9+8)/16).coerceAtLeast(1).toInt()
}
''')
(tests/'UiSizingTest.kt').write_text('''package com.aitronics.cctv

import org.junit.Assert.*
import org.junit.Test

class UiSizingTest {
    @Test fun compactAndNormalGutters() {
        assertEquals(16,UiSizing.gutterDp(320))
        assertEquals(16,UiSizing.gutterDp(359))
        assertEquals(20,UiSizing.gutterDp(360))
        assertEquals(20,UiSizing.gutterDp(840))
    }
    @Test fun videoAspectRatio() {
        assertEquals(180,UiSizing.videoHeight(320))
        assertEquals(360,UiSizing.videoHeight(640))
        assertEquals(540,UiSizing.videoHeight(960))
        assertEquals(1,UiSizing.videoHeight(0))
    }
}
''')
assert 'item.addView(title,LinearLayout.LayoutParams(-1,-2)' in s
assert 'private fun openPoeCamera() { startActivity(Intent(this, PoeCameraActivity::class.java)) }' in s


# Replace only the empty-state illustration, keeping existing actions intact.
change(main,'''            val art=ImageView(this).apply { setImageResource(R.drawable.ui_empty); contentDescription="Camera illustration"; scaleType=ImageView.ScaleType.FIT_CENTER }
            empty.addView(art,LinearLayout.LayoutParams(dp(156),dp(132))); empty.space(14)''','''            val art=AnimatedCameraView(this)
            empty.addView(art,LinearLayout.LayoutParams(dp(160),dp(144))); empty.space(12)''')
(src/'AnimatedCameraView.kt').write_text('''package com.aitronics.cctv

import android.animation.ValueAnimator
import android.content.Context
import android.graphics.*
import android.os.Build
import android.view.View
import android.view.animation.LinearInterpolator
import kotlin.math.sin
import kotlin.math.cos

/** Decorative, resolution-independent PTZ camera. No actual scanning or network activity. */
class AnimatedCameraView(context: Context): View(context) {
    private val p=Paint(Paint.ANTI_ALIAS_FLAG)
    private val rect=RectF()
    private val antenna=Path()
    private val housing=Path()
    private val ledColumns=floatArrayOf(60f,100f)
    private val lowerLeds=floatArrayOf(69f,80f,91f)
    private var phase=0f
    private var animator:ValueAnimator?=null
    init {
        importantForAccessibility=IMPORTANT_FOR_ACCESSIBILITY_NO
    }
    private fun syncAnimation() {
        val enabled=Build.VERSION.SDK_INT<26 || ValueAnimator.areAnimatorsEnabled()
        val visible=isAttachedToWindow && isShown && windowVisibility==VISIBLE && enabled
        if(visible && animator==null) {
            animator=ValueAnimator.ofFloat(0f,1f).apply {
                duration=7200L
                repeatCount=ValueAnimator.INFINITE
                interpolator=LinearInterpolator()
                addUpdateListener { phase=it.animatedValue as Float; invalidate() }
                start()
            }
        } else if(!visible) stopAnimation()
    }
    private fun stopAnimation() {
        animator?.cancel()
        animator?.removeAllUpdateListeners()
        animator=null
        phase=0f
        invalidate()
    }
    override fun onAttachedToWindow() { super.onAttachedToWindow(); syncAnimation() }
    override fun onDetachedFromWindow() { stopAnimation(); super.onDetachedFromWindow() }
    override fun onWindowVisibilityChanged(visibility:Int) { super.onWindowVisibilityChanged(visibility); syncAnimation() }
    override fun onVisibilityChanged(changedView:View,visibility:Int) { super.onVisibilityChanged(changedView,visibility); syncAnimation() }

    private fun color(value:Long)=value.toInt()
    private fun fill(c:Canvas,l:Float,t:Float,r:Float,b:Float,radius:Float,ink:Long) {
        p.shader=null; p.style=Paint.Style.FILL; p.color=color(ink)
        rect.set(l,t,r,b); c.drawRoundRect(rect,radius,radius,p)
    }
    private fun oval(c:Canvas,l:Float,t:Float,r:Float,b:Float,ink:Long) {
        p.shader=null; p.style=Paint.Style.FILL; p.color=color(ink)
        rect.set(l,t,r,b); c.drawOval(rect,p)
    }
    private fun gradient(c:Canvas,l:Float,t:Float,r:Float,b:Float,radius:Float,a:Long,z:Long) {
        p.style=Paint.Style.FILL; p.color=Color.WHITE
        p.shader=LinearGradient(l,t,r,b,color(a),color(z),Shader.TileMode.CLAMP)
        rect.set(l,t,r,b); c.drawRoundRect(rect,radius,radius,p); p.shader=null
    }
    private fun circle(c:Canvas,x:Float,y:Float,r:Float,ink:Long) {
        p.shader=null; p.style=Paint.Style.FILL; p.color=color(ink); c.drawCircle(x,y,r,p)
    }
    override fun onDraw(c:Canvas) {
        super.onDraw(c)
        val scale=minOf(width/160f,height/144f)
        if(scale<=0f)return
        c.save(); c.translate((width-160f*scale)/2,(height-144f*scale)/2); c.scale(scale,scale)
        val theta=phase*2f*Math.PI.toFloat()
        val pan=sin(theta)
        val tilt=0.5f*(1f-cos(theta*2f))
        // Soft brand-colored backdrop and calm, seamless scan indicator.
        circle(c,80f,73f,62f,0xFFF1F6FF)
        circle(c,80f,73f,51f,0xFFEAF2FF)
        p.shader=null; p.style=Paint.Style.STROKE; p.strokeWidth=1.5f
        p.strokeCap=Paint.Cap.ROUND; p.color=color(0xFFB7CEF7)
        rect.set(23f,16f,137f,130f)
        c.drawArc(rect,215f+pan*18f,26f,false,p)
        c.drawArc(rect,35f+pan*18f,26f,false,p)
        p.style=Paint.Style.FILL
        oval(c,43f,128f,117f,136f,0x1D2354D3)
        // Mounting bracket and antenna remain stationary.
        gradient(c,109f,22f,128f,65f,7f,0xFFFDFEFF,0xFFBCCBDE)
        circle(c,118f,29f,2f,0xFF91A4BB); circle(c,118f,58f,2f,0xFF91A4BB)
        gradient(c,86f,16f,122f,29f,7f,0xFFFFFFFF,0xFFB5C5D9)
        antenna.reset(); antenna.moveTo(51f,43f); antenna.lineTo(32f,13f)
        p.color=color(0xFFB5C5D8); p.strokeWidth=6f; p.strokeCap=Paint.Cap.ROUND; p.style=Paint.Style.STROKE; c.drawPath(antenna,p)
        p.color=color(0xFFFDFEFF); p.strokeWidth=3.5f; c.drawPath(antenna,p); p.style=Paint.Style.FILL
        // Fixed white weatherproof body.
        gradient(c,61f,15f,99f,36f,9f,0xFFFFFFFF,0xFFD1DCEB)
        housing.reset(); housing.moveTo(44f,72f); housing.cubicTo(44f,44f,55f,29f,68f,28f); housing.lineTo(92f,28f); housing.cubicTo(105f,29f,116f,44f,116f,72f); housing.quadTo(80f,79f,44f,72f); housing.close()
        p.color=Color.WHITE; p.shader=LinearGradient(43f,29f,120f,78f,color(0xFFFFFFFF),color(0xFFBFCBDC),Shader.TileMode.CLAMP); c.drawPath(housing,p); p.shader=null
        p.style=Paint.Style.STROKE; p.strokeWidth=0.7f; p.color=color(0xFFB9C7D9); c.drawPath(housing,p); p.style=Paint.Style.FILL
        fill(c,45f,71f,115f,82f,6f,0xFF26364C)
        // Stationary outer gimbal; the optical face moves within its curved shell.
        gradient(c,43f,77f,117f,128f,23f,0xFF344257,0xFF101B2B)
        c.save(); c.translate(pan*5f,tilt*2f); c.scale(1f-0.12f*kotlin.math.abs(pan),1f-0.04f*tilt,80f,101f)
        gradient(c,53f,81f,107f,121f,15f,0xFF263B51,0xFF0E1727)
        circle(c,80f,100f,16f,0xFF8190A5)
        circle(c,80f,100f,13.5f,0xFF14263D)
        circle(c,80f,100f,11.5f,0xFF36516D)
        circle(c,80f,100f,10f,0xFF112941)
        p.shader=RadialGradient(77f,97f,12f,intArrayOf(color(0xFF668EAA),color(0xFF214760),color(0xFF081525)),floatArrayOf(0f,0.44f,1f),Shader.TileMode.CLAMP); p.color=Color.WHITE; c.drawCircle(80f,100f,9f,p); p.shader=null
        oval(c,74.5f,94f,79.5f,97.5f,0xB9C2E7F6)
        circle(c,84f,105f,1.8f,0xFF316EAA)
        for(x in ledColumns) {
            circle(c,x,91f,3.7f,0xFF8195AB); circle(c,x,91f,2.2f,0xFFE3EAF5)
            circle(c,x,109f,3.7f,0xFF8195AB); circle(c,x,109f,2.2f,0xFFE3EAF5)
        }
        for(x in lowerLeds) circle(c,x,116f,2.4f,0xFFEEF4FC)
        c.restore()
        // Subtle blue decorative light, not a real device-status indicator.
        val alpha=(115+28*cos(theta)).toInt().coerceIn(0,255)
        circle(c,80f,57f,2.2f,(alpha.toLong() shl 24) or 0x2354D3)
        c.restore()
    }
}
''')
assert 'AnimatedCameraView(this)' in main.read_text()
