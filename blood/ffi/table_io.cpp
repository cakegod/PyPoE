// Blood table export C ABI. Default build: POSIX staging plus a dlopen bridge
// to the Arrow plugin. Build with -DPYPOE_ARROW_WRITER for that plugin only.
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <string>
#include <string_view>
#include <sys/stat.h>
#include <unistd.h>

#ifdef PYPOE_ARROW_WRITER
#include <arrow/api.h>
#include <arrow/io/file.h>
#include <parquet/arrow/writer.h>
#else
#include <dlfcn.h>
#endif

namespace fs = std::filesystem;

#ifndef PYPOE_PARQUET_PLUGIN
#define PYPOE_PARQUET_PLUGIN "pypoe_parquet.so"
#endif

static std::string text(const uint8_t *p, size_t n) {
    return p && n ? std::string(reinterpret_cast<const char *>(p), n) : std::string();
}

#ifndef PYPOE_ARROW_WRITER
namespace {
struct Stage {
    fs::path dir, destination;
    FILE *stream = nullptr;
    bool printing = false, active = false;
} stage;

void cleanup() {
    if (stage.stream) std::fclose(stage.stream);
    stage.stream = nullptr;
    if (stage.active) {
        std::error_code ec;
        fs::remove_all(stage.dir, ec);
    }
    stage.active = false;
}
} // namespace

extern "C" int32_t pypoe_tables_shadow(const uint8_t *target, size_t target_len,
                                         const uint8_t *source, size_t source_len,
                                         int32_t directory) {
    std::error_code ec;
    auto t = fs::weakly_canonical(fs::absolute(text(target, target_len), ec), ec);
    if (ec) return 1;
    auto s = fs::weakly_canonical(fs::absolute(text(source, source_len), ec), ec);
    if (ec) return 1;
    auto [a, b] = std::mismatch(t.begin(), t.end(), s.begin(), s.end());
    return b == s.end() || (!directory && a == t.end());
}

extern "C" int32_t pypoe_tables_begin(const uint8_t *target, size_t target_len, int32_t directory) {
    cleanup();
    stage.destination = text(target, target_len);
    stage.printing = !directory && stage.destination == "-";
    auto parent = stage.printing ? fs::path(".") : stage.destination.parent_path();
    std::error_code ec;
    if (!parent.empty()) fs::create_directories(parent, ec);
    if (ec) return 0;
    auto name = (parent / ".pypoe-XXXXXX").string();
    if (!mkdtemp(name.data())) return 0;
    stage.dir = name;
    stage.active = true;
    std::atexit(cleanup);
    if (!directory) stage.stream = std::fopen((stage.dir / "tables.json").c_str(), "w+b");
    if (stage.printing && stage.stream) {
        std::error_code remove_error;
        fs::remove(stage.dir / "tables.json", remove_error);
        if (remove_error || !fs::remove(stage.dir, remove_error)) return 0;
        stage.active = false;
    }
    return directory || stage.stream;
}

extern "C" int32_t pypoe_tables_emit(const uint8_t *part, size_t len) {
    if (!stage.stream) return 0;
    return std::fwrite(part, 1, len, stage.stream) == len;
}

extern "C" int32_t pypoe_tables_finish() {
    if (stage.printing) {
        if (!stage.stream || std::fflush(stage.stream) || std::fflush(stdout)) return 0;
        std::rewind(stage.stream);
        char buffer[65536];
        while (size_t n = std::fread(buffer, 1, sizeof buffer, stage.stream)) {
            if (std::fwrite(buffer, 1, n, stdout) != n) return 0;
        }
        if (std::ferror(stage.stream) || std::fflush(stdout)) return 0;
        std::fclose(stage.stream); stage.stream = nullptr;
        std::error_code ec;
        fs::remove_all(stage.dir, ec);
        stage = {};
        return 1;
    }
    if (!stage.active) return 1;
    fs::path from = stage.dir;
    if (stage.stream) {
        int status = std::fclose(stage.stream);
        stage.stream = nullptr;
        if (status) return 0;
        from /= "tables.json";
    }
    std::error_code ec;
    if (fs::exists(stage.destination, ec)) return 0;
    fs::rename(from, stage.destination, ec);
    if (ec) return 0;
    if (from == stage.dir) stage.active = false;
    return 1;
}

extern "C" int64_t pypoe_tables_staging_path(uint8_t *out, size_t cap) {
    if (!stage.active) return 0;
    auto value = stage.dir.string();
    if (value.size() > cap) return 0;
    if (!value.empty()) std::memcpy(out, value.data(), value.size());
    return static_cast<int64_t>(value.size());
}

