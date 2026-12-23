# Open-Addressing Hash Map

## Problem
Look up order state by id millions of times per second. Implement a hash map with fixed capacity and contiguous storage.

## Requirements
1. `FlatMap(capacity)` can hold exactly `capacity` entries. All memory is allocated in the constructor.
2. `insert_or_assign(key, value)` inserts or overwrites. It returns `false` and changes nothing only if the key is new and the map already holds `capacity` entries.
3. `find(key)` returns a pointer to the value, or `nullptr`. The pointer stays valid until the next `insert_or_assign` or `erase`.
4. `erase(key)` returns whether the key was present.
5. **Every** `uint64_t` is a valid key, including 0 and the maximum.
6. Speed must not degrade after many insert and erase cycles at constant size.

## Constraints
- `1 <= capacity <= 10^7`.
- Keys are often sequential or share their low bits.
- Single-threaded. No allocation after construction. No `std::unordered_map` or `std::map`.

## Interface
```cpp
#pragma once
#include <cstddef>
#include <cstdint>

class FlatMap {
public:
    explicit FlatMap(std::size_t capacity);
    bool insert_or_assign(std::uint64_t key, std::uint64_t value);
    std::uint64_t* find(std::uint64_t key);
    bool erase(std::uint64_t key);
    std::size_t size() const;
};
```

## Examples
```
FlatMap m(2);
m.insert_or_assign(0, 10) -> true
m.insert_or_assign(5, 20) -> true
m.insert_or_assign(7, 30) -> false    // full
m.insert_or_assign(5, 21) -> true     // overwrite is fine
*m.find(5)                -> 21
m.erase(0)                -> true
m.find(0)                 -> nullptr
```

## Complexity target
Expected O(1) for every operation. Be ready to state the worst case.

## Edge cases to consider
- Lookup of missing keys when the map is full
- Erasing in the middle of a probe sequence
- Keys that collide
- Long runs of insert and erase

## Out of scope
- Rehashing and growth
- Iteration
