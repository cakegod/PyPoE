# Bundle index bulk decoding

Tested under CPython 3.15.2 on the locally installed PoE 2 index (116,446,613
bytes, SHA-256 `47c172b3aa044ce79409f5b719d57e9048e6f6ae1368f34a3ea6e583a1c94402`).
The index contains 65,055 bundles and 4,325,204 file records.

| Reader | Index load, three runs | Median | Median peak RSS |
| --- | --- | ---: | ---: |
| `struct.iter_unpack` and per-field appends | 7.944, 9.722, 8.117 s | 8.117 s | 416.0 MiB |
| `numpy.frombuffer` and bulk copies into native arrays | 5.585, 4.917, 4.251 s | 4.917 s | 427.1 MiB |

These are local measurements, not a full export benchmark. Each run used a
fresh process. The timer covered `Index()` and `index.read(path)`; peak RSS
was sampled at the end of that interval. After the timer, the check hashed
all records in file order as little-endian `<QIII>` (hash, bundle ID, offset,
size), followed by every thousandth record retrieved through the hash lookup.
All six runs produced the same digest:
`c72b0545861f785959147bb2e145ba30b49676861dd1e43e1af01f225e463b6d`.

The kept version changes how the four columns are populated, not how lookups
work. Columns own their data, so they do not hold the full decompressed index
in memory after loading.
