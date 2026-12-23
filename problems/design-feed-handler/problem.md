# Design a Market-Data Feed Handler

## Problem
Design the component that turns raw exchange multicast into order books for the strategies on the same machine. There is no code to write. Talk through the design and use notes or a sketch.

## Requirements
- Input: two redundant UDP multicast lines, binary incremental messages, sequence numbers per channel.
- Output: the book of each subscribed symbol, plus a notification per change, to up to eight strategy processes.
- Recover from packet loss through a snapshot service, without stopping other symbols.
- Strategies must be able to tell when a book is stale.

## Constraints
- 8,000 symbols, 40 channels, 3 million messages per second on average, 20 times more in bursts.
- Target: 5 microseconds from wire to strategy at the median, 20 at the 99.9th percentile.
- One Linux server with 32 cores and two NUMA nodes.

## Interface
Not applicable. Expect to describe the message formats and the shared-memory layout yourself.

## Examples
Not applicable.

## Complexity target
State the cost of each stage, and where memory is allocated.

## Edge cases to consider
- Loss on both lines
- A slow strategy process
- Restart in the middle of the day
- Bursts

## Out of scope
- Order entry and strategy logic
- Historical storage
