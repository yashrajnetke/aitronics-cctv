from pathlib import Path
import shutil
import sys

root = Path(sys.argv[1])
repo = Path(__file__).resolve().parents[2]
src = root / "app/src/main/java/com/aitronics/cctv"
tests = root / "app/src/test/java/com/aitronics/cctv"
for name in ("RouterInventory.kt", "OpenWrtRouter.kt", "RouterActivity.kt", "RouterTraffic.kt"):
    shutil.copyfile(repo / "features/router" / name, src / name)
shutil.copyfile(repo / "features/router/RouterTrafficTest.kt", tests / "RouterTrafficTest.kt")

def replace(path, old, new):
    content = path.read_text()
    assert content.count(old) == 1, (path, old, content.count(old))
    path.write_text(content.replace(old, new))

replace(root / "app/build.gradle.kts", 'versionCode = 32\n        versionName = "0.2.30"',
        'versionCode = 33\n        versionName = "0.2.31"')
replace(src / "MainActivity.kt", '"App version","0.2.30"', '"App version","0.2.31"')
replace(src / "MainActivity.kt", '"AItronics 0.2.30"', '"AItronics 0.2.31"')
print("Added opt-in router activity and WAN counters")
