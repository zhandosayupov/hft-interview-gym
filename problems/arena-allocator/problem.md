# Arena Allocator

## Problem
Each market-data packet needs a handful of short-lived objects. Allocate them from one preallocated block and free them all at once.

## Requirements
1. `Arena(bytes)` reserves `bytes` bytes once. No other operation allocates.
2. `allocate(size, align)` returns memory whose **address** is a multiple of `align`, or `nullptr` if it does not fit. A failed call changes nothing.
3. `align` is a power of two up to 4096. `size == 0` is treated as `size == 1`.
4. Memory from different calls does not overlap.
5. `create<T>(args...)` constructs a `T` in the arena and returns a pointer, or `nullptr` if it does not fit. Only trivially destructible types are accepted, checked at compile time.
6. `reset()` makes the whole arena available again.
7. `used()` returns how many bytes of the block are consumed, padding included. It is 0 after `reset()`.

## Constraints
- `size` may be any `size_t`, including values near its maximum.
- The arena is neither copyable nor movable.
- Single-threaded, C++20.

## Interface
```cpp
#pragma once
#include <cstddef>

class Arena {
public:
    explicit Arena(std::size_t bytes);
    ~Arena();
    Arena(const Arena&) = delete;
    Arena& operator=(const Arena&) = delete;

    void* allocate(std::size_t size, std::size_t align = alignof(std::max_align_t)) noexcept;
    template <typename T, typename... Args>
    T* create(Args&&... args);
    void reset() noexcept;
    std::size_t used() const noexcept;
    std::size_t capacity() const noexcept;
};
```

## Examples
```
Arena a(64);
a.allocate(10, 1)   -> p
a.allocate(1, 1)    -> p + 10
a.allocate(100, 1)  -> nullptr, used() is still 11
a.reset();          // used() == 0
```

## Complexity target
`allocate` and `reset` are O(1).

## Edge cases to consider
- Requests that fit exactly, and one byte more
- Alignment larger than that of the block itself
- Arithmetic overflow
- An arena of zero bytes

## Out of scope
- Freeing single objects
- Growing
