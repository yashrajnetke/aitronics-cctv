package com.aitronics.cctv

import org.json.JSONArray
import org.junit.Assert.*
import org.junit.Test

class RouterTrafficTest {
    private val phone = RouterHost("AA:BB:CC:DD:EE:01", "Phone", listOf("192.168.1.4", "fd00::4"), true, null)
    @Test fun mapsOnlyKnownClientsAndPreservesCounters() {
        val rows = JSONArray("""[{"src":"192.168.1.4","dst":"1.1.1.1","layer4":"tcp","dport":443,"bytes":1200},{"src":"192.168.1.99","dst":"8.8.8.8"},{"src":"fd00:0:0:0:0:0:0:4","dst":"2606:4700:4700::1111"}]""")
        val flows = RouterTraffic.flows(rows, listOf(phone))
        assertEquals(2, flows.size)
        assertEquals(1200L, flows.first { it.destination == "1.1.1.1" }.bytes)
        assertEquals(443, flows.first { it.destination == "1.1.1.1" }.port)
        assertNull(flows.first { it.destination != "1.1.1.1" }.bytes)
    }
    @Test fun parsesOnlyClientDnsQueries() {
        val logs = JSONArray("""[{"msg":"daemon.info dnsmasq[123]: query[A] Example.COM from 192.168.1.4","time":1700000000000},{"msg":"dnsmasq[123]: reply example.com is 1.1.1.1"},{"msg":"dnsmasq[123]: query[AAAA] other.test from 192.168.1.9"},{"msg":"other: query[A] fake.test from 192.168.1.4"}]""")
        val events = RouterTraffic.dns(logs, listOf(phone))
        assertEquals(1, events.size)
        assertEquals("example.com", events[0].domain)
        assertEquals(1700000000000L, events[0].time)
    }
    @Test fun excludesAmbiguousAddresses() {
        val other = phone.copy(mac = "AA:BB:CC:DD:EE:02")
        val rows = JSONArray("""[{"src":"192.168.1.4","dst":"1.1.1.1"}]""")
        assertTrue(RouterTraffic.flows(rows, listOf(phone, other)).isEmpty())
    }
}
