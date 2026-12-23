# Sliding Window Median

## Problem
A signal needs the median trade price over the most recent trades. Maintain it incrementally as trades arrive.

## Requirements
1. `SlidingMedian(window)` keeps the most recent `window` values.
2. `push(value)` adds a value. If the window is already full, the oldest value leaves it first.
3. `median()` returns the **lower median** of the values now in the window: with `k` values sorted ascending and indexed from 0, the element at index `(k - 1) / 2`.
4. `size()` returns the number of values now in the window.

## Constraints
- `1 <= window <= 10^6`, up to 10^7 pushes.
- Values are arbitrary `int64_t`, with many duplicates in practice.
- `median()` is called only when `size() > 0`.

## Interface
```cpp
#pragma once
#include <cstddef>
#include <cstdint>

class SlidingMedian {
public:
    explicit SlidingMedian(std::size_t window);
    void push(std::int64_t value);
    std::int64_t median() const;
    std::size_t size() const;
};
```

## Examples
```
SlidingMedian m(3);
push(5) -> median 5
push(1) -> median 1      // {1, 5}, index 0
push(9) -> median 5      // {1, 5, 9}
push(2) -> median 2      // {1, 2, 9}: 5 left the window
```

## Complexity target
`push` in O(log window), `median` in O(1).

## Edge cases to consider
- Window of one
- Partially filled window
- Duplicates, including duplicates of the median
- Extreme values

## Out of scope
- Thread safety
- Averaging the two middle elements
