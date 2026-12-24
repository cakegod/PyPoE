#include <curl/curl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef struct { char *data; int64_t len; } Bytes;
typedef struct { FILE *file; char *buffer; size_t used, limit; } Sink;

static size_t receive(void *data, size_t size, size_t count, void *ctx) {
    Sink *s = ctx;
    size_t n = count * size;
    if (n > s->limit - s->used) return 0;
    if (s->file) {
        if (fwrite(data, 1, n, s->file) != n) return 0;
    } else memcpy(s->buffer + s->used, data, n);
    s->used += n;
    return n;
}

// One easy handle per CLI process keeps the CDN connection warm across bundles.
int64_t fetch_https(Bytes url, Bytes path, Bytes buffer, int64_t limit) {
    static CURL *client;
    if (!client && !(client = curl_easy_init())) return -1;
    Sink sink = {.buffer = buffer.data, .limit = limit};
    if (path.len > 1) {
        sink.file = fopen(path.data, "wbx");
        if (!sink.file) return -1;
    } else if (limit > buffer.len) return -1;
    curl_easy_setopt(client, CURLOPT_URL, url.data);
    curl_easy_setopt(client, CURLOPT_FAILONERROR, 1L);
    curl_easy_setopt(client, CURLOPT_CONNECTTIMEOUT, 12L);
    curl_easy_setopt(client, CURLOPT_TIMEOUT, sink.file ? 180L : 25L);
    curl_easy_setopt(client, CURLOPT_WRITEFUNCTION, receive);
    curl_easy_setopt(client, CURLOPT_WRITEDATA, &sink);
    CURLcode result = curl_easy_perform(client);
    long status = 0;
    curl_easy_getinfo(client, CURLINFO_RESPONSE_CODE, &status);
    if (sink.file && fclose(sink.file)) return -1;
    if (result != CURLE_OK || status != 200) return -1;
    return sink.used;
}
