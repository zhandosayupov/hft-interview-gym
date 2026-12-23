# Merge Trading Sessions

## Problem
Exchanges publish trading sessions as time intervals. Sessions from different venues overlap. Combine them into the minimal list of periods during which at least one venue is open.

## Requirements
1. `merge_sessions(sessions)` returns the merged periods, sorted by start time, pairwise disjoint and not touching each other.
2. Intervals are half-open: `[start, end)`. Two sessions where one ends exactly when the other starts form one continuous period.
3. A session with `start >= end` is empty and is ignored.
4. `total_open(sessions)` returns the total length of the merged periods.

## Constraints
- Up to 10^6 sessions, in any order, possibly with duplicates.
- Times are `int64_t` nanoseconds since the epoch and may be negative. The span between the earliest start and the latest end fits in `int64_t`.

## Interface
```cpp
#pragma once
#include <cstdint>
#include <vector>

struct Session {
    std::int64_t start;
    std::int64_t end;
};

std::vector<Session> merge_sessions(std::vector<Session> sessions);
std::int64_t total_open(const std::vector<Session>& sessions);
```
If you define the functions in the header, mark them `inline`.

## Examples
```
merge_sessions({{9, 12}, {11, 15}, {20, 22}})  -> {{9, 15}, {20, 22}}
merge_sessions({{5, 7}, {1, 5}})               -> {{1, 7}}
total_open({{9, 12}, {11, 15}, {20, 22}})      -> 8
```

## Complexity target
O(N log N) time. Be ready to state the extra memory you use.

## Edge cases to consider
- Empty input and empty sessions
- Unsorted input and duplicates
- Containment and touching boundaries
- Extreme time values

## Out of scope
- Time zones, calendars and parsing
