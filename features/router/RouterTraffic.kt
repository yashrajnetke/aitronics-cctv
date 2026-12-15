package com.aitronics.cctv

import org.json.JSONArray
import java.net.InetAddress
import java.util.Locale

data class RouterFlow(val device: RouterHost, val destination: String, val protocol: String, val port: Int?, val bytes: Long?)
data class RouterDnsEvent(val device: RouterHost, val domain: String, val time: Long)
data class RouterActivityData(val flows: List<RouterFlow>?, val dns: List<RouterDnsEvent>?, val wanRx: Long?, val wanTx: Long?)

object RouterTraffic {
    // Accept numeric addresses only. Never resolve a router-supplied hostname.
    private fun address(raw: String): String? {
        val s = raw.trim()
        if (s.length !in 2..45 || !s.all { it in "0123456789abcdefABCDEF.:" }) return null
        if (!s.contains(':')) {
            val parts = s.split('.')
            if (parts.size != 4 || parts.any { it.isEmpty() || it.length > 3 || (it.toIntOrNull() ?: -1) !in 0..255 }) return null
            return parts.joinToString(".") { it.toInt().toString() }
        }
        return runCatching { InetAddress.getByName(s).hostAddress }.getOrNull()
    }
    private fun owners(hosts: List<RouterHost>): Map<String, RouterHost> {
        val map = mutableMapOf<String, RouterHost>()
        val ambiguous = mutableSetOf<String>()
        for (host in hosts) for (ip in host.addresses) {
            val key = address(ip) ?: continue
            if (map.containsKey(key) && map[key]?.mac != host.mac) ambiguous.add(key)
            map[key] = host
        }
        ambiguous.forEach { map.remove(it) }
        return map
    }
    fun flows(rows: JSONArray, hosts: List<RouterHost>): List<RouterFlow> {
        val owners = owners(hosts)
        val result = mutableListOf<RouterFlow>()
        for (i in 0 until rows.length()) {
            val row = rows.optJSONObject(i) ?: continue
            val key = address(row.optString("src")) ?: continue
            val owner = owners[key] ?: continue
            val dest = address(row.optString("dst")) ?: continue
            val port = row.optInt("dport", -1).takeIf { it in 1..65535 }
            val bytes = if (row.has("bytes") && !row.isNull("bytes")) row.optLong("bytes", -1).takeIf { it >= 0 } else null
            val protocol = row.optString("layer4", "unknown").lowercase(Locale.ROOT).take(16)
            result.add(RouterFlow(owner, dest, protocol, port, bytes))
        }
        return result.sortedWith(compareBy<RouterFlow> { it.device.name }.thenByDescending { it.bytes ?: -1L })
    }
    private val query = Regex("""(?:^|\s)dnsmasq(?:\[\d+\])?:\s+query\[[A-Za-z0-9]+]\s+([A-Za-z0-9_.-]{1,253})\s+from\s+([0-9a-fA-F:.]+)(?:\s|$)""")
    fun dns(rows: JSONArray, hosts: List<RouterHost>): List<RouterDnsEvent> {
        val owners = owners(hosts)
        val result = mutableListOf<RouterDnsEvent>()
        for (i in 0 until rows.length()) {
            val row = rows.optJSONObject(i) ?: continue
            val match = query.find(row.optString("msg")) ?: continue
            val key = address(match.groupValues[2]) ?: continue
            val owner = owners[key] ?: continue
            val domain = match.groupValues[1].trimEnd('.').lowercase(Locale.ROOT)
            if (domain.isEmpty() || domain.split('.').any { it.isEmpty() || it.length > 63 }) continue
            result.add(RouterDnsEvent(owner, domain, row.optLong("time", 0)))
        }
        return result.sortedByDescending { it.time }
    }
}
