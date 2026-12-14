from pathlib import Path
import sys
import xml.etree.ElementTree as ET

root = Path(sys.argv[1])
src = root / 'app/src/main/java/com/aitronics/cctv'
tests = root / 'app/src/test/java/com/aitronics/cctv'

def change(path, old, new):
    s = path.read_text()
    assert s.count(old) == 1, (path, old, s.count(old))
    path.write_text(s.replace(old, new))

change(root/'app/build.gradle.kts', 'versionCode = 21\n        versionName = "0.2.19"', 'versionCode = 22\n        versionName = "0.2.20"')
main = src/'MainActivity.kt'
main.write_text(main.read_text().replace('"0.2.19",R.drawable.ui_info','"0.2.20",R.drawable.ui_info').replace('"AItronics 0.2.19"','"AItronics 0.2.20"'))

# Exact host entries: Android network security config does not support CIDR.
# Preserve system-only trust outside the reported camera subnet.
config = root/'app/src/main/res/xml/camera_network_security.xml'
old = '        <domain includeSubdomains="false">192.168.1.88</domain>'
domains = '\n'.join(f'        <domain includeSubdomains="false">192.168.1.{i}</domain>' for i in range(1,255))
change(config, old, domains)

# Check the complete trust scope at build time, including default public trust.
parsed = ET.parse(config).getroot()
base = parsed.find('base-config')
assert {c.get('src') for c in base.findall('trust-anchors/certificates')} == {'system'}
scoped = parsed.findall('domain-config')
assert len(scoped) == 1
entries = scoped[0].findall('domain')
assert len(entries) == 254
assert {d.text for d in entries} == {f'192.168.1.{i}' for i in range(1,255)}
assert all(d.get('includeSubdomains') == 'false' for d in entries)
assert {c.get('src') for c in scoped[0].findall('trust-anchors/certificates')} == {'system','user'}

activity = src/'CameraWebActivity.kt'
change(activity, 'For 192.168.1.88 only, AItronics also accepts an explicitly installed trusted camera CA from Android settings.', 'For camera addresses 192.168.1.1 through 192.168.1.254, AItronics also accepts a trusted camera CA explicitly installed from Android settings. Other private IP addresses require a system-trusted certificate.')
# Keep TLS failures fail-closed and preserve same-origin navigation.
assert 'handler.cancel()' in activity.read_text()
assert 'CameraWebPolicy.allowed' in activity.read_text()
(tests/'CameraSubnetPolicyTest.kt').write_text('''package com.aitronics.cctv
import org.junit.Test
import org.junit.Assert.*
class CameraSubnetPolicyTest {
    @Test fun acceptsEverySelectedCameraOnReportedSubnet() {
        for (i in 1..254) {
            val host = "192.168.1.$i"
            assertTrue(host, CameraWebPolicy.allowed("https://$host/login", host))
        }
    }
    @Test fun otherPrivateNetworksRemainSupportedWithValidTls() {
        for (host in listOf("192.168.0.20", "10.0.0.20", "172.16.0.20")) {
            assertTrue(host, CameraWebPolicy.allowed("https://$host/", host))
        }
    }
    @Test fun rejectsCrossCameraAndInsecureNavigation() {
        val host = "192.168.1.100"
        assertFalse(CameraWebPolicy.allowed("https://192.168.1.101/", host))
        assertFalse(CameraWebPolicy.allowed("http://$host/", host))
        assertFalse(CameraWebPolicy.allowed("https://8.8.8.8/", host))
    }
}
''')
print('Verified exact camera subnet trust configuration; TLS validation remains required.')
