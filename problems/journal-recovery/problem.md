# Crash-Safe Journal

## Problem
A gateway writes every order to an append-only journal. After a crash the tail may be half written or damaged. Recover everything that is intact.

## Requirements
A record is:

| Bytes | Content |
|---|---|
| 4 | payload length, **little-endian** `uint32_t` |
| 4 | CRC-32 of the payload, **little-endian** `uint32_t` |
| length | payload |

1. `crc32(data)` is the common CRC-32: reflected polynomial `0xEDB88320`, initial value `0xFFFFFFFF`, final XOR `0xFFFFFFFF`. Check value: `crc32("123456789") == 0xCBF43926`.
2. `append(log, payload)` adds one record at the end of `log`.
3. `recover(log)` reads records from the start. It stops at the first record that is incomplete or whose checksum is wrong, and **does not** try to continue after it.
4. The result holds the payloads as views into `log`, and `valid_bytes`: the length of the intact prefix, so the caller can truncate the file.

## Constraints
- `log` can be any bytes at all. Never read outside it, whatever the length fields say.
- Payloads are smaller than 4 GiB and may be empty.
- Little-endian on disk, on any host. Views point into `log`; do not copy payloads.

## Interface
```cpp
#pragma once
#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

struct Recovered {
    std::vector<std::span<const std::byte>> records;
    std::size_t valid_bytes;
};

std::uint32_t crc32(std::span<const std::byte> data);
void append(std::vector<std::byte>& log, std::span<const std::byte> payload);
Recovered recover(std::span<const std::byte> log);
```
If you define the functions in the header, mark them `inline`.

## Examples
```
append(log, "AB")     // 02 00 00 00 | crc | 41 42
recover(log)          -> 1 record, valid_bytes == 10
recover(first 9 bytes)-> 0 records, valid_bytes == 0
```

## Complexity target
`recover` is O(log size), one pass. `append` is O(payload).

## Edge cases to consider
- An empty log
- A cut in the header or in the payload
- Length fields full of garbage
- Empty payloads
- A damaged record in the middle

## Out of scope
- File I/O and `fsync`
- Resynchronising after damage
