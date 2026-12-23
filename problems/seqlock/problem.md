# Sequence Lock for a Quote

## Problem
One thread updates the latest quote. Many threads read it. The writer must never wait for readers, and readers must never see a half-written quote.

## Requirements
1. `SeqLock<T>` holds one value of a trivially copyable type `T`. It starts value-initialised.
2. `store(value)` is called by a single writer thread. It never waits for readers.
3. `load()` returns a value that some `store` wrote completely, or the initial value. It may retry.
4. `try_load(out)` makes one attempt. It returns `false` and leaves `out` unchanged if a write interfered.
5. A thread never sees values going backwards: later loads return the same or a newer value.

## Constraints
- C++20, x86-64. **No data race in the sense of the C++ memory model**: the code must be clean under ThreadSanitizer.
- `sizeof(T)` is from 1 to 256 bytes and not necessarily a multiple of 8.
- No mutex, syscall or allocation.

## Interface
```cpp
#pragma once
#include <type_traits>

template <typename T>
    requires std::is_trivially_copyable_v<T> && std::is_default_constructible_v<T>
class SeqLock {
public:
    SeqLock() noexcept;
    SeqLock(const SeqLock&) = delete;
    SeqLock& operator=(const SeqLock&) = delete;

    void store(const T& value) noexcept;     // single writer
    T load() const noexcept;                 // any thread
    bool try_load(T& out) const noexcept;    // any thread
};
```

## Examples
```
SeqLock<Quote> q;
q.load()                  -> Quote{}
q.store({100, 101, 7});
q.load()                  -> {100, 101, 7}
```

## Complexity target
`store` is wait-free. An undisturbed `load` costs O(sizeof(T)) and performs no writes to shared memory.

## Edge cases to consider
- Torn reads when the writer runs during a read
- Types smaller than a machine word, or with odd sizes
- Reordering by the compiler and by the CPU, in both threads

## Out of scope
- Several writers
- Types that are not trivially copyable
