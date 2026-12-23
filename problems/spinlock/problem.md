# Spinlock

## Problem
Critical sections of a few nanoseconds do not justify a syscall. Implement a spinlock that works with the standard lock guards.

## Requirements
1. `SpinLock` provides mutual exclusion between any number of threads.
2. `lock()` waits until the lock is acquired. `unlock()` is called only by the holder.
3. `try_lock()` never waits. It returns `true` exactly when it acquired the lock.
4. Everything written before `unlock()` is visible to the next holder.
5. It works with `std::lock_guard`, `std::unique_lock` and `std::scoped_lock`.

## Constraints
- C++20, x86-64. Clean under ThreadSanitizer.
- No mutex, no syscall and no allocation.
- Waiting threads should not flood the bus with writes. Be ready to explain how you avoid it.

## Interface
```cpp
#pragma once

class SpinLock {
public:
    SpinLock() = default;
    SpinLock(const SpinLock&) = delete;
    SpinLock& operator=(const SpinLock&) = delete;

    void lock() noexcept;
    bool try_lock() noexcept;
    void unlock() noexcept;
};
```

## Examples
```
SpinLock m;
m.try_lock() -> true
m.try_lock() -> false     // held, even by the same thread
m.unlock();
```

## Complexity target
Uncontended `lock` and `unlock`: one atomic operation each.

## Edge cases to consider
- Heavy contention, and more threads than cores
- `try_lock` on a held lock
- Memory ordering on both sides

## Out of scope
- Fairness and recursion
- Priority inversion
