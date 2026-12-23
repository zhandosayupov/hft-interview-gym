# Fixed-Capacity Vector

## Problem
On the hot path you may not touch the heap. Implement a vector whose elements live inside the object itself.

## Requirements
1. `StaticVector<T, N>` holds up to `N` elements in inline storage. Unused capacity contains no live `T` objects.
2. `try_push_back(value)` returns `false` and leaves the container unchanged when it is full.
3. `try_emplace_back(args...)` constructs in place and returns a pointer to the new element, or `nullptr` when full.
4. `pop_back()` destroys the last element. The container is not empty when it is called.
5. Copy and move work element by element. After a move the source is **empty**.
6. If copying an element throws during copy construction, elements constructed so far are destroyed.
7. `operator[]`, `data`, `size`, `capacity`, `empty`, `full`, `begin`, `end` and `clear` behave like in `std::vector`.

## Constraints
- `T` may be move-only, may lack a default constructor and may be over-aligned.
- `1 <= N <= 65536`. No heap allocation by the container.
- C++20 or later, single-threaded.

## Interface
```cpp
#pragma once
#include <cstddef>
#include <utility>

template <typename T, std::size_t N>
class StaticVector {
public:
    StaticVector() noexcept;
    ~StaticVector();
    StaticVector(const StaticVector& other);
    StaticVector(StaticVector&& other) noexcept;
    StaticVector& operator=(const StaticVector& other);
    StaticVector& operator=(StaticVector&& other) noexcept;

    bool try_push_back(const T& value);
    bool try_push_back(T&& value);
    template <typename... Args>
    T* try_emplace_back(Args&&... args);
    void pop_back() noexcept;
    void clear() noexcept;

    T& operator[](std::size_t i) noexcept;
    const T& operator[](std::size_t i) const noexcept;
    T* data() noexcept;
    const T* data() const noexcept;
    T* begin() noexcept;
    T* end() noexcept;
    const T* begin() const noexcept;
    const T* end() const noexcept;
    std::size_t size() const noexcept;
    static constexpr std::size_t capacity() noexcept;
    bool empty() const noexcept;
    bool full() const noexcept;
};
```

## Examples
```
StaticVector<std::string, 2> v;
v.try_push_back("a")      -> true
v.try_emplace_back(3,'b') -> pointer to "bbb"
v.try_push_back("c")      -> false, size() == 2
```

## Complexity target
Push, pop and access are O(1). Copy, move, clear and destruction are O(size), not O(N).

## Edge cases to consider
- Full and empty containers
- Element lifetimes on every path
- Self-assignment
- Assigning between containers of different sizes
- Throwing copy constructors

## Out of scope
- `insert`, `erase` and iterator classes
- `constexpr` support
