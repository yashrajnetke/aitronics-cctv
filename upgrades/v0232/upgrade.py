from pathlib import Path
import shutil
import sys

root = Path(sys.argv[1])
repo = Path(__file__).resolve().parents[2]
src = root / "app/src/main/java/com/aitronics/cctv"
tests = root / "app/src/test/java/com/aitronics/cctv"
for name in ("DesktopUrl.kt", "PcDesktopActivity.kt"):
    shutil.copyfile(repo / "features/desktop" / name, src / name)
shutil.copyfile(repo / "features/desktop/DesktopUrlTest.kt", tests / "DesktopUrlTest.kt")

def replace(path, old, new):
    content = path.read_text()
    assert content.count(old) == 1, (path, old, content.count(old))
    path.write_text(content.replace(old, new))

replace(root / "app/build.gradle.kts", 'versionCode = 33\n        versionName = "0.2.31"',
        'versionCode = 34\n        versionName = "0.2.32"')
replace(root / "app/src/main/AndroidManifest.xml", '        <activity android:name=".MainActivity"',
        '        <activity android:name=".PcDesktopActivity" android:exported="false" android:process=":pcdesktop" />\n        <activity android:name=".MainActivity"')
main = src / "MainActivity.kt"
replace(main, 'quick.fill(actionRow("Router dashboard","Connect to OpenWrt / LuCI",R.drawable.ui_network) { startActivity(Intent(this,RouterActivity::class.java)) }); home.fill(quick)',
        'quick.fill(actionRow("Router dashboard","Connect to OpenWrt / LuCI",R.drawable.ui_network) { startActivity(Intent(this,RouterActivity::class.java)) }); quick.fill(actionRow("PC desktop","Open trusted Guacamole gateway",R.drawable.ui_network) { startActivity(Intent(this,PcDesktopActivity::class.java)) }); home.fill(quick)')
replace(main, '"App version","0.2.31"', '"App version","0.2.32"')
replace(main, '"AItronics 0.2.31"', '"AItronics 0.2.32"')
print("Added HTTPS Guacamole PC desktop view")
