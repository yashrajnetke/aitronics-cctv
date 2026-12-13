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
            baselineAligned=false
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
            nav.addView(item,LinearLayout.LayoutParams(0,-1,1f))''')
# A wrap-content parent with match-parent children needs a definite minimum height.
change(main,'            baselineAligned=false','            baselineAligned=false; minimumHeight=dp(72)')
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