namespace {
using PluginOpen = int32_t(*)(const uint8_t *, size_t, const uint8_t *, size_t, int64_t);
using PluginEvent = int32_t(*)(const uint8_t *, size_t, int64_t, const uint8_t *, size_t, int64_t, double);
using PluginIntegers = int32_t(*)(int64_t, const int64_t *, size_t, const uint8_t *, size_t);
struct Plugin {
    void *handle = nullptr;
    PluginOpen open = nullptr;
    PluginEvent event = nullptr;
    PluginIntegers integers = nullptr;
};
Plugin &plugin() {
    static Plugin p;
    if (!p.handle) {
        const char *env = std::getenv("PYPOE_PARQUET_PLUGIN");
        if (env && *env) p.handle = dlopen(env, RTLD_NOW | RTLD_LOCAL);
        if (!p.handle) {
            const char *candidates[] = {
                "ffi/lib/pypoe_parquet.so",
                "blood/ffi/lib/pypoe_parquet.so",
                PYPOE_PARQUET_PLUGIN,
                "pypoe_parquet.so",
            };
            for (const char *candidate : candidates) {
                p.handle = dlopen(candidate, RTLD_NOW | RTLD_LOCAL);
                if (p.handle) break;
            }
        }
        if (p.handle) {
            p.open = reinterpret_cast<PluginOpen>(dlsym(p.handle, "pypoe_plugin_open"));
            p.event = reinterpret_cast<PluginEvent>(dlsym(p.handle, "pypoe_plugin_event"));
            p.integers = reinterpret_cast<PluginIntegers>(dlsym(p.handle, "pypoe_plugin_integers"));
        }
    }
    return p;
}
} // namespace

extern "C" int32_t pypoe_parquet_open(const uint8_t *name, size_t len,
                                       const uint8_t *schema, size_t schema_len, int64_t word) {
    if (!stage.active || !stage.dir.string().size()) return 0;
    auto full = (stage.dir / text(name, len)).string();
    auto &p = plugin();
    if (!p.open) return -1;
    return p.open(reinterpret_cast<const uint8_t *>(full.data()), full.size(), schema, schema_len, word);
}

extern "C" int32_t pypoe_parquet_event(const uint8_t *op, size_t op_len, int64_t column,
                                       const uint8_t *data, size_t data_len,
                                       int64_t value, double number) {
    auto &p = plugin();
    if (!p.event) return -1;
    return p.event(op, op_len, column, data, data_len, value, number);
}

extern "C" int32_t pypoe_parquet_integers(int64_t column, const int64_t *values, size_t values_len,
                                          const uint8_t *valid, size_t valid_len) {
    auto &p = plugin();
    if (!p.integers) return -1;
    return p.integers(column, values, values_len, valid, valid_len);
}
#else
namespace {
using namespace arrow;
std::shared_ptr<DataType> type_for(std::string_view kind, int word) {
    if (kind.starts_with("ref|list|")) return list(type_for(kind.substr(9), word));
    if (kind == "ref|string") return utf8();
    if (kind.starts_with("ref|")) return word == 8 ? uint64() : uint32();
    if (kind == "bool") return boolean();
    if (kind == "float") return float32();
    if (kind == "byte") return int8();
    if (kind == "ubyte") return uint8();
    if (kind == "short") return int16();
    if (kind == "ushort") return uint16();
    if (kind == "int") return int32();
    if (kind == "uint") return uint32();
    throw std::invalid_argument("Unsupported DAT field");
}

struct Writer {
    std::shared_ptr<Schema> schema;
    std::vector<std::unique_ptr<ArrayBuilder>> arrays;
    std::unique_ptr<parquet::arrow::FileWriter> file;
    int64_t rows = 0;
    int64_t column = 0;
    std::string filename;

    Status flush() {
        if (arrays.front()->length() == 0) return Status::OK();
        ArrayVector columns;
        for (auto &builder : arrays) {
            ARROW_ASSIGN_OR_RAISE(auto values, builder->Finish());
            columns.push_back(values);
        }
        auto count = columns.front()->length();
        auto batch = RecordBatch::Make(schema, count, std::move(columns));
        ARROW_RETURN_NOT_OK(batch->Validate());
        return file->WriteRecordBatch(*batch);
    }

