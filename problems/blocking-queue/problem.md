# Bounded Blocking Queue with Shutdown

## Problem
A logging thread pool takes messages from several producers through one bounded queue. At the end of the day everything must shut down cleanly without losing accepted messages.

## Requirements
1. `push(value)` waits while the queue is full. It returns `true` when the value was accepted and `false` if the queue is closed.
2. `pop()` waits while the queue is empty and open. It returns the oldest value, or `std::nullopt` once the queue is closed **and** drained.
3. `close()` wakes every waiting thread. It may be called several times and from any thread.
4. Values accepted before `close()` are still delivered, each exactly once.
5. Values pushed by one producer come out in the order they were pushed.
6. `size()` may be called from any thread at any time.

## Constraints
- Any number of producers and consumers. Capacity is at least 1.
- `T` may be move-only.
- No busy waiting: a blocked thread sleeps.
- C++20 standard library only. Clean under ThreadSanitizer.

## Interface
```cpp
#pragma once
#include <cstddef>
#include <optional>

template <typename T>
class BlockingQueue {
public:
    explicit BlockingQueue(std::size_t capacity);
    BlockingQueue(const BlockingQueue&) = delete;
    BlockingQueue& operator=(const BlockingQueue&) = delete;

    bool push(T value);
    std::optional<T> pop();
    void close();
    std::size_t size() const;
};
```

## Examples
```
BlockingQueue<int> q(2);
q.push(1) -> true
q.push(2) -> true        // a third push would wait
q.close();
q.push(3) -> false
q.pop()   -> 1
q.pop()   -> 2
q.pop()   -> nullopt
```

## Complexity target
Every operation is O(1) apart from waiting.

## Edge cases to consider
- Closing while producers and consumers are waiting
- Spurious wake-ups
- Capacity one
- Several waiters and a single free slot

## Out of scope
- Timeouts and priorities
- Lock-free implementations
