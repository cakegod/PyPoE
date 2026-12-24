// Test-only curl adapter. Never contact the network, even for an unexpected URL.
#define _GNU_SOURCE
#include <curl/curl.h>
#include <dlfcn.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#undef curl_easy_perform
#undef curl_easy_getinfo

CURLcode curl_easy_perform(CURL *handle) {
    char *url = NULL;
    if (curl_easy_getinfo(handle, CURLINFO_EFFECTIVE_URL, &url) || !url) return CURLE_FAILED_INIT;
    const char *path = strstr(url, "/Bundles2/");
    const char *root = getenv("FIXTURES");
    if (!root || !path || strstr(path, "..")) return CURLE_FAILED_INIT;
    char file[4096];
    if (snprintf(file, sizeof file, "file://%s%s", root, path) >= (int)sizeof file) return CURLE_FAILED_INIT;
    if (curl_easy_setopt(handle, CURLOPT_URL, file)) return CURLE_FAILED_INIT;
    CURLcode (*perform)(CURL *) = dlsym(RTLD_NEXT, "curl_easy_perform");
    return perform(handle);
}

CURLcode curl_easy_getinfo(CURL *handle, CURLINFO what, ...) {
    va_list args;
    va_start(args, what);
    if (what == CURLINFO_RESPONSE_CODE) {
        *va_arg(args, long *) = 200;
        va_end(args);
        return CURLE_OK;
    }
    char **url = va_arg(args, char **);
    va_end(args);
    CURLcode (*info)(CURL *, CURLINFO, ...) = dlsym(RTLD_NEXT, "curl_easy_getinfo");
    return info(handle, what, url);
}
