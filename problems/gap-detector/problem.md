# Multicast Gap Detector

## Problem
An exchange sends every packet on two UDP multicast lines, A and B. Packets get lost, duplicated and reordered. Merge both lines and know at any time what is still missing.

## Requirements
Messages are numbered 1, 2, 3 and so on. A packet carries `count` consecutive messages starting at `seq`.

1. `on_packet(seq, count)` records messages `[seq, seq + count)`. It returns how many of them were **not seen before**.
2. `missing()` returns the gaps: maximal half-open ranges of messages not seen, below the highest message seen, sorted and disjoint.
3. `next_expected()` returns the smallest message number not seen yet.
4. A packet with `count == 0` is a heartbeat. It announces that every message below `seq` has been sent, so unseen messages below `seq` become missing. It returns 0.

## Constraints
- `seq >= 1`, and `seq + count` does not overflow.
- Sequence numbers are large and jumps can be huge. Memory must depend on the number of gaps, not on the size of the jump.
- Single-threaded.

## Interface
```cpp
#pragma once
#include <cstdint>
#include <vector>

struct Range {
    std::uint64_t begin;
    std::uint64_t end;   // exclusive
};

class GapDetector {
public:
    std::uint64_t on_packet(std::uint64_t seq, std::uint32_t count);
    std::vector<Range> missing() const;
    std::uint64_t next_expected() const;
};
```

## Examples
```
on_packet(1, 3)  -> 3     // messages 1..3
on_packet(1, 3)  -> 0     // the same packet from line B
on_packet(6, 2)  -> 2     // missing: [4, 6), next_expected: 4
on_packet(3, 2)  -> 1     // only 4 is new, missing: [5, 6)
on_packet(10, 0) -> 0     // heartbeat, missing: [5, 6), [8, 10)
```

## Complexity target
O(log G) per packet plus the number of gaps it closes, where G is the number of open gaps. An in-order packet should be O(1).

## Edge cases to consider
- A packet that covers several gaps, or falls inside one
- Overlaps on either side
- Nothing received yet
- Huge jumps

## Out of scope
- Requesting retransmission
- Sequence resets and several channels
