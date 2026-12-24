#define PCRE2_CODE_UNIT_WIDTH 8
#include <pcre2.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

typedef struct { const uint8_t *data; int64_t len; } Utf8;
typedef struct { uint8_t *data; int64_t len; } Buffer;
typedef struct {
    pcre2_code *code;
    pcre2_match_data *data;
    pcre2_match_context *context;
} Pattern;

static void message(Buffer error, const char *text) {
    if (error.len > 0) snprintf((char *)error.data, (size_t)error.len, "%s", text);
}

static void describe(Buffer error, int code) {
    if (error.len > 0 && pcre2_get_error_message(code, error.data, (size_t)error.len) < 0)
        message(error, "Regular expression error");
}

uint64_t selection_regex_open(Utf8 source, Buffer error) {
    message(error, "");
    if (source.len < 0 || source.len > 8192) {
        message(error, "Regular expression exceeds 8192 bytes");
        return 0;
    }
    pcre2_compile_context *compile = pcre2_compile_context_create(NULL);
    Pattern *pattern = calloc(1, sizeof(*pattern));
    if (!compile || !pattern) goto allocation_failed;
    pcre2_set_parens_nest_limit(compile, 128);
    pcre2_set_newline(compile, PCRE2_NEWLINE_LF);
    int code;
    PCRE2_SIZE offset;
    pattern->code = pcre2_compile(source.len ? source.data : (const uint8_t *)"",
                                 (size_t)source.len,
                                 PCRE2_UTF | PCRE2_UCP | PCRE2_ANCHORED | PCRE2_NEVER_BACKSLASH_C,
                                 &code, &offset, compile);
    if (!pattern->code) {
        describe(error, code);
        goto failed;
    }
    pattern->data = pcre2_match_data_create_from_pattern(pattern->code, NULL);
    pattern->context = pcre2_match_context_create(NULL);
    if (!pattern->data || !pattern->context) goto allocation_failed;
    pcre2_set_match_limit(pattern->context, 1000000);
    pcre2_set_depth_limit(pattern->context, 1000);
    pcre2_set_heap_limit(pattern->context, 8192);
    pcre2_compile_context_free(compile);
    return (uint64_t)(uintptr_t)pattern;

allocation_failed:
    message(error, "Unable to allocate regular expression state");
failed:
    pcre2_compile_context_free(compile);
    if (pattern) {
        pcre2_match_context_free(pattern->context);
        pcre2_match_data_free(pattern->data);
        pcre2_code_free(pattern->code);
        free(pattern);
    }
    return 0;
}

int32_t selection_regex_match(uint64_t handle, Utf8 subject, Buffer error) {
    message(error, "");
    Pattern *pattern = (Pattern *)(uintptr_t)handle;
    if (!pattern || subject.len < 0) {
        message(error, "Invalid regular expression state");
        return -1;
    }
    int result = pcre2_match(pattern->code, subject.len ? subject.data : (const uint8_t *)"",
                             (size_t)subject.len, 0, 0, pattern->data, pattern->context);
    if (result >= 0) return 1;
    if (result == PCRE2_ERROR_NOMATCH) return 0;
    describe(error, result);
    return -1;
}

void selection_regex_close(uint64_t handle) {
    Pattern *pattern = (Pattern *)(uintptr_t)handle;
    if (!pattern) return;
    pcre2_match_context_free(pattern->context);
    pcre2_match_data_free(pattern->data);
    pcre2_code_free(pattern->code);
    free(pattern);
}
