# Debug-build API tracing

This example records HTTP metadata and small JSON request/response payloads from an app you control. It does not inspect or modify an installed APK: the interceptor must be compiled into your app's **debug** build and added to its OkHttp client. It does not bypass TLS or capture traffic from unrelated apps.

## Add the interceptor to your app

Copy [`ApiTraceInterceptor.kt`](../examples/api-tracing/ApiTraceInterceptor.kt) into the app's `src/debug/java` source set. Change its package and the `BuildConfig` import to match your app. The example uses the OkHttp dependency already present in the app; it also uses Android's built-in `org.json`.

Install the interceptor only in the debug client:

```kotlin
val client = OkHttpClient.Builder()
    .addInterceptor(ApiTraceInterceptor())
    .build()
```

The interceptor:

- emits one JSON record per call under the `ApiTrace` log tag, with a local trace ID, timestamp, method, URL, status, and duration;
- redacts all query parameter values and common credential/identity fields in JSON objects;
- captures JSON bodies only when their declared or observed size is at most 1 KiB; other content types, unknown-length request bodies, invalid JSON, and oversized bodies are omitted with a reason;
- does not log HTTP headers, and does not add trace headers to requests;
- is placed in the debug source set and checks `BuildConfig.DEBUG`.

The trace ID is local to the log record, and `duration_ms` measures through response headers (or failure), not completion of the full response-body download.

Review the redaction markers for your API's field names before using this with real data. Treat captured logs as sensitive, use test accounts, and do not upload them to a third party. URL path segments are retained and may themselves contain identifiers.

## Capture from ReDroid

Build and install your own instrumented debug APK, then launch it in ReDroid. With the app process running:

```bash
python3 tools/capture_api_trace.py --package com.example.app
```

Records are streamed to stdout. To append them to a file:

```bash
python3 tools/capture_api_trace.py \
  --package com.example.app \
  --serial 127.0.0.1:5555 \
  --output ./data/api-trace.jsonl
```

Stop with Ctrl+C. The collector attaches to the app PID that is running when it starts; restart the collector if the app process restarts. It requires `adb` on `PATH` (or pass `--adb /path/to/adb`) and does not clear the device log buffer.

The collector only reads `ApiTrace` records for the selected process. It cannot produce API payloads unless the app's debug source build emits them through the provided interceptor.
