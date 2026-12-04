package com.samlaun.billing.local

import android.content.Context
import android.util.Log
import fi.iki.elonen.NanoHTTPD
import java.io.ByteArrayInputStream
import java.io.File

/**
 * On-device HTTP server: static UI from assets + `/api` via [ApiRouter].
 */
class LocalApiServer(
    private val ctx: Context,
    db: LocalDb,
    port: Int = PORT,
) : NanoHTTPD(port) {

    private val router = ApiRouter(db)

    override fun serve(session: IHTTPSession): Response {
        return try {
            val uri = session.uri.substringBefore('?')
            when {
                uri == "/api/health" -> {
                    val body = """{"status":"ok","mode":"mobile-local"}"""
                    newFixedLengthResponse(Response.Status.OK, "application/json", body)
                }
                uri.startsWith("/api/") -> {
                    val path = uri.removePrefix("/api")
                    val body = readBody(session)
                    val auth = session.headers["authorization"]
                    router.handle(session, path, session.method, body, auth)
                }
                else -> staticAsset(uri)
            }
        } catch (e: Exception) {
            Log.e(TAG, "serve error", e)
            newFixedLengthResponse(
                Response.Status.INTERNAL_ERROR,
                "application/json",
                """{"detail":"${e.message?.replace("\"", "'") ?: "error"}"}""",
            )
        }
    }

    /**
     * NanoHTTPD stores POST JSON in `files["postData"]`, but PUT/PATCH bodies are
     * written to a temp file whose path is in `files["content"]`.
     */
    private fun readBody(session: IHTTPSession): String {
        return try {
            val map = HashMap<String, String>()
            session.parseBody(map)
            val postData = map["postData"]
            if (!postData.isNullOrEmpty()) return postData
            val contentPath = map["content"]
            if (!contentPath.isNullOrBlank()) {
                val f = File(contentPath)
                if (f.isFile) return f.readText(Charsets.UTF_8)
            }
            ""
        } catch (e: Exception) {
            Log.w(TAG, "readBody: ${e.message}")
            ""
        }
    }

    private fun staticAsset(uri: String): Response {
        val rel = when {
            uri == "/" || uri.isEmpty() -> "web/index.html"
            uri.startsWith("/") -> "web$uri"
            else -> "web/$uri"
        }
        return try {
            val mime = mimeFor(rel)
            val bytes = ctx.assets.open(rel).use { it.readBytes() }
            newFixedLengthResponse(Response.Status.OK, mime, ByteArrayInputStream(bytes), bytes.size.toLong())
        } catch (_: Exception) {
            try {
                val bytes = ctx.assets.open("web/index.html").use { it.readBytes() }
                newFixedLengthResponse(Response.Status.OK, "text/html", ByteArrayInputStream(bytes), bytes.size.toLong())
            } catch (e: Exception) {
                newFixedLengthResponse(Response.Status.NOT_FOUND, "text/plain", "Not found: $uri")
            }
        }
    }

    private fun mimeFor(path: String): String = when {
        path.endsWith(".html") -> "text/html"
        path.endsWith(".js") -> "application/javascript"
        path.endsWith(".css") -> "text/css"
        path.endsWith(".svg") -> "image/svg+xml"
        path.endsWith(".png") -> "image/png"
        path.endsWith(".json") || path.endsWith(".webmanifest") -> "application/json"
        else -> "application/octet-stream"
    }

    companion object {
        const val PORT = 8765
        const val LOCAL_URL = "http://127.0.0.1:$PORT"
        private const val TAG = "SamlaunLocalApi"
    }
}
