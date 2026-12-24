// POSIX staging for the one export transaction owned by this CLI process.
#include <cerrno>
#include <charconv>
#include <sys/sendfile.h>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <unistd.h>
#include <fcntl.h>

namespace fs = std::filesystem;
struct Bytes { char *data; int64_t len; };
static fs::path stage, destination;
static FILE *stream;
static bool printing;

extern "C" int32_t shadow(Bytes target, Bytes source, int32_t directory) {
    std::error_code ec;
    auto t = fs::weakly_canonical(fs::absolute(target.data, ec), ec);
    if (ec) return 1;
    auto s = fs::weakly_canonical(fs::absolute(source.data, ec), ec);
    if (ec) return 1;
    auto [a, b] = std::mismatch(t.begin(), t.end(), s.begin(), s.end());
    return b == s.end() || (!directory && a == t.end());
}

extern "C" void cleanup_tables() {
    if (stream) std::fclose(stream);
    stream = nullptr;
    std::error_code ec;
    if (!stage.empty()) fs::remove_all(stage, ec);
    stage.clear();
}

extern "C" int32_t begin_tables(Bytes target, int32_t directory) {
    std::error_code ec;
    destination = target.data;
    printing = !directory && destination == "-";
    // Stay on the working disk rather than using the system temp directory.
    auto parent = printing ? fs::path(".") : destination.parent_path();
    if (!parent.empty()) fs::create_directories(parent, ec);
    if (ec) return 0;
    auto name = (parent / ".pypoe-XXXXXX").string();
    if (!mkdtemp(name.data())) return 0;
    stage = name;
    std::atexit(cleanup_tables);
    if (!directory) stream = std::fopen((stage/"tables.json").c_str(), "w+b");
    if (printing && stream) {
        fs::remove(stage/"tables.json", ec);
        if (ec || !fs::remove(stage, ec)) return 0;
        stage.clear();
    }
    return directory || stream;
}

extern "C" int32_t emit(Bytes part) {
    return std::fwrite(part.data, 1, part.len, stream) == size_t(part.len);
}

extern "C" int32_t finish_tables() {
    if (printing) {
        if (std::fflush(stream) || std::fflush(stdout)) return 0;
        // Publish only after validation. Let the kernel transfer staged bytes
        // directly, resuming at the first unsent byte for unsupported outputs
        // (notably append-mode redirection).
        off_t sent = 0;
        for (;;) {
            ssize_t n = sendfile(fileno(stdout), fileno(stream), &sent, 1 << 30);
            if (n > 0) continue;
            if (n == 0) return 1;
            if (errno == EINTR) continue;
            if (errno != EINVAL && errno != ENOSYS && errno != EOPNOTSUPP && errno != EXDEV) return 0;
            break;
        }
        if (fseeko(stream, sent, SEEK_SET)) return 0;
        char buffer[65536];
        while (size_t n = std::fread(buffer, 1, sizeof buffer, stream)) {
            if (std::fwrite(buffer, 1, n, stdout) != n) return 0;
        }
        return !std::ferror(stream) && !std::fflush(stdout);
    }
    auto from = stage;
    if (stream) {
        int status = std::fclose(stream);
        stream = nullptr;
        if (status) return 0;
        from /= "tables.json";
    }
    if (renameat2(AT_FDCWD, from.c_str(), AT_FDCWD, destination.c_str(), RENAME_NOREPLACE)) return 0;
    if (from == stage) stage.clear();
    return 1;
}

// Python serializes DAT floats as doubles with the shortest round-trip digits.
extern "C" int64_t decimal(double value, Bytes out) {
    double magnitude = std::abs(value);
    auto style = (magnitude >= 1e16 || (magnitude > 0 && magnitude < 1e-4))
        ? std::chars_format::scientific : std::chars_format::fixed;
    auto result = std::to_chars(out.data, out.data + out.len, value, style);
    return result.ec == std::errc{} ? result.ptr - out.data : 0;
}

#include <dlfcn.h>
static void *parquet_plugin() {
    static auto plugin = dlopen("$ORIGIN/pypoe-parquet.so", RTLD_NOW | RTLD_LOCAL);
    return plugin;
}
struct Integers { const int64_t *data; int64_t len; };
extern "C" int32_t arrow_integers(int64_t column, Integers values, Bytes valid) {
    using Write = int32_t(*)(int64_t, const int64_t*, const char*, int64_t);
    static auto write = reinterpret_cast<Write>(dlsym(parquet_plugin(), "write_integers"));
    return write && values.len == valid.len && write(column, values.data, valid.data, valid.len);
}
extern "C" int32_t arrow_event(Bytes op, int64_t column, Bytes text, int64_t value, double number) {
    using Write = int32_t(*)(const char*, const char*, int64_t, const char*, int64_t, int64_t, double);
    static auto plugin = parquet_plugin();
    static auto write = plugin ? reinterpret_cast<Write>(dlsym(plugin, "write_arrow")) : nullptr;
    if (!write) return -1;
    if (column == -1) {
        auto path = stage / std::string(op.data, op.len);
        return write(path.c_str(), "open", column, text.data, text.len, value, number);
    }
    return write(nullptr, std::string(op.data, op.len).c_str(), column, text.data, text.len, value, number);
}

extern "C" int32_t staging_path(Bytes out) {
    if (stage.empty() || stage.native().size() > size_t(out.len)) return 0;
    return stage.native().copy(out.data, out.len);
}
