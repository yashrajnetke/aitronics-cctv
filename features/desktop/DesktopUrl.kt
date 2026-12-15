package com.aitronics.cctv

import java.net.URI
import java.util.Locale

/** The user chooses a trusted Guacamole gateway. Navigation stays on that HTTPS origin. */
object DesktopUrl {
    fun parse(raw: String): URI {
        val uri = URI(raw.trim())
        require(uri.scheme?.lowercase(Locale.ROOT) == "https" && !uri.host.isNullOrBlank() &&
            uri.rawUserInfo == null && uri.rawQuery == null && uri.rawFragment == null &&
            (uri.port == -1 || uri.port in 1..65535)) {
            "Enter a trusted HTTPS Guacamole address, for example https://pc.example.local/guacamole/"
        }
        val path = uri.rawPath.orEmpty().ifEmpty { "/" }
        return URI.create("https://" + uri.rawAuthority + if (path.endsWith("/")) path else "$path/")
    }
    fun sameOrigin(base: URI, target: String): Boolean = runCatching {
        val other = URI(target)
        fun port(uri: URI) = if (uri.port == -1) 443 else uri.port
        other.scheme.equals("https", true) && other.rawUserInfo == null &&
            base.host.equals(other.host, true) && port(base) == port(other)
    }.getOrDefault(false)
}
