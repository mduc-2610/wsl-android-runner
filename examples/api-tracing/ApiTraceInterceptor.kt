package com.example.apitrace

import android.util.Log
import com.example.app.BuildConfig
import okhttp3.Interceptor
import okhttp3.HttpUrl
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.Response
import okio.Buffer
import okio.BufferedSink
import okio.ForwardingSink
import okio.Okio
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject
import java.io.IOException
import java.util.UUID

class ApiTraceInterceptor : Interceptor {
    init {
        check(BuildConfig.DEBUG) { "API tracing is only available in debug builds." }
    }

    override fun intercept(chain: Interceptor.Chain): Response {
        val originalRequest = chain.request()
        val capture = BodyCapture()
        val tracedBody = prepareRequestBody(originalRequest.body, capture)
        val request = if (tracedBody != null) {
            originalRequest.newBuilder()
                .method(originalRequest.method, tracedBody)
                .build()
        } else {
            originalRequest
        }
        val traceId = UUID.randomUUID().toString()
        val startedAtNanos = System.nanoTime()
        var response: Response? = null
        var failure: IOException? = null

        try {
            response = chain.proceed(request)
            return response
        } catch (error: IOException) {
            failure = error
            throw error
        } finally {
            logCall(
                request = originalRequest,
                traceId = traceId,
                durationMs = (System.nanoTime() - startedAtNanos) / 1_000_000,
                requestCapture = capture,
                response = response,
                failure = failure,
            )
        }
    }

    private fun prepareRequestBody(body: RequestBody?, capture: BodyCapture): RequestBody? {
        if (body == null) {
            capture.omittedReason = "no_body"
            return null
        }
        if (!isJson(body.contentType()?.subtype)) {
            capture.omittedReason = "not_json"
            return null
        }

        val length = body.contentLength()
        if (length !in 0..MAX_CAPTURE_BYTES.toLong()) {
            capture.omittedReason = if (length < 0) "unknown_length" else "body_too_large"
            return null
        }
        return CapturingRequestBody(body, capture)
    }

    private fun logCall(
        request: Request,
        traceId: String,
        durationMs: Long,
        requestCapture: BodyCapture,
        response: Response?,
        failure: IOException?,
    ) {
        val event = JSONObject()
            .put("event", "http_call")
            .put("trace_id", traceId)
            .put("timestamp_ms", System.currentTimeMillis())
            .put("method", request.method)
            .put("url", redactQueryValues(request.url))
            .put("duration_ms", durationMs)
            .put("status", response?.code ?: JSONObject.NULL)
            .put("error", failure?.javaClass?.simpleName ?: JSONObject.NULL)

        val requestPayload = requestCapture.redactedPayload()
        if (requestPayload != null) {
            event.put("request_payload", requestPayload)
        } else {
            event.put("request_payload_omitted", requestCapture.omittedReason ?: "not_captured")
        }

        if (response != null) {
            val (payload, omittedReason) = captureResponsePayload(response)
            if (payload != null) {
                event.put("response_payload", payload)
            } else {
                event.put("response_payload_omitted", omittedReason)
            }
        }

        Log.i(TAG, event.toString())
    }

    private fun captureResponsePayload(response: Response): Pair<String?, String> {
        val body = response.body
        if (!isJson(body.contentType()?.subtype)) {
            return null to "not_json"
        }
        if (body.contentLength() > MAX_CAPTURE_BYTES) {
            return null to "body_too_large"
        }

        return try {
            val bytes = response.peekBody(MAX_CAPTURE_BYTES + 1L).bytes()
            if (bytes.size > MAX_CAPTURE_BYTES) {
                return null to "body_too_large"
            }
            val charset = body.contentType()?.charset(Charsets.UTF_8) ?: Charsets.UTF_8
            val redacted = redactJson(String(bytes, charset))
                ?: return null to "invalid_or_unsupported_json"
            redacted to ""
        } catch (error: IOException) {
            null to "read_error_${error.javaClass.simpleName}"
        }
    }

    private fun redactQueryValues(url: HttpUrl): String {
        val builder = url.newBuilder()
        url.queryParameterNames.forEach { name ->
            builder.setQueryParameter(name, REDACTED)
        }
        return builder.build().toString()
    }

    private fun isJson(subtype: String?): Boolean =
        subtype?.contains("json", ignoreCase = true) == true

    private fun redactJson(text: String): String? {
        val trimmed = text.trim()
        return try {
            when {
                trimmed.startsWith("{") ->
                    JSONObject(trimmed).also(::redactObject).toString()
                trimmed.startsWith("[") ->
                    JSONArray(trimmed).also(::redactArray).toString()
                else -> null
            }
        } catch (_: JSONException) {
            null
        }
    }

    private fun redactObject(value: JSONObject) {
        val keys = value.keys()
        while (keys.hasNext()) {
            val key = keys.next()
            if (isSensitiveKey(key)) {
                value.put(key, REDACTED)
            } else {
                redactValue(value.opt(key))
            }
        }
    }

    private fun redactArray(value: JSONArray) {
        for (index in 0 until value.length()) {
            redactValue(value.opt(index))
        }
    }

    private fun redactValue(value: Any?) {
        when (value) {
            is JSONObject -> redactObject(value)
            is JSONArray -> redactArray(value)
        }
    }

    private fun isSensitiveKey(key: String): Boolean {
        val normalized = key.lowercase().filter(Char::isLetterOrDigit)
        return SENSITIVE_KEY_MARKERS.any(normalized::contains)
    }

    private class BodyCapture {
        var bytes: ByteArray? = null
        var omittedReason: String? = null

        fun redactedPayload(): String? {
            val captured = bytes ?: return null
            return redactJson(String(captured, Charsets.UTF_8)).also {
                if (it == null) omittedReason = "invalid_or_unsupported_json"
            }
        }
    }

    private class CapturingRequestBody(
        private val delegate: RequestBody,
        private val capture: BodyCapture,
    ) : RequestBody() {
        override fun contentType() = delegate.contentType()
        override fun contentLength() = delegate.contentLength()
        override fun isDuplex() = delegate.isDuplex()
        override fun isOneShot() = delegate.isOneShot()

        override fun writeTo(sink: BufferedSink) {
            val captured = Buffer()
            var totalBytes = 0L
            var completed = false
            val forwardingSink = object : ForwardingSink(sink) {
                override fun write(source: Buffer, byteCount: Long) {
                    val remaining = MAX_CAPTURE_BYTES - captured.size
                    if (remaining > 0) {
                        source.copyTo(captured, 0, minOf(remaining, byteCount))
                    }
                    totalBytes += byteCount
                    super.write(source, byteCount)
                }
            }
            val bufferedSink = Okio.buffer(forwardingSink)

            try {
                delegate.writeTo(bufferedSink)
                bufferedSink.flush()
                completed = true
            } finally {
                if (completed && totalBytes <= MAX_CAPTURE_BYTES) {
                    capture.bytes = captured.readByteArray()
                } else {
                    capture.omittedReason =
                        if (totalBytes > MAX_CAPTURE_BYTES) "body_too_large" else "write_incomplete"
                }
            }
        }
    }

    private companion object {
        const val TAG = "ApiTrace"
        const val MAX_CAPTURE_BYTES = 1024
        const val REDACTED = "[REDACTED]"
        val SENSITIVE_KEY_MARKERS = listOf(
            "password",
            "passwd",
            "token",
            "secret",
            "auth",
            "credential",
            "apikey",
            "authorization",
            "cookie",
            "session",
            "email",
            "phone",
            "userid",
            "accountid",
        )
    }
}
