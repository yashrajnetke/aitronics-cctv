package com.aitronics.cctv

import org.json.JSONArray
import org.json.JSONObject
import java.net.URI
import java.util.Locale

/** Router data is reported as observed or leased. A lease alone does not prove a host is online. */
data class RouterHost(val mac: String, val name: String, val addresses: List<String>, val wifi: Boolean, val signal: Int?)
data class RouterSnapshot(val model: String?, val hosts: List<RouterHost>, val warnings: List<String>, val uptime: Long?, val wanUp: Boolean?, val activity: RouterActivityData? = null)

object RouterInventory {
    private val macPattern = Regex("[0-9A-F]{2}(:[0-9A-F]{2}){5}")
    fun mac(value: String?): String? = value?.trim()?.uppercase(Locale.ROOT)?.takeIf { macPattern.matches(it) }
    fun endpoint(raw: String): URI {
        val uri = URI(raw.trim())
        require(uri.scheme == "https" && uri.rawUserInfo == null && uri.rawQuery == null && uri.rawFragment == null &&
            (uri.rawPath.isNullOrEmpty() || uri.rawPath == "/") && uri.host != null &&
            CameraAddress.isPrivateIpv4(uri.host) && (uri.port == -1 || uri.port in 1..65535)) {
            "Enter an HTTPS address with a private IPv4 address, for example https://192.168.1.1"
        }
        return URI("https", null, uri.host, uri.port, "/ubus", null, null)
    }

    fun merge(leases: JSONObject?, hints: JSONObject?, stations: JSONArray?): List<RouterHost> {
        data class Entry(var name: String = "", val addresses: MutableSet<String> = linkedSetOf(), var wifi: Boolean = false, var signal: Int? = null)
        val hosts = linkedMapOf<String, Entry>()
        fun entry(raw: String?): Entry? = mac(raw)?.let { hosts.getOrPut(it) { Entry() } }
        fun address(e: Entry, value: String?) {
            value?.trim()?.takeIf { it.length in 2..64 && it.all { c -> c.isDigit() || c in ".:abcdefABCDEF" } }?.let { e.addresses.add(it) }
        }
        fun name(e: Entry, value: String?) {
            val clean = value.orEmpty().filterNot { it.isISOControl() }.trim().take(80)
            if (e.name.isEmpty() && clean.isNotEmpty() && clean != "*") e.name = clean
        }
        val rows = leases?.optJSONArray("dhcp_leases")
        if (rows != null) for (i in 0 until rows.length()) rows.optJSONObject(i)?.let { row ->
            entry(row.optString("macaddr"))?.let { e -> name(e, row.optString("hostname")); address(e, row.optString("ipaddr")) }
        }
        if (hints != null) for (key in hints.keys()) {
            val row = hints.optJSONObject(key) ?: continue
            val e = entry(key) ?: continue
            name(e, row.optString("name"))
            for (field in listOf("ipaddrs", "ip6addrs")) row.optJSONArray(field)?.let { a ->
                for (i in 0 until a.length()) address(e, a.optString(i))
            }
        }
        if (stations != null) for (i in 0 until stations.length()) stations.optJSONObject(i)?.let { row ->
            entry(row.optString("mac"))?.let { e -> e.wifi = true; if (row.has("signal")) e.signal = row.optInt("signal") }
        }
        return hosts.map { (key, e) -> RouterHost(key, e.name.ifEmpty { "Unnamed device" }, e.addresses.toList(), e.wifi, e.signal) }
            .sortedWith(compareBy<RouterHost, String>(String.CASE_INSENSITIVE_ORDER) { it.name })
    }
}