    Status event(std::string_view op, std::string_view text, int64_t value, double number) {
        if (op == "open") {
            rows = 0;
            arrays.clear();
            FieldVector fields{field("_rowid", int64(), false)};
            while (!text.empty()) {
                auto end = text.find('\n');
                auto line = text.substr(0, end);
                auto sep = line.find(':');
                fields.push_back(field(std::string(line.substr(0, sep)), type_for(line.substr(sep + 1), value)));
                if (end == std::string_view::npos) break;
                text.remove_prefix(end + 1);
            }
            schema = arrow::schema(fields);
            for (auto &f : fields) {
                ARROW_ASSIGN_OR_RAISE(auto builder, MakeBuilder(f->type()));
                arrays.push_back(std::move(builder));
            }
            ARROW_ASSIGN_OR_RAISE(auto sink, io::FileOutputStream::Open(filename));
            auto props = parquet::WriterProperties::Builder().compression(Compression::ZSTD)->max_row_group_length(16384)->build();
            ARROW_ASSIGN_OR_RAISE(file, parquet::arrow::FileWriter::Open(*schema, default_memory_pool(), sink, props));
            return Status::OK();
        }
        if (op == "close") {
            ARROW_RETURN_NOT_OK(flush());
            ARROW_RETURN_NOT_OK(file->Close());
            file.reset();
            return Status::OK();
        }
        if (op == "row") {
            if (arrays[0]->length() == 16384) { ARROW_RETURN_NOT_OK(flush()); }
            return static_cast<Int64Builder *>(arrays[0].get())->Append(rows++);
        }
        auto b = arrays.at(column + 1).get();
        if (b->type()->id() == Type::LIST) {
            auto list = static_cast<ListBuilder *>(b);
            if (op == "list") return list->Append();
            b = list->value_builder();
        }
        if (op == "null") return b->AppendNull();
        switch (b->type()->id()) {
            case Type::STRING: return static_cast<StringBuilder *>(b)->Append(text);
            case Type::FLOAT: return static_cast<FloatBuilder *>(b)->Append(number);
            case Type::BOOL: return static_cast<BooleanBuilder *>(b)->Append(bool(value));
            case Type::INT8: return static_cast<Int8Builder *>(b)->Append(value);
            case Type::UINT8: return static_cast<UInt8Builder *>(b)->Append(value);
            case Type::INT16: return static_cast<Int16Builder *>(b)->Append(value);
            case Type::UINT16: return static_cast<UInt16Builder *>(b)->Append(value);
            case Type::INT32: return static_cast<Int32Builder *>(b)->Append(value);
            case Type::UINT32: return static_cast<UInt32Builder *>(b)->Append(value);
            case Type::UINT64: return static_cast<UInt64Builder *>(b)->Append(value);
            default: return Status::Invalid("Unsupported Arrow column");
        }
    }
};
Writer writer;
} // namespace

extern "C" int32_t pypoe_plugin_open(const uint8_t *name, size_t len,
                                      const uint8_t *schema, size_t schema_len, int64_t word) {
    try {
        writer.filename = text(name, len);
        writer.column = -1;
        auto status = writer.event("open", text(schema, schema_len), word, 0.0);
        if (status.ok()) return 1;
        std::fprintf(stderr, "%s\n", status.ToString().c_str());
    } catch (const std::exception &e) { std::fprintf(stderr, "%s\n", e.what()); }
    return 0;
}

extern "C" int32_t pypoe_plugin_event(const uint8_t *op, size_t op_len, int64_t column,
                                      const uint8_t *data, size_t data_len,
                                      int64_t value, double number) {
    try {
        writer.column = column;
        auto status = writer.event(text(op, op_len), text(data, data_len), value, number);
        if (status.ok()) return 1;
        std::fprintf(stderr, "%s\n", status.ToString().c_str());
    } catch (const std::exception &e) { std::fprintf(stderr, "%s\n", e.what()); }
    return 0;
}

extern "C" int32_t pypoe_plugin_integers(int64_t column, const int64_t *values, size_t values_len,
                                         const uint8_t *valid, size_t valid_len) {
    if (!values || values_len != valid_len) return 0;
    try {
        auto b = writer.arrays.at(column + 1).get();
        if (!b->Reserve(values_len).ok()) return 0;
        auto fill = [&]<class Builder>() -> int32_t {
            auto *dest = static_cast<Builder *>(b);
            for (size_t i = 0; i < values_len; ++i) {
                if (!valid[i]) dest->UnsafeAppendNull();
                else if constexpr (std::is_same_v<Builder, BooleanBuilder>) dest->UnsafeAppend(bool(values[i]));
                else dest->UnsafeAppend(values[i]);
            }
            return 1;
        };
        switch (b->type()->id()) {
            case Type::BOOL: return fill.operator()<BooleanBuilder>();
            case Type::INT8: return fill.operator()<Int8Builder>();
            case Type::UINT8: return fill.operator()<UInt8Builder>();
            case Type::INT16: return fill.operator()<Int16Builder>();
            case Type::UINT16: return fill.operator()<UInt16Builder>();
            case Type::INT32: return fill.operator()<Int32Builder>();
            case Type::UINT32: return fill.operator()<UInt32Builder>();
            case Type::UINT64: return fill.operator()<UInt64Builder>();
            default: return 0;
        }
    } catch (const std::exception &e) { std::fprintf(stderr, "%s\n", e.what()); return 0; }
}
#endif
