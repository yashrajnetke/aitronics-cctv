package com.aitronics.cctv

import org.junit.Assert.*
import org.junit.Test

class DesktopUrlTest {
    @Test fun acceptsHttpsAndKeepsPath() {
        val url = DesktopUrl.parse(" https://192.168.1.101:8443/guacamole ")
        assertEquals("https://192.168.1.101:8443/guacamole/", url.toString())
        assertTrue(DesktopUrl.sameOrigin(url, "https://192.168.1.101:8443/guacamole/#/login"))
        assertFalse(DesktopUrl.sameOrigin(url, "https://192.168.1.101/"))
        assertFalse(DesktopUrl.sameOrigin(url, "http://192.168.1.101:8443/"))
        assertFalse(DesktopUrl.sameOrigin(url, "https://evil.example/"))
    }
    @Test fun rejectsUnsafeAddresses() {
        for (value in listOf("http://192.168.1.101:8080", "https://user:pass@host/", "file:///tmp/test", "https://host/?token=x", "javascript:alert(1)")) {
            assertTrue(value, runCatching { DesktopUrl.parse(value) }.isFailure)
        }
    }
}
