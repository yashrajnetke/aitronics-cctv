package com.aitronics.cctv

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class RouterInventoryTest {
    @Test fun mergesByMacAndKeepsLeaseStatusUnknown() {
        val leases = JSONObject("""{"dhcp_leases":[{"macaddr":"aa:bb:cc:dd:ee:01","hostname":"Phone","ipaddr":"192.168.1.4"},{"macaddr":"aa:bb:cc:dd:ee:02","ipaddr":"192.168.1.5"}]}""")
        val hints = JSONObject("""{"AA:BB:CC:DD:EE:01":{"name":"Other","ipaddrs":["192.168.1.4"],"ip6addrs":["fd00::4"]}}""")
        val stations = JSONArray("""[{"mac":"aa:bb:cc:dd:ee:01","signal":-55},{"mac":"invalid"}]""")
        val hosts = RouterInventory.merge(leases, hints, stations)
        assertEquals(2, hosts.size)
        val phone = hosts.first { it.name == "Phone" }
        assertTrue(phone.wifi); assertEquals(-55, phone.signal)
        assertEquals(listOf("192.168.1.4", "fd00::4"), phone.addresses)
        assertFalse(hosts.first { it.mac.endsWith("02") }.wifi)
    }
    @Test fun rejectsUnsafeEndpoints() {
        for (url in listOf("http://192.168.1.1", "https://8.8.8.8", "https://user@192.168.1.1", "https://192.168.1.1/other")) {
            assertTrue(url, runCatching { RouterInventory.endpoint(url) }.isFailure)
        }
        assertEquals("https://192.168.1.1:8443/ubus", RouterInventory.endpoint("https://192.168.1.1:8443").toString())
    }
    @Test fun authenticatedReadClosesSession() {
        val calls = mutableListOf<String>()
        val transport = RouterTransport { _, request ->
            val args = request.getJSONArray("params")
            val method = args.getString(2); calls.add(method)
            val payload = when (method) {
                "login" -> JSONObject().put("ubus_rpc_session", "a".repeat(32))
                "getDHCPLeases" -> JSONObject().put("dhcp_leases", JSONArray())
                "getHostHints" -> JSONObject()
                else -> JSONObject()
            }
            JSONObject().put("result", JSONArray().put(0).put(payload))
        }
        val snapshot = OpenWrtRouter(transport).read(RouterInventory.endpoint("https://192.168.1.1"), "admin", "secret")
        assertTrue(snapshot.hosts.isEmpty()); assertEquals("login", calls.first()); assertEquals("destroy", calls.last())
    }
    @Test fun deniedInventoryStillClosesSession() {
        val calls = mutableListOf<String>()
        val transport = RouterTransport { _, request ->
            val method = request.getJSONArray("params").getString(2); calls.add(method)
            if (method == "login") JSONObject().put("result", JSONArray().put(0).put(JSONObject().put("ubus_rpc_session", "a".repeat(32))))
            else JSONObject().put("result", JSONArray().put(6))
        }
        assertTrue(runCatching { OpenWrtRouter(transport).read(RouterInventory.endpoint("https://192.168.1.1"), "admin", "secret") }.isFailure)
        assertEquals("destroy", calls.last())
    }
}
