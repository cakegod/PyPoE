// Optional adapter. Goose owns DAT decoding; Arrow owns one batch of builders.
#include <arrow/api.h>
#include <arrow/io/file.h>
#include <parquet/arrow/writer.h>
#include <iostream>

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

    Status flush() {
        if (arrays.front()->length() == 0) return Status::OK();
        ArrayVector columns;
        for (auto& builder : arrays) {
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
                text.remove_prefix(end + 1);
            }
            schema = arrow::schema(fields);
            for (auto& f : fields) {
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
            return static_cast<Int64Builder*>(arrays[0].get())->Append(rows++);
        }
        auto b = arrays.at(column + 1).get();
        if (b->type()->id() == Type::LIST) {
            auto list = static_cast<ListBuilder*>(b);
            if (op == "list") return list->Append();
            b = list->value_builder();
        }
        if (op == "null") return b->AppendNull();
        switch (b->type()->id()) {
            case Type::STRING: return static_cast<StringBuilder*>(b)->Append(text);
            case Type::FLOAT: return static_cast<FloatBuilder*>(b)->Append(number);
            case Type::BOOL: return static_cast<BooleanBuilder*>(b)->Append(bool(value));
            case Type::INT8: return static_cast<Int8Builder*>(b)->Append(value);
            case Type::UINT8: return static_cast<UInt8Builder*>(b)->Append(value);
            case Type::INT16: return static_cast<Int16Builder*>(b)->Append(value);
            case Type::UINT16: return static_cast<UInt16Builder*>(b)->Append(value);
            case Type::INT32: return static_cast<Int32Builder*>(b)->Append(value);
            case Type::UINT32: return static_cast<UInt32Builder*>(b)->Append(value);
            case Type::UINT64: return static_cast<UInt64Builder*>(b)->Append(value);
            default: return Status::Invalid("Unsupported Arrow column");
        }
    }
    std::string filename;
    int64_t column;
};
Writer writer;
}

extern "C" int32_t write_integers(int64_t col, const int64_t *values, const char *valid, int64_t count) {
    try {
        auto b = writer.arrays.at(col + 1).get();
        if (!b->Reserve(count).ok()) return 0;
        auto fill = [&]<class Builder>() {
            auto *dest = static_cast<Builder*>(b);
            for (int64_t i = 0; i < count; ++i) {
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
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 0; }
}

extern "C" int32_t write_arrow(const char* path, const char* op, int64_t column,
                               const char* data, int64_t size, int64_t value, double number) {
    try {
        if (path) writer.filename = path;
        writer.column = column;
        auto status = writer.event(op, {data, size_t(size)}, value, number);
        if (status.ok()) return 1;
        std::cerr << status.ToString() << '\n';
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; }
    return 0;
}
