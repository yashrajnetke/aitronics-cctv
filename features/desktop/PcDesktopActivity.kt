package com.aitronics.cctv

import android.app.Activity
import android.app.AlertDialog
import android.graphics.Color
import android.net.http.SslError
import android.os.Build
import android.os.Bundle
import android.text.InputType
import android.view.View
import android.webkit.*
import android.widget.*
import java.net.URI

/** A browser for an explicitly configured, authenticated Guacamole gateway. */
class PcDesktopActivity : Activity() {
    private companion object { var webReady = false }
    private var web: WebView? = null
    private var origin: URI? = null
    private var area: LinearLayout? = null
    private fun dp(n: Int) = (n * resources.displayMetrics.density + .5f).toInt()
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Build.VERSION.SDK_INT < 28) {
            AlertDialog.Builder(this).setMessage("PC desktop requires Android 9 or newer.")
                .setPositiveButton("Close") { _, _ -> finish() }.show()
            return
        }
        // This activity runs in its own process, separate from camera web sessions.
        if (!webReady) {
            WebView.setDataDirectorySuffix("pcdesktop")
            webReady = true
        }
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Color.WHITE) }
        val bar = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        fun button(label: String, click: () -> Unit) = Button(this).apply {
            text = label; isAllCaps = false; setOnClickListener { click() }
        }
        bar.addView(button("Address") { addressDialog() }, LinearLayout.LayoutParams(0, -2, 1f))
        bar.addView(button("Reload") { web?.reload() }, LinearLayout.LayoutParams(0, -2, 1f))
        bar.addView(button("Disconnect") { disconnect() }, LinearLayout.LayoutParams(0, -2, 1f))
        bar.addView(button("Help") { showHelp() }, LinearLayout.LayoutParams(0, -2, 1f))
        root.addView(bar)
        area = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        root.addView(area, LinearLayout.LayoutParams(-1, 0, 1f))
        setContentView(root)
        addressDialog()
    }
    private fun showHelp() {
        AlertDialog.Builder(this).setTitle("PC desktop setup")
            .setMessage("Enable Remote Desktop on a supported Windows PC. Configure an authenticated Apache Guacamole gateway with an RDP connection to your PC. Set up trusted HTTPS for the gateway, then enter its /guacamole/ URL here. A PC IP alone cannot open the desktop. Use the gateway sign-in screen to connect.")
            .setPositiveButton("OK", null).show()
    }
    private fun addressDialog() {
        val field = EditText(this).apply {
            hint = "https://your-gateway/guacamole/"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            setSingleLine(true); isSaveEnabled = false
            setText(getSharedPreferences("pc_gateway", MODE_PRIVATE).getString("url", ""))
        }
        val box = LinearLayout(this).apply { setPadding(dp(20), 0, dp(20), 0); addView(field) }
        val dialog = AlertDialog.Builder(this).setTitle("Open PC desktop")
            .setMessage("Enter your trusted HTTPS Apache Guacamole gateway URL. Sign in on the gateway, then select your PC.")
            .setView(box).setNegativeButton("Cancel") { _, _ -> if (web == null) finish() }
            .setNeutralButton("Setup help") { _, _ -> showHelp() }.setPositiveButton("Connect", null).create()
        dialog.setOnShowListener {
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val uri = runCatching { DesktopUrl.parse(field.text.toString()) }.getOrElse {
                    field.error = it.message ?: "Invalid HTTPS address"; return@setOnClickListener
                }
                getSharedPreferences("pc_gateway", MODE_PRIVATE).edit().putString("url", uri.toString()).apply()
                dialog.dismiss(); open(uri)
            }
        }
        dialog.show()
    }
    private fun open(uri: URI) {
        clearWeb()
        origin = uri
        val view = WebView(this)
        web = view
        CookieManager.getInstance().setAcceptCookie(true)
        CookieManager.getInstance().setAcceptThirdPartyCookies(view, false)
        view.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            setSupportMultipleWindows(false)
        }
        view.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                return !DesktopUrl.sameOrigin(uri, request.url.toString())
            }
            override fun onReceivedSslError(view: WebView, handler: SslErrorHandler, error: SslError) {
                handler.cancel()
                Toast.makeText(this@PcDesktopActivity, "Certificate not trusted. Check gateway HTTPS.", Toast.LENGTH_LONG).show()
            }
            override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                if (request.isForMainFrame) Toast.makeText(this@PcDesktopActivity, "Cannot reach the gateway. Check Wi-Fi and URL.", Toast.LENGTH_LONG).show()
            }
        }
        area?.addView(view, LinearLayout.LayoutParams(-1, -1))
        view.loadUrl(uri.toString())
    }
    private fun clearWeb() {
        web?.let { view ->
            area?.removeView(view)
            view.stopLoading()
            view.clearHistory()
            view.destroy()
        }
        web = null
        origin = null
    }
    private fun disconnect() {
        AlertDialog.Builder(this).setTitle("Disconnect PC?")
            .setMessage("Sign out in Guacamole first to end the gateway session.")
            .setNegativeButton("Cancel", null).setPositiveButton("Disconnect") { _, _ ->
                clearWeb()
                CookieManager.getInstance().removeAllCookies { finish() }
                WebStorage.getInstance().deleteAllData()
            }.show()
    }
    @Deprecated("Deprecated in Android")
    override fun onBackPressed() {
        val view = web
        if (view != null && view.canGoBack()) view.goBack()
        else if (view != null) disconnect() else super.onBackPressed()
    }
    override fun onDestroy() {
        clearWeb()
        super.onDestroy()
    }
}
