// Linux adapter: serve one immutable, self-contained Goose report on loopback.
#include <arpa/inet.h>
#include <event2/buffer.h>
#include <event2/event.h>
#include <event2/http.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

typedef struct { const char *data; int64_t len; } Bytes;
typedef struct { Bytes page; char host[32]; } Report;

int32_t browser_desktop(void) {
    return (getenv("DISPLAY") || getenv("WAYLAND_DISPLAY")) &&
           (isatty(STDOUT_FILENO) || !getenv("TERM"));
}

static void serve(struct evhttp_request *req, void *arg) {
    Report *report = arg;
    const char *host = evhttp_find_header(evhttp_request_get_input_headers(req), "Host");
    if (!host || strcmp(host, report->host) || strcmp(evhttp_request_get_uri(req), "/")) {
        evhttp_send_error(req, 404, NULL);
        return;
    }
    struct evkeyvalq *headers = evhttp_request_get_output_headers(req);
    evhttp_add_header(headers, "Content-Type", "text/html; charset=utf-8");
    evhttp_add_header(headers, "Cache-Control", "no-store");
    evhttp_add_header(headers, "X-Content-Type-Options", "nosniff");
    evhttp_add_header(headers, "Content-Security-Policy", "frame-ancestors 'none'");
    struct evbuffer *out = evhttp_request_get_output_buffer(req);
    if (evbuffer_add_reference(out, report->page.data, report->page.len, NULL, NULL)) {
        evhttp_send_error(req, 500, NULL);
        return;
    }
    evhttp_send_reply(req, 200, "OK", out);
}

int32_t browser_serve(Bytes page, int32_t launch) {
    struct event_base *base = event_base_new();
    if (!base) return -1;
    struct evhttp *http = evhttp_new(base);
    int result = -1;
    if (!http) goto done;
    evhttp_set_timeout(http, 10);
    evhttp_set_max_headers_size(http, 16384);
    evhttp_set_max_body_size(http, 0);
    evhttp_set_allowed_methods(http, EVHTTP_REQ_GET);
    struct evhttp_bound_socket *bound = evhttp_bind_socket_with_handle(http, "127.0.0.1", 0);
    if (!bound) goto done;
    struct sockaddr_in addr;
    socklen_t len = sizeof addr;
    if (getsockname(evhttp_bound_socket_get_fd(bound), (struct sockaddr *)&addr, &len)) goto done;
    Report report = {.page = page};
    snprintf(report.host, sizeof report.host, "127.0.0.1:%u", ntohs(addr.sin_port));
    evhttp_set_gencb(http, serve, &report);
    char url[48];
    snprintf(url, sizeof url, "http://%s/", report.host);
    fprintf(stderr, "Open %s in your browser. Press Ctrl+C to stop.\n", url);
    if (launch) {
        signal(SIGCHLD, SIG_IGN);
        if (fork() == 0) {
            signal(SIGCHLD, SIG_DFL);
            execlp("xdg-open", "xdg-open", url, (char *)NULL);
            _exit(1);
        }
    }
    signal(SIGPIPE, SIG_IGN);
    result = event_base_dispatch(base);
done:
    if (http) evhttp_free(http);
    event_base_free(base);
    return result;
}
