# TCP Frame Parser

## Problem
TCP delivers a byte stream, not messages. A session protocol sends frames: a 4-byte **big-endian** unsigned length, followed by that many payload bytes. Rebuild the frames from chunks of any size.

## Requirements
1. `feed(data, on_frame)` consumes a chunk and calls `on_frame(payload)` once per completed frame, in order. The payload is a `std::span<const std::byte>` that is valid only during the call.
2. A chunk may hold part of a header, part of a payload, or many frames.
3. A frame of length 0 is valid and is delivered with an empty payload.
4. If a header announces more than `max_frame` bytes, the stream is broken: `feed` returns `false`, delivers nothing more, and keeps returning `false` until `reset()`. Frames completed earlier in the same chunk are still delivered.
5. Otherwise `feed` returns `true`. `reset()` forgets all buffered data and the error.

## Constraints
- `max_frame` is up to 16 MiB. The peer is **not trusted**: a header alone must not make you allocate more than `max_frame` bytes.
- `on_frame` does not call back into the parser.
- Single-threaded.

## Interface
```cpp
#pragma once
#include <cstddef>
#include <span>

class FrameParser {
public:
    explicit FrameParser(std::size_t max_frame);
    template <typename F>
    bool feed(std::span<const std::byte> data, F&& on_frame);
    void reset();
};
```

## Examples
```
feed(00 00 00 02 'h')            -> true, no frame yet
feed('i' 00 00 00 00)            -> true, frames: "hi", ""
feed(ff ff ff ff) with max 1024  -> false
```

## Complexity target
Amortised O(bytes fed). Feeding a frame byte by byte must not be quadratic.

## Edge cases to consider
- A header split across chunks
- Several frames in one chunk
- A frame of exactly `max_frame` bytes
- Empty chunks
- Behaviour after an error

## Out of scope
- Socket calls
- Checksums and heartbeats
