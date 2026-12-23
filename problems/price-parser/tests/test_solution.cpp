#include <gtest/gtest.h>

#include <cstdint>
#include <cstdio>
#include <memory>
#include <optional>
#include <random>
#include <string>
#include <string_view>

#include "solution.hpp"

namespace {
// Copies the text to an exact-size heap block so that ASan sees any over-read.
std::optional<std::int64_t> parse(std::string_view s) {
    const auto buf = std::make_unique<char[]>(s.size());
    s.copy(buf.get(), s.size());
    return parse_price({buf.get(), s.size()});
}
}  // namespace

static_assert(parse_price("1.2500") == 12500);

TEST(ParsePrice, StatementExamples) {
    EXPECT_EQ(parse("101.25"), 1012500);
    EXPECT_EQ(parse("7"), 70000);
    EXPECT_EQ(parse("-0.0001"), -1);
    EXPECT_EQ(parse("1."), std::nullopt);
    EXPECT_EQ(parse("1.23456"), std::nullopt);
}

TEST(ParsePrice, DecimalsAreScaledByPosition) {
    EXPECT_EQ(parse("0.5"), 5000);
    EXPECT_EQ(parse("0.05"), 500);
    EXPECT_EQ(parse("0.005"), 50);
    EXPECT_EQ(parse("0.0005"), 5);
    EXPECT_EQ(parse("0.5000"), 5000);
}

TEST(ParsePrice, ZeroAndLeadingZeros) {
    EXPECT_EQ(parse("0"), 0);
    EXPECT_EQ(parse("-0"), 0);
    EXPECT_EQ(parse("0.0"), 0);
    EXPECT_EQ(parse("000000000000000000000000001.10"), 11000);
}

TEST(ParsePrice, RejectsMalformed) {
    for (const char* s : {"", "-", "+1", ".", ".5", "-.5", "1..2", "1.2.3", " 1", "1 ", "1.2 ", "1,2", "abc", "1a",
                          "1.a", "--1", "1-", "1e3", "0x10", "1.-2", "/", ":", "1.0000 "})
        EXPECT_EQ(parse(s), std::nullopt) << "'" << s << "'";
    EXPECT_EQ(parse(std::string_view("1\0", 2)), std::nullopt);
    EXPECT_EQ(parse("\xff"), std::nullopt);
}

TEST(ParsePrice, Int64Limits) {
    EXPECT_EQ(parse("922337203685477.5807"), INT64_MAX);
    EXPECT_EQ(parse("922337203685477.5808"), std::nullopt);
    EXPECT_EQ(parse("-922337203685477.5807"), -INT64_MAX);
    EXPECT_EQ(parse("-922337203685477.5808"), INT64_MIN);
    EXPECT_EQ(parse("-922337203685477.5809"), std::nullopt);
    EXPECT_EQ(parse("922337203685478"), std::nullopt);
    EXPECT_EQ(parse("18446744073709551616"), std::nullopt);
    EXPECT_EQ(parse(std::string(500, '9')), std::nullopt);
}

TEST(ParsePrice, RoundTrip) {
    std::mt19937_64 rng(3);
    for (int i = 0; i < 100'000; ++i) {
        const auto v = static_cast<std::int64_t>(rng() >> (1 + rng() % 60));
        char buf[40];
        std::snprintf(buf, sizeof buf, "-%lld.%04lld", static_cast<long long>(v / 10000), static_cast<long long>(v % 10000));
        ASSERT_EQ(parse(buf), -v) << buf;
        ASSERT_EQ(parse(buf + 1), v) << buf + 1;
    }
}
