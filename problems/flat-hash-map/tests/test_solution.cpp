#include <gtest/gtest.h>

#include <cstdint>
#include <random>
#include <unordered_map>

#include "solution.hpp"

TEST(FlatMap, StatementExample) {
    FlatMap m(2);
    EXPECT_TRUE(m.insert_or_assign(0, 10));
    EXPECT_TRUE(m.insert_or_assign(5, 20));
    EXPECT_FALSE(m.insert_or_assign(7, 30));
    EXPECT_TRUE(m.insert_or_assign(5, 21));
    ASSERT_NE(m.find(5), nullptr);
    EXPECT_EQ(*m.find(5), 21u);
    EXPECT_TRUE(m.erase(0));
    EXPECT_EQ(m.find(0), nullptr);
    EXPECT_FALSE(m.erase(0));
    EXPECT_EQ(m.size(), 1u);
    EXPECT_EQ(m.find(7), nullptr);
}

TEST(FlatMap, EveryKeyIsValid) {
    FlatMap m(4);
    for (std::uint64_t k : {std::uint64_t{0}, UINT64_MAX, UINT64_MAX - 1, std::uint64_t{1} << 63}) {
        EXPECT_EQ(m.find(k), nullptr) << k;
        EXPECT_FALSE(m.erase(k)) << k;
        EXPECT_TRUE(m.insert_or_assign(k, k ^ 1)) << k;
    }
    EXPECT_EQ(m.size(), 4u);
    EXPECT_EQ(*m.find(0), 1u);
    EXPECT_EQ(*m.find(UINT64_MAX), UINT64_MAX ^ 1);
}

TEST(FlatMap, ValueCanBeChangedThroughPointer) {
    FlatMap m(1);
    m.insert_or_assign(3, 1);
    *m.find(3) += 5;
    EXPECT_EQ(*m.find(3), 6u);
}

TEST(FlatMap, HoldsExactlyCapacity) {
    for (std::size_t cap : {1u, 2u, 3u, 7u, 8u, 9u, 100u, 1024u}) {
        FlatMap m(cap);
        for (std::uint64_t i = 0; i < cap; ++i) ASSERT_TRUE(m.insert_or_assign(i * 1024, i)) << cap;
        ASSERT_FALSE(m.insert_or_assign(1, 1)) << cap;
        ASSERT_EQ(m.find(1), nullptr);
        ASSERT_EQ(m.size(), cap);
        ASSERT_TRUE(m.erase(0));
        ASSERT_TRUE(m.insert_or_assign(1, 1));
    }
}

TEST(FlatMap, RandomAgainstStdMap) {
    std::mt19937_64 rng(5);
    for (std::uint64_t stride : {std::uint64_t{1}, std::uint64_t{64}, std::uint64_t{1} << 32}) {
        constexpr std::size_t cap = 50;
        FlatMap m(cap);
        std::unordered_map<std::uint64_t, std::uint64_t> model;
        for (int i = 0; i < 60'000; ++i) {
            const std::uint64_t k = (rng() % 80) * stride, v = rng();
            if (rng() % 2) {
                const bool ok = model.contains(k) || model.size() < cap;
                ASSERT_EQ(m.insert_or_assign(k, v), ok);
                if (ok) model[k] = v;
            } else {
                ASSERT_EQ(m.erase(k), model.erase(k) == 1);
            }
            ASSERT_EQ(m.size(), model.size());
            const std::uint64_t q = (rng() % 80) * stride;
            const auto it = model.find(q);
            const std::uint64_t* p = m.find(q);
            ASSERT_EQ(p != nullptr, it != model.end()) << "step " << i;
            if (p) { ASSERT_EQ(*p, it->second); }
        }
    }
}

TEST(FlatMap, ChurnDoesNotDegrade) {
    // A sliding set of live ids. If erased slots are never cleaned up, every
    // lookup of a missing key ends up scanning the whole table.
    constexpr std::uint64_t live = 20'000, total = 600'000;
    FlatMap m(live);
    for (std::uint64_t i = 0; i < total; ++i) {
        if (i >= live) { ASSERT_TRUE(m.erase(i - live)); }
        ASSERT_EQ(m.find(i), nullptr);
        ASSERT_TRUE(m.insert_or_assign(i, i));
    }
    EXPECT_EQ(m.size(), live);
}
