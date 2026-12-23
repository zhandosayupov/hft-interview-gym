# Fixed-Point Price Parser

## Problem
Prices arrive as text and must become integers without rounding. Parse a decimal price into units of 1/10000.

## Requirements
`parse_price(text)` accepts exactly this grammar and returns `price * 10000`:

- an optional leading `-`
- one or more digits
- optionally a `.` followed by one to four digits

Everything else returns `std::nullopt`: empty text, a leading `+`, spaces, missing digits before or after the point, more than four decimals, letters, several points. A value that does not fit in `int64_t` also returns `std::nullopt`. Leading zeros are allowed.

## Constraints
- No allocation, no exceptions, no locale, no floating point.
- The function is `constexpr`.
- The text is not null-terminated. Do not read past its end.

## Interface
```cpp
#pragma once
#include <cstdint>
#include <optional>
#include <string_view>

constexpr std::optional<std::int64_t> parse_price(std::string_view text) noexcept;
```

## Examples
```
parse_price("101.25")  -> 1012500
parse_price("7")       -> 70000
parse_price("-0.0001") -> -1
parse_price("1.")      -> nullopt
parse_price("1.23456") -> nullopt
```

## Complexity target
O(length), one pass.

## Edge cases to consider
- Sign handling for values between -1 and 0
- The smallest and largest representable values
- Text that ends early
- Very long input

## Out of scope
- Exponents, thousands separators, rounding
