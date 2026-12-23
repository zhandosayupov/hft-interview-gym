# Design an Order Gateway with Risk Checks

## Problem
Design the process between the strategies and the exchange. Every order passes risk checks before it leaves. There is no code to write. Talk through the design and use notes or a sketch.

## Requirements
- Accept new, cancel and replace requests from up to eight strategies on the same machine.
- Pre-trade checks: order size, price collar, position limit per symbol, gross notional limit, message rate.
- Track the state of each order from acknowledgements, fills, rejects and cancels.
- A kill switch cancels everything and blocks new orders.
- After a restart, recover the exact order state.

## Constraints
- 100,000 requests per second at peak, ten exchange sessions over TCP.
- Budget inside the gateway: 2 microseconds at the median, 10 at the 99.9th percentile.
- A risk check must never be skipped, whatever fails.

## Interface
Not applicable. Expect to describe the internal messages yourself.

## Examples
Not applicable.

## Complexity target
State the cost of each check, and which data it touches.

## Edge cases to consider
- Loss of the exchange connection with orders in flight
- Fills that arrive before the acknowledgement
- Two strategies trading the same symbol
- A crash between sending and recording

## Out of scope
- Smart order routing
- Post-trade reporting
