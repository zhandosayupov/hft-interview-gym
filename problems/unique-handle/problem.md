# Owning Handle Wrapper

## Problem
C APIs return raw handles: file descriptors, sockets, epoll instances. Write a small RAII class that owns one handle and closes it exactly once.

## Requirements
`Traits` describes the handle:
```cpp
struct FdTraits {
    using Type = int;
    static Type invalid() noexcept;       // the "no handle" value, e.g. -1
    static void close(Type h) noexcept;   // releases a valid handle
};
```
1. A default-constructed `UniqueHandle` owns nothing. The one-argument constructor takes ownership and is explicit.
2. The destructor closes the owned handle. `Traits::close` is never called with the invalid value.
3. The class is move-only. A moved-from object owns nothing. Moves do not throw.
4. `get()` returns the handle. `release()` gives up ownership without closing and returns the handle.
5. `reset(h)` closes the current handle, if any, and takes ownership of `h`. `reset(get())` keeps the handle open.
6. `explicit operator bool` tells whether a handle is owned. `swap(other)` exchanges the handles without closing anything.

## Constraints
- `sizeof(UniqueHandle<Traits>) == sizeof(Traits::Type)`.
- `Traits::Type` is trivially copyable and equality comparable.
- C++20 or later, single-threaded.

## Interface
```cpp
#pragma once

template <typename Traits>
class UniqueHandle {
public:
    using Type = typename Traits::Type;

    UniqueHandle() noexcept;
    explicit UniqueHandle(Type h) noexcept;
    ~UniqueHandle();
    UniqueHandle(UniqueHandle&& other) noexcept;
    UniqueHandle& operator=(UniqueHandle&& other) noexcept;

    Type get() const noexcept;
    Type release() noexcept;
    void reset(Type h = Traits::invalid()) noexcept;
    void swap(UniqueHandle& other) noexcept;
    explicit operator bool() const noexcept;
};
```

## Examples
```
UniqueHandle<FdTraits> a(open(...));
UniqueHandle<FdTraits> b = std::move(a);   // a owns nothing now
b.reset();                                 // closes the descriptor once
```

## Complexity target
Every operation is O(1) and does not allocate.

## Edge cases to consider
- Handles equal to the invalid value
- Assigning to an object that already owns a handle
- Self-move and resetting to the same handle
- Use after move

## Out of scope
- Shared ownership
- Reporting errors from `close`
