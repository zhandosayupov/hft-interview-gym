#include <gtest/gtest.h>

#include <algorithm>
#include <cstdint>
#include <random>
#include <utility>
#include <vector>

#include "solution.hpp"

namespace {
using Pairs = std::vector<std::pair<std::int64_t, std::int64_t>>;

Pairs merged(std::vector<Session> in) {
    Pairs out;
    for (const Session& s : merge_sessions(std::move(in))) out.emplace_back(s.start, s.end);
    return out;
}
}  // namespace

TEST(Merge, StatementExamples) {
    EXPECT_EQ(merged({{9, 12}, {11, 15}, {20, 22}}), (Pairs{{9, 15}, {20, 22}}));
    EXPECT_EQ(merged({{5, 7}, {1, 5}}), (Pairs{{1, 7}}));
    EXPECT_EQ(total_open({{9, 12}, {11, 15}, {20, 22}}), 8);
}

TEST(Merge, EmptyInput) {
    EXPECT_TRUE(merged({}).empty());
    EXPECT_EQ(total_open({}), 0);
}

TEST(Merge, EmptySessionsIgnored) {
    EXPECT_TRUE(merged({{5, 5}, {9, 3}}).empty());
    EXPECT_EQ(merged({{1, 2}, {2, 2}, {3, 4}}), (Pairs{{1, 2}, {3, 4}}));
}

TEST(Merge, TouchingSessionsJoin) { EXPECT_EQ(merged({{1, 2}, {2, 3}, {3, 4}}), (Pairs{{1, 4}})); }

TEST(Merge, GapOfOneIsKept) { EXPECT_EQ(merged({{1, 2}, {3, 4}}), (Pairs{{1, 2}, {3, 4}})); }

TEST(Merge, ContainedSession) { EXPECT_EQ(merged({{1, 100}, {5, 10}, {50, 60}}), (Pairs{{1, 100}})); }

TEST(Merge, Duplicates) { EXPECT_EQ(merged({{1, 3}, {1, 3}, {1, 3}}), (Pairs{{1, 3}})); }

TEST(Merge, NegativeAndExtremeTimes) {
    EXPECT_EQ(merged({{-5, -1}, {-3, 2}}), (Pairs{{-5, 2}}));
    EXPECT_EQ(merged({{INT64_MAX - 1, INT64_MAX}}), (Pairs{{INT64_MAX - 1, INT64_MAX}}));
    EXPECT_EQ(merged({{INT64_MIN, INT64_MIN + 1}}), (Pairs{{INT64_MIN, INT64_MIN + 1}}));
}

TEST(Merge, RandomAgainstBitmap) {
    std::mt19937 rng(7);
    for (int round = 0; round < 300; ++round) {
        std::vector<Session> in;
        std::vector<bool> open(64, false);
        const auto n = rng() % 12;
        for (unsigned i = 0; i < n; ++i) {
            const int a = static_cast<int>(rng() % 60), b = static_cast<int>(rng() % 60);
            in.push_back({a, b});
            for (int t = a; t < b; ++t) open[static_cast<std::size_t>(t)] = true;
        }
        Pairs want;
        for (int t = 0; t < 63; ++t) {
            const auto u = static_cast<std::size_t>(t);
            if (open[u] && (t == 0 || !open[u - 1])) want.emplace_back(t, t);
            if (open[u] && !open[u + 1]) want.back().second = t + 1;
        }
        ASSERT_EQ(merged(in), want) << "round " << round;
        ASSERT_EQ(total_open(in), std::count(open.begin(), open.end(), true));
    }
}

TEST(Merge, LargeInput) {
    std::vector<Session> in;
    for (std::int64_t i = 300'000; i-- > 0;) in.push_back({i * 10, i * 10 + 5});
    EXPECT_EQ(merge_sessions(in).size(), 300'000u);
    EXPECT_EQ(total_open(in), 1'500'000);
}
