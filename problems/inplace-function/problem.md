# Callback Without Heap Allocation

## Problem
Event loops store callbacks. `std::function` may allocate, which is not acceptable on the hot path. Write a move-only callable wrapper that keeps the callable inside itself.

## Requirements
1. `InplaceFunction<R(Args...), Capacity>` stores any callable whose size is at most `Capacity` bytes and whose alignment is at most `alignof(std::max_align_t)`. A callable that does not fit is a **compile error**, never an allocation.
2. A default-constructed wrapper is empty. Calling an empty wrapper throws `std::bad_function_call`.
3. The wrapper is move-only and accepts move-only callables. After a move the source is empty.
4. Arguments are perfectly forwarded: move-only arguments and references work.
5. The stored callable is destroyed exactly once. Assigning a new callable, or `nullptr`, destroys the old one.
6. Calling through a non-const wrapper may modify the state of the callable.

## Constraints
- No heap allocation in any operation.
- Stored callables are nothrow move constructible; reject others at compile time.
- C++20 or later, single-threaded.

## Interface
```cpp
#pragma once
#include <cstddef>

template <typename Signature, std::size_t Capacity = 48>
class InplaceFunction;

template <typename R, typename... Args, std::size_t Capacity>
class InplaceFunction<R(Args...), Capacity> {
public:
    InplaceFunction() noexcept;
    InplaceFunction(std::nullptr_t) noexcept;
    template <typename F>
    InplaceFunction(F&& f);              // must not hijack move construction
    InplaceFunction(InplaceFunction&& other) noexcept;
    InplaceFunction& operator=(InplaceFunction&& other) noexcept;
    ~InplaceFunction();

    R operator()(Args... args);
    explicit operator bool() const noexcept;
};
```

## Examples
```
int hits = 0;
InplaceFunction<void(int)> f = [&hits](int n) { hits += n; };
f(3);                       // hits == 3
auto g = std::move(f);      // f is empty now
f = nullptr;                // fine
```

## Complexity target
Construction, move, call and destruction are O(1) plus the cost of the callable itself.

## Edge cases to consider
- Empty wrappers: call, move, destroy, assign
- Self-move
- Move-only captures and arguments
- Reference arguments and return values
- Plain function pointers

## Out of scope
- Copying
- `const`, `noexcept` and ref-qualified signatures
- Member function pointers
