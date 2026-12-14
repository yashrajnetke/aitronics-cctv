from pathlib import Path
import sys
root=Path(sys.argv[1])
src=root/'app/src/main/java/com/aitronics/cctv'
def change(p,a,b):
    s=p.read_text()
    assert s.count(a)==1,(p,a,s.count(a))
    p.write_text(s.replace(a,b))
change(root/'app/build.gradle.kts','versionCode = 26\n        versionName = "0.2.24"','versionCode = 27\n        versionName = "0.2.25"')
main=src/'MainActivity.kt'
main.write_text(main.read_text().replace('"0.2.24",R.drawable.ui_info','"0.2.25",R.drawable.ui_info').replace('"AItronics 0.2.24"','"AItronics 0.2.25"'))

# Allow Android system capture of the three device browsing activities.
# Native credential dialogs remain protected, independently of the activity.
for name in ('CameraWebActivity.kt','LocalDeviceWebActivity.kt','PinnedDeviceActivity.kt'):
    p=src/name
    change(p,'        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)','        window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)')
camera=src/'CameraWebActivity.kt'
change(camera,'.setOnCancelListener {showError("Camera login cancelled.")}.create().also { it.show() }','.setOnCancelListener {showError("Camera login cancelled.")}.create().also { dialog ->\n                    dialog.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)\n                    dialog.show()\n                    dialog.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)\n                }')
local=src/'LocalDeviceWebActivity.kt'
change(local,'.setNegativeButton("Cancel"){_,_->h.cancel()}.setOnCancelListener{h.cancel()}.show()','.setNegativeButton("Cancel"){_,_->h.cancel()}.setOnCancelListener{h.cancel()}.create().also { dialog ->\n                            dialog.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)\n                            dialog.show()\n                            dialog.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)\n                        }')
pinned=src/'PinnedDeviceActivity.kt'
change(pinned,'.setOnCancelListener{if(auth===h){auth=null;h.cancel()}}.show()','.setOnCancelListener{if(auth===h){auth=null;h.cancel()}}.create().also { prompt ->\n                            prompt.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)\n                            prompt.show()\n                            prompt.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)\n                        }')
for p in (camera,local,pinned):
    s=p.read_text()
    assert s.count('window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)')==1
    assert 'window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)' in s
    assert 'window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)' not in s
print('Screenshot capture enabled in all three device browsers; native credential dialog protection retained.')
