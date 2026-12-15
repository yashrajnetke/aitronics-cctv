from pathlib import Path
import shutil
import sys

root = Path(sys.argv[1])
repo = Path(__file__).resolve().parents[2]
src = root / "app/src/main/java/com/aitronics/cctv"
tests = root / "app/src/test/java/com/aitronics/cctv"
for name in ("RouterInventory.kt", "OpenWrtRouter.kt", "RouterActivity.kt"):
    shutil.copyfile(repo / "features/router" / name, src / name)
shutil.copyfile(repo / "features/router/RouterInventoryTest.kt", tests / "RouterInventoryTest.kt")

def replace(path, old, new):
    content = path.read_text()
    assert content.count(old) == 1, (path, old, content.count(old))
    path.write_text(content.replace(old, new))

replace(root / "app/build.gradle.kts", 'versionCode = 31\n        versionName = "0.2.29"',
        'versionCode = 32\n        versionName = "0.2.30"')
replace(root / "app/build.gradle.kts", 'testImplementation("junit:junit:4.13.2")',
        'testImplementation("junit:junit:4.13.2")\n    testImplementation("org.json:json:20240303")')
replace(root / "app/src/main/AndroidManifest.xml", '        <activity android:name=".MainActivity"',
        '        <activity android:name=".RouterActivity" android:exported="false" />\n        <activity android:name=".MainActivity"')
main = src / "MainActivity.kt"
replace(main, 'home.fill(quick)\n    }\n    private fun buildDevices()',
        'quick.fill(actionRow("Router dashboard","Connect to OpenWrt / LuCI",R.drawable.ui_network) { startActivity(Intent(this,RouterActivity::class.java)) }); home.fill(quick)\n    }\n    private fun buildDevices()')
replace(main, '"App version","0.2.29"', '"App version","0.2.30"')
replace(main, '"AItronics 0.2.29"', '"AItronics 0.2.30"')
print("Added authenticated OpenWrt inventory dashboard")
