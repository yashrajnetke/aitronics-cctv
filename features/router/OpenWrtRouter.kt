package com.aitronics.cctv

import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URI
import javax.net.ssl.HttpsURLConnection

/** Transport is injectable so protocol and failure handling can be tested without a router. */
fun interface RouterTransport { fun post(endpoint: URI, request: JSONObject): JSONObject }

class OpenWrtRouter(private val transport: RouterTransport) {
    private val anonymous = "00000000000000000000000000000000"
    private fun call(endpoint: URI, session: String, objectName: String, method: String, args: JSONObject = JSONObject()): JSONObject {
        val request = JSONObject().put("jsonrpc", "2.0").put("id", 1).put("method", "call")
            .put("params", JSONArray().put(session).put(objectName).put(method).put(args))
        val response = transport.post(endpoint, request)
        if (response.has("error")) throw IllegalStateException("Router denied or does not support $objectName.$method")
        val result = response.optJSONArray("result") ?: throw IllegalStateException("Unexpected router response")
        if (result.optInt(0, -1) != 0) throw IllegalStateException("Router denied or does not support $objectName.$method")
        return result.optJSONObject(1) ?: JSONObject()
    }

    fun read(endpoint: URI, username: String, password: String, includeActivity: Boolean = false): RouterSnapshot {
        require(username.isNotBlank() && password.isNotEmpty()) { "Enter your router username and password" }
        val login = call(endpoint, anonymous, "session", "login", JSONObject().put("username", username).put("password", password))
        val session = login.optString("ubus_rpc_session")
        require(Regex("[a-fA-F0-9]{32}").matches(session)) { "Router did not return a valid session" }
        try {
            val warnings = mutableListOf<String>()
            fun optional(obj: String, method: String, args: JSONObject = JSONObject()): JSONObject? = try {
                call(endpoint, session, obj, method, args)
            } catch (_: Exception) { warnings.add("$obj.$method unavailable"); null }
            val leases = optional("luci-rpc", "getDHCPLeases")
            val hints = optional("luci-rpc", "getHostHints")
            if (leases == null && hints == null) throw IllegalStateException("Router account cannot read the LuCI client inventory")
            val model = optional("system", "board")?.optString("model")?.takeIf { it.isNotBlank() }
            val info = optional("system", "info")
            val uptime = info?.takeIf { it.has("uptime") }?.optLong("uptime")
            val wan = optional("network.interface.wan", "status")
            val wanUp = wan?.takeIf { it.has("up") }?.optBoolean("up")
            val stations = JSONArray()
            val devices = optional("iwinfo", "devices")?.optJSONArray("devices")
            if (devices != null) for (i in 0 until devices.length()) {
                val device = devices.optString(i)
                val rows = optional("iwinfo", "assoclist", JSONObject().put("device", device))?.optJSONArray("results")
                if (rows != null) for (j in 0 until rows.length()) rows.optJSONObject(j)?.let { stations.put(it) }
            }
            val hosts = RouterInventory.merge(leases, hints, stations)
            val activity = if (includeActivity) {
                val flows = optional("luci", "getConntrackList")?.optJSONArray("result")?.let { RouterTraffic.flows(it, hosts) }
                // Request only a bounded, non-streaming snapshot. Other log entries are discarded.
                val dns = optional("log", "read", JSONObject().put("stream", false).put("lines", 500))
                    ?.optJSONArray("log")?.let { RouterTraffic.dns(it, hosts) }
                val device = wan?.optString("l3_device")?.takeIf { it.matches(Regex("[a-zA-Z0-9_.:@-]{1,64}")) }
                val stats = device?.let { optional("network.device", "status", JSONObject().put("name", it)) }?.optJSONObject("statistics")
                fun counter(key: String): Long? = stats?.takeIf { it.has(key) && !it.isNull(key) }?.optLong(key, -1)?.takeIf { it >= 0 }
                RouterActivityData(flows, dns, counter("rx_bytes"), counter("tx_bytes"))
            } else null
            return RouterSnapshot(model, hosts, warnings, uptime, wanUp, activity)
        } finally {
            runCatching { call(endpoint, session, "session", "destroy", JSONObject().put("ubus_rpc_session", session)) }
        }
    }
}

class HttpsRouterTransport(private val open: (URI) -> HttpURLConnection = { it.toURL().openConnection() as HttpURLConnection }) : RouterTransport {
    override fun post(endpoint: URI, request: JSONObject): JSONObject {
        require(endpoint.scheme == "https" && CameraAddress.isPrivateIpv4(endpoint.host))
        val connection = open(endpoint)
        require(connection is HttpsURLConnection)
        try {
            connection.instanceFollowRedirects = false
            connection.connectTimeout = 8000
            connection.readTimeout = 12000
            connection.requestMethod = "POST"
            connection.doOutput = true
            connection.setRequestProperty("Content-Type", "application/json")
            connection.outputStream.use { it.write(request.toString().toByteArray(Charsets.UTF_8)) }
            if (connection.responseCode != 200) throw IllegalStateException("Router returned HTTP ${connection.responseCode}")
            val bytes = connection.inputStream.use { input ->
                val out = java.io.ByteArrayOutputStream()
                val buffer = ByteArray(8192)
                while (true) {
                    val n = input.read(buffer)
                    if (n < 0) break
                    require(out.size() + n <= 2 * 1024 * 1024) { "Router response is too large" }
                    out.write(buffer, 0, n)
                }
                out.toByteArray()
            }
            return JSONObject(String(bytes, Charsets.UTF_8))
        } finally { connection.disconnect() }
    }
}
