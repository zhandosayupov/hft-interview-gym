#include <gtest/gtest.h>

#include <algorithm>
#include <cstdint>
#include <deque>
#include <random>
#include <vector>

#include "solution.hpp"

TEST(SlidingMedian, StatementExample) {
    SlidingMedian m(3);
    EXPECT_EQ(m.size(), 0u);
    m.push(5); EXPECT_EQ(m.median(), 5);
    m.push(1); EXPECT_EQ(m.median(), 1);
    m.push(9); EXPECT_EQ(m.median(), 5);
    m.push(2); EXPECT_EQ(m.median(), 2);
    EXPECT_EQ(m.size(), 3u);
}

TEST(SlidingMedian, WindowOfOne) {
    SlidingMedian m(1);
    for (std::int64_t v : {3, -7, 3, 3, 0}) {
        m.push(v);
        EXPECT_EQ(m.median(), v);
        EXPECT_EQ(m.size(), 1u);
    }
}

TEST(SlidingMedian, AllEqualThenShift) {
    SlidingMedian m(4);
    for (int i = 0; i < 4; ++i) m.push(7);
    EXPECT_EQ(m.median(), 7);
    m.push(1); EXPECT_EQ(m.median(), 7);
    m.push(1); EXPECT_EQ(m.median(), 1);
    EXPECT_EQ(m.size(), 4u);
}

TEST(SlidingMedian, ExtremeValues) {
    SlidingMedian m(2);
    m.push(INT64_MAX);
    m.push(INT64_MAX);
    EXPECT_EQ(m.median(), INT64_MAX);
    m.push(INT64_MIN);
    EXPECT_EQ(m.median(), INT64_MIN);
}

TEST(SlidingMedian, RandomAgainstSorting) {
    std::mt19937 rng(11);
    for (std::size_t window : {1u, 2u, 3u, 4u, 5u, 8u, 17u, 64u}) {
        for (int range : {2, 10, 100'000}) {
            SlidingMedian m(window);
            std::deque<std::int64_t> model;
            for (int i = 0; i < 1500; ++i) {
                const std::int64_t v = static_cast<std::int64_t>(rng() % static_cast<unsigned>(range)) - range / 2;
                m.push(v);
                model.push_back(v);
                if (model.size() > window) model.pop_front();
                std::vector<std::int64_t> s(model.begin(), model.end());
                std::sort(s.begin(), s.end());
                ASSERT_EQ(m.size(), s.size());
                ASSERT_EQ(m.median(), s[(s.size() - 1) / 2]) << "window " << window << " step " << i;
            }
        }
    }
}

TEST(SlidingMedian, LargeWindow) {
    constexpr std::int64_t W = 50'000;
    SlidingMedian m(static_cast<std::size_t>(W));
    for (std::int64_t i = 0; i < 4 * W; ++i) m.push(i);
    EXPECT_EQ(m.median(), 3 * W + (W - 1) / 2);
}
