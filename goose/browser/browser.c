#define _GNU_SOURCE
#include <errno.h>
#include <sys/mman.h>
#include <sys/wait.h>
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
typedef struct { Bytes page; char host[32]; struct event_base *base; } Report;

int32_t browser_desktop(void) {
    return (getenv("DISPLAY") || getenv("WAYLAND_DISPLAY")) &&
           (isatty(STDOUT_FILENO) || !getenv("TERM"));
}

// Isolate CLI failures and free the previous catalogue between requests.
// A single workspace serializes jobs so downloads cannot run concurrently.
static int workspace_reply(struct evbuffer *out, const char *action) {
    int fd = memfd_create("workspace", MFD_CLOEXEC);
    if (fd < 0) return 0;
    pid_t pid = fork();
    if (!pid) {
        if (dup2(fd, STDOUT_FILENO) < 0) _exit(1);
        execl("/proc/self/exe", "pypoe", "web-worker", action, (char *)NULL);
        _exit(1);
    }
    int status;
    pid_t done = -1;
    if (pid > 0) {
        do { done = waitpid(pid, &status, 0); } while (done < 0 && errno == EINTR);
    }
    off_t size = lseek(fd, 0, SEEK_END);
    if (done > 0 && WIFEXITED(status) && !WEXITSTATUS(status) && size > 0 &&
        !evbuffer_add_file(out, fd, 0, size)) return 1;
    close(fd);
    return 0;
}

static void serve(struct evhttp_request *req, void *arg) {
    Report *report = arg;
    const char *host = evhttp_find_header(evhttp_request_get_input_headers(req), "Host");
    const char *uri = evhttp_request_get_uri(req);
    int post = evhttp_request_get_command(req) == EVHTTP_REQ_POST;
    if (!host || strcmp(host, report->host) || (post ? strncmp(uri, "/data/", 6) : strcmp(uri, "/"))) {
        evhttp_send_error(req, 404, NULL);
        return;
    }
    struct evkeyvalq *headers = evhttp_request_get_output_headers(req);
    evhttp_add_header(headers, "Content-Type", post ? "application/json" : "text/html; charset=utf-8");
    evhttp_add_header(headers, "Cache-Control", "no-store");
    evhttp_add_header(headers, "X-Content-Type-Options", "nosniff");
    evhttp_add_header(headers, "Content-Security-Policy", "frame-ancestors 'none'");
    struct evbuffer *out = evhttp_request_get_output_buffer(req);
    if (post) {
        struct evkeyvalq *input = evhttp_request_get_input_headers(req);
        const char *origin = evhttp_find_header(input, "Origin");
        const char *marker = evhttp_find_header(input, "X-PyPoE");
        if (!origin || strncmp(origin, "http://", 7) || strcmp(origin + 7, host) ||
            !marker || strcmp(marker, "workspace") || strlen(uri) > 340) {
            evhttp_send_error(req, 403, NULL);
            return;
        }
        int success = workspace_reply(out, uri + 6);
        // A job can take longer than the HTTP timeout. Start the response
        // write deadline now, not at the beginning of the event loop tick.
        event_base_update_cache_time(report->base);
        if (!success) {
            evhttp_send_error(req, 422, NULL);
            return;
        }
    } else if (evbuffer_add_reference(out, report->page.data, report->page.len, NULL, NULL)) {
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
    evhttp_set_allowed_methods(http, EVHTTP_REQ_GET | EVHTTP_REQ_POST);
    struct evhttp_bound_socket *bound = evhttp_bind_socket_with_handle(http, "127.0.0.1", 0);
    if (!bound) goto done;
    struct sockaddr_in addr;
    socklen_t len = sizeof addr;
    if (getsockname(evhttp_bound_socket_get_fd(bound), (struct sockaddr *)&addr, &len)) goto done;
    Report report = {.page = page, .base = base};
    snprintf(report.host, sizeof report.host, "127.0.0.1:%u", ntohs(addr.sin_port));
    evhttp_set_gencb(http, serve, &report);
    char url[48];
    snprintf(url, sizeof url, "http://%s/", report.host);
    fprintf(stderr, "Open %s in your browser. Press Ctrl+C to stop.\n", url);
    if (launch) {
        if (fork() == 0) {
            if (fork() != 0) _exit(0);
            execlp("xdg-open", "xdg-open", url, (char *)NULL);
            _exit(1);
        }
        wait(NULL);
    }
    signal(SIGPIPE, SIG_IGN);
    result = event_base_dispatch(base);
done:
    if (http) evhttp_free(http);
    event_base_free(base);
    return result;
}
