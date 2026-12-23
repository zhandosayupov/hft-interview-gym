#include <gtest/gtest.h>

#include <algorithm>
#include <cstdint>
#include <random>
#include <utility>
#include <vector>

#include "solution.hpp"

namespace {
using Gaps = std::vector<std::pair<std::uint64_t, std::uint64_t>>;
Gaps gaps(const GapDetector& d) {
    Gaps out;
    for (const Range& r : d.missing()) out.emplace_back(r.begin, r.end);
    return out;
}
}  // namespace

TEST(GapDetector, StatementExample) {
    GapDetector d;
    EXPECT_EQ(d.on_packet(1, 3), 3u);
    EXPECT_EQ(d.on_packet(1, 3), 0u);
    EXPECT_EQ(d.on_packet(6, 2), 2u);
    EXPECT_EQ(gaps(d), (Gaps{{4, 6}}));
    EXPECT_EQ(d.next_expected(), 4u);
    EXPECT_EQ(d.on_packet(3, 2), 1u);
    EXPECT_EQ(gaps(d), (Gaps{{5, 6}}));
    EXPECT_EQ(d.on_packet(10, 0), 0u);
    EXPECT_EQ(gaps(d), (Gaps{{5, 6}, {8, 10}}));
}

TEST(GapDetector, NothingReceived) {
    GapDetector d;
    EXPECT_EQ(d.next_expected(), 1u);
    EXPECT_TRUE(gaps(d).empty());
    EXPECT_EQ(d.on_packet(1, 0), 0u);
    EXPECT_TRUE(gaps(d).empty());
}

TEST(GapDetector, FirstPacketMayLeaveGap) {
    GapDetector d;
    EXPECT_EQ(d.on_packet(5, 1), 1u);
    EXPECT_EQ(gaps(d), (Gaps{{1, 5}}));
    EXPECT_EQ(d.next_expected(), 1u);
}

TEST(GapDetector, PacketInsideGapSplitsIt) {
    GapDetector d;
    d.on_packet(10, 1);
    EXPECT_EQ(d.on_packet(4, 2), 2u);
    EXPECT_EQ(gaps(d), (Gaps{{1, 4}, {6, 10}}));
}

TEST(GapDetector, PacketCoversSeveralGaps) {
    GapDetector d;
    for (std::uint64_t s : {3u, 6u, 9u, 12u}) d.on_packet(s, 1);
    EXPECT_EQ(gaps(d), (Gaps{{1, 3}, {4, 6}, {7, 9}, {10, 12}}));
    EXPECT_EQ(d.on_packet(2, 9), 6u);  // 2, 4, 5, 7, 8, 10
    EXPECT_EQ(gaps(d), (Gaps{{1, 2}, {11, 12}}));
    EXPECT_EQ(d.on_packet(1, 20), 10u);
    EXPECT_TRUE(gaps(d).empty());
    EXPECT_EQ(d.next_expected(), 21u);
}

TEST(GapDetector, HeartbeatBelowHighestIsIgnored) {
    GapDetector d;
    d.on_packet(1, 5);
    EXPECT_EQ(d.on_packet(3, 0), 0u);
    EXPECT_EQ(d.next_expected(), 6u);
    EXPECT_TRUE(gaps(d).empty());
}

TEST(GapDetector, AdjacentGapsAreReportedAsOne) {
    GapDetector d;
    d.on_packet(5, 0);
    d.on_packet(9, 0);
    EXPECT_EQ(gaps(d), (Gaps{{1, 9}}));
}

TEST(GapDetector, HugeJump) {
    GapDetector d;
    d.on_packet(1, 1);
    const std::uint64_t far = std::uint64_t{1} << 62;
    EXPECT_EQ(d.on_packet(far, 1), 1u);
    EXPECT_EQ(gaps(d), (Gaps{{2, far}}));
    EXPECT_EQ(d.on_packet(far - 1, 1), 1u);
    EXPECT_EQ(gaps(d), (Gaps{{2, far - 1}}));
}

TEST(GapDetector, RandomAgainstBitmap) {
    std::mt19937 rng(17);
    for (int round = 0; round < 300; ++round) {
        GapDetector d;
        std::vector<bool> seen(130, false);
        std::uint64_t high = 1;  // first number never announced
        for (int i = 0; i < 60; ++i) {
            const std::uint64_t seq = 1 + rng() % 100;
            const auto count = static_cast<std::uint32_t>(rng() % 12);
            std::uint64_t fresh = 0;
            for (std::uint64_t s = seq; s < seq + count; ++s) { fresh += !seen[s]; seen[s] = true; }
            high = std::max(high, seq + count);
            ASSERT_EQ(d.on_packet(seq, count), fresh) << "round " << round;
            Gaps want;
            for (std::uint64_t s = 1; s < high; ++s) {
                if (seen[s]) continue;
                if (!want.empty() && want.back().second == s) ++want.back().second;
                else want.emplace_back(s, s + 1);
            }
            ASSERT_EQ(gaps(d), want) << "round " << round;
            ASSERT_EQ(d.next_expected(), want.empty() ? high : want[0].first);
        }
    }
}

TEST(GapDetector, ManyOpenGaps) {
    GapDetector d;
    constexpr std::uint64_t N = 100'000;
    for (std::uint64_t i = 1; i <= N; ++i) ASSERT_EQ(d.on_packet(2 * i, 1), 1u);
    EXPECT_EQ(d.missing().size(), N);
    for (std::uint64_t i = N; i >= 1; --i) ASSERT_EQ(d.on_packet(2 * i - 1, 1), 1u);
    EXPECT_TRUE(d.missing().empty());
    EXPECT_EQ(d.next_expected(), 2 * N + 1);
}
