package com.aitronics.cctv

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.graphics.Color
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.Uri
import android.os.Bundle
import android.text.InputType
import android.view.View
import android.widget.*
import java.net.HttpURLConnection
import java.net.URI
import java.util.concurrent.Executors

/** An OpenWrt inventory view. Credentials live only for the duration of one request. */
class RouterActivity : Activity() {
    private val worker = Executors.newSingleThreadExecutor()
    private lateinit var body: LinearLayout
    private lateinit var list: LinearLayout
    private lateinit var summary: TextView
    private lateinit var filter: EditText
    private var snapshot: RouterSnapshot? = null
    private var endpoint: URI? = null
    private var busy = false
    private var activityMode = false
    private var updatedAt = 0L
    private fun dp(n: Int) = (n * resources.displayMetrics.density + .5f).toInt()
    private fun text(value: String, size: Float) = TextView(this).apply {
        text = value; textSize = size; setTextColor(Color.rgb(24, 37, 61)); setPadding(0, dp(5), 0, dp(5))
    }
    private fun field(h: String) = EditText(this).apply { hint = h; setSingleLine(true); isSaveEnabled = false }
    private fun column() = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
    private fun LinearLayout.add(v: View) { addView(v, LinearLayout.LayoutParams(-1, -2)) }
    private fun action(label: String, run: () -> Unit) = Button(this).apply {
        text = label; isAllCaps = false; setOnClickListener { run() }
    }
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        body = column().apply { setPadding(dp(18), dp(16), dp(18), dp(16)); setBackgroundColor(Color.rgb(247,249,253)) }
        setContentView(ScrollView(this).apply { addView(body) })
        body.add(text("Router dashboard", 26f))
        body.add(text("OpenWrt / LuCI • HTTPS connection", 15f))
        body.add(action("Connect / refresh devices") { if (!busy) connectDialog(false) })
        body.add(action("Live network activity") {
            if (!busy) AlertDialog.Builder(this).setTitle("Read router activity?")
                .setMessage("With your router account, AItronics will read current connection metadata and up to 500 existing system log entries to show DNS queries for known devices. Other log entries are discarded. Only use this on a network you administer with users' consent.")
                .setNegativeButton("Cancel", null).setPositiveButton("Connect") { _, _ -> connectDialog(true) }.show()
        })
        body.add(action("Show device list") { activityMode = false; updateSummary(); render() })
        body.add(action("Router administration page") {
            val uri = endpoint
            if (uri == null) Toast.makeText(this, "Connect to a router first", Toast.LENGTH_SHORT).show()
            else runCatching { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://${uri.rawAuthority}/"))) }
                .onFailure { Toast.makeText(this, "No browser available", Toast.LENGTH_SHORT).show() }
        })
        summary = text("Connect to an OpenWrt router to read its client inventory.", 16f); body.add(summary)
        filter = field("Search device, IP, MAC or domain"); body.add(filter)
        filter.addTextChangedListener(object : android.text.TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) { render() }
            override fun afterTextChanged(s: android.text.Editable?) {}
        })
        list = column(); body.add(list)
    }
    private fun connectDialog(includeActivity: Boolean) {
        val fields = column().apply { setPadding(dp(20), 0, dp(20), 0) }
        val address = field("https://192.168.1.1").apply {
            setText(endpoint?.let { "https://${it.rawAuthority}" } ?: "")
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
        }
        val user = field("Router username")
        val password = field("Router password").apply {
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
            importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO
        }
        fields.add(address); fields.add(user); fields.add(password)
        fields.add(text("Use the router's trusted HTTPS address. Your account needs LuCI inventory read access.", 14f))
        val dialog = AlertDialog.Builder(this).setTitle("Connect to OpenWrt").setView(fields)
            .setNegativeButton("Cancel", null).setPositiveButton("Connect", null).create()
        dialog.setOnShowListener {
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val uri = try { RouterInventory.endpoint(address.text.toString()) } catch (e: Exception) {
                    address.error = e.message ?: "Invalid address"; return@setOnClickListener
                }
                val name = user.text.toString().trim(); val secret = password.text.toString()
                if (name.isEmpty() || secret.isEmpty()) { password.error = "Enter username and password"; return@setOnClickListener }
                password.text.clear(); dialog.dismiss(); load(uri, name, secret, includeActivity)
            }
        }
        dialog.show()
    }
    private fun load(uri: URI, user: String, password: String, includeActivity: Boolean) {
        val cm = getSystemService(ConnectivityManager::class.java)
        val network = (listOfNotNull(cm.activeNetwork) + cm.allNetworks.toList()).distinct().firstOrNull {
            val c = cm.getNetworkCapabilities(it)
            c != null && !c.hasTransport(NetworkCapabilities.TRANSPORT_VPN) &&
                (c.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) || c.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET))
        }
        if (network == null) { summary.text = "Connect to the router's Wi-Fi or Ethernet first."; return }
        busy = true; summary.text = "Reading router inventory…"
        worker.execute {
            val result = runCatching {
                OpenWrtRouter(HttpsRouterTransport { network.openConnection(it.toURL()) as HttpURLConnection }).read(uri, user, password, includeActivity)
            }
            runOnUiThread {
                if (isFinishing || isDestroyed) return@runOnUiThread
                busy = false
                result.onSuccess {
                    endpoint = uri; snapshot = it; activityMode = includeActivity; updatedAt = System.currentTimeMillis()
                    updateSummary()
                    render()
                }.onFailure {
                    summary.text = "Connection failed. Check HTTPS certificate trust, address, credentials and router permissions. ${it.message ?: "Router unavailable"}"
                }
            }
        }
    }
    private fun size(bytes: Long?): String {
        if (bytes == null) return "Unavailable"
        return when {
            bytes >= 1_000_000_000 -> String.format(java.util.Locale.US, "%.2f GB", bytes / 1e9)
            bytes >= 1_000_000 -> String.format(java.util.Locale.US, "%.2f MB", bytes / 1e6)
            bytes >= 1_000 -> String.format(java.util.Locale.US, "%.1f KB", bytes / 1e3)
            else -> "$bytes B"
        }
    }
    private fun updateSummary() {
        val s = snapshot ?: return
        val time = java.text.DateFormat.getTimeInstance().format(java.util.Date(updatedAt))
        summary.text = "${s.model ?: "OpenWrt router"} • ${endpoint?.host}\n${s.hosts.size} known devices • Updated $time" +
            "\nWAN ${s.wanUp?.let { if (it) "up" else "down" } ?: "unknown"}" +
            if (activityMode) "\nWAN received ${size(s.activity?.wanRx)} • sent ${size(s.activity?.wanTx)}\nInterface counters since reset; not a billing total."
            else "\nLeases can include offline devices."
        if (s.warnings.isNotEmpty()) summary.append("\n${s.warnings.joinToString()}")
    }
    private fun renderActivity(s: RouterSnapshot, query: String) {
        val data = s.activity
        val prefs = getSharedPreferences("router_labels", MODE_PRIVATE)
        fun name(host: RouterHost) = prefs.getString(host.mac, null) ?: host.name
        list.add(text("Current connections", 21f))
        if (data?.flows == null) list.add(text("Connection counters are unavailable. Check LuCI permissions.", 15f))
        else {
            val groups = data.flows.groupBy { it.device }
            for ((host, flows) in groups) {
                val total = flows.mapNotNull { it.bytes }.fold(0L) { a, b -> if (Long.MAX_VALUE - a < b) Long.MAX_VALUE else a + b }
                val detail = "${name(host)} • ${host.addresses.joinToString()} • ${size(total)}"
                if (detail.contains(query, true) || flows.any { it.destination.contains(query, true) }) {
                    list.add(text("$detail\n${flows.size} tracked connections", 16f))
                }
            }
            list.add(text("Bytes cover currently tracked flows in both directions. Zero can mean accounting is disabled. LAN traffic may be included.", 14f))
            val matching = data.flows.filter { "${name(it.device)} ${it.destination} ${it.protocol} ${it.port ?: ""}".contains(query, true) }
            for (f in matching.take(150)) list.add(text("${name(f.device)} → ${f.destination}${f.port?.let { ":$it" } ?: ""} • ${f.protocol} • ${size(f.bytes)}", 15f))
            if (matching.size > 150) list.add(text("Showing first 150 connections. Search to narrow results.", 14f))
            if (matching.isEmpty()) list.add(text("No matching tracked connections.", 15f))
        }
        list.add(text("Recent DNS requests", 21f))
        if (data?.dns == null) list.add(text("Router log access is unavailable.", 15f))
        else {
            list.add(text("Only domains present in existing dnsmasq logs appear. Encrypted DNS and cached lookups may be missing. A lookup does not prove a visit. Message contents and full URLs are not shown.", 14f))
            val events = data.dns.filter { "${name(it.device)} ${it.domain}".contains(query, true) }
            for (e in events.take(100)) {
                val time = if (e.time > 0) java.text.DateFormat.getDateTimeInstance().format(java.util.Date(e.time)) else "Unknown time"
                list.add(text("${name(e.device)} • ${e.domain}\n$time", 15f))
            }
            if (events.isEmpty()) list.add(text("No matching DNS queries in the last 500 log entries.", 15f))
        }
    }
    private fun render() {
        if (!::list.isInitialized || !::filter.isInitialized) return
        list.removeAllViews()
        val query = filter.text.toString().trim()
        val prefs = getSharedPreferences("router_labels", MODE_PRIVATE)
        val current = snapshot ?: return
        if (activityMode) { renderActivity(current, query); return }
        val hosts = current.hosts
        for (host in hosts) {
            val name = prefs.getString(host.mac, null) ?: host.name
            val details = "$name ${host.mac} ${host.addresses.joinToString()}"
            if (!details.contains(query, ignoreCase = true)) continue
            val card = column().apply {
                setPadding(dp(12),dp(8),dp(12),dp(8))
                setBackgroundColor(Color.WHITE); elevation = dp(2).toFloat()
            }
            card.add(text(name, 19f))
            card.add(text("${host.addresses.joinToString().ifEmpty { "Address unavailable" }}\n${host.mac}\n" +
                if (host.wifi) "Wi-Fi associated${host.signal?.let { " • $it dBm" } ?: ""}" else "Connection status unknown", 14f))
            card.add(action("Details / local label") { detailsDialog(host, name) })
            list.addView(card, LinearLayout.LayoutParams(-1,-2).apply { bottomMargin = dp(10) })
        }
        if (list.childCount == 0) list.add(text("No matching devices", 15f))
    }
    private fun detailsDialog(host: RouterHost, name: String) {
        val label = field("Label in AItronics").apply { setText(name) }
        val box = column().apply { setPadding(dp(20),0,dp(20),0); add(text("MAC ${host.mac}\n${host.addresses.joinToString().ifEmpty { "Address unavailable" }}", 15f)); add(label) }
        AlertDialog.Builder(this).setTitle("Device details").setView(box).setNegativeButton("Close", null)
            .setPositiveButton("Save local label") { _, _ ->
                val value = label.text.toString().trim().take(80)
                val prefs = getSharedPreferences("router_labels", MODE_PRIVATE).edit()
                if (value.isEmpty()) prefs.remove(host.mac) else prefs.putString(host.mac, value)
                prefs.apply(); render()
            }.show()
    }
    override fun onDestroy() { worker.shutdownNow(); super.onDestroy() }
}
