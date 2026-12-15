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
        body.add(action("Connect / refresh") { if (!busy) connectDialog() })
        body.add(action("Router administration page") {
            val uri = endpoint
            if (uri == null) Toast.makeText(this, "Connect to a router first", Toast.LENGTH_SHORT).show()
            else runCatching { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://${uri.rawAuthority}/"))) }
                .onFailure { Toast.makeText(this, "No browser available", Toast.LENGTH_SHORT).show() }
        })
        summary = text("Connect to an OpenWrt router to read its client inventory.", 16f); body.add(summary)
        filter = field("Search name, IP or MAC"); body.add(filter)
        filter.addTextChangedListener(object : android.text.TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) { render() }
            override fun afterTextChanged(s: android.text.Editable?) {}
        })
        list = column(); body.add(list)
    }
    private fun connectDialog() {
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
                password.text.clear(); dialog.dismiss(); load(uri, name, secret)
            }
        }
        dialog.show()
    }
    private fun load(uri: URI, user: String, password: String) {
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
                OpenWrtRouter(HttpsRouterTransport { network.openConnection(it.toURL()) as HttpURLConnection }).read(uri, user, password)
            }
            runOnUiThread {
                if (isFinishing || isDestroyed) return@runOnUiThread
                busy = false
                result.onSuccess {
                    endpoint = uri; snapshot = it
                    val time = java.text.DateFormat.getTimeInstance().format(java.util.Date())
                    summary.text = "${it.model ?: "OpenWrt router"} • ${uri.host}\n${it.hosts.size} known devices • Updated $time\nLeases can include offline devices." +
                        "\nWAN ${it.wanUp?.let { up -> if (up) "up" else "down" } ?: "unknown"} • Uptime ${it.uptime?.let { seconds -> "${seconds / 3600}h ${(seconds % 3600) / 60}m" } ?: "unknown"}" +
                        if (it.warnings.isEmpty()) "" else "\n${it.warnings.joinToString()}"
                    render()
                }.onFailure {
                    summary.text = "Connection failed. Check HTTPS certificate trust, address, credentials and router permissions. ${it.message ?: "Router unavailable"}"
                }
            }
        }
    }
    private fun render() {
        if (!::list.isInitialized || !::filter.isInitialized) return
        list.removeAllViews()
        val query = filter.text.toString().trim()
        val prefs = getSharedPreferences("router_labels", MODE_PRIVATE)
        val hosts = snapshot?.hosts ?: return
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
