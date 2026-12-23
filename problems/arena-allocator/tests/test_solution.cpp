#include <gtest/gtest.h>

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <random>
#include <type_traits>
#include <utility>
#include <vector>

#include "solution.hpp"

namespace {
std::uintptr_t addr(const void* p) { return reinterpret_cast<std::uintptr_t>(p); }
struct Tick {
    std::int64_t price;
    int qty;
    Tick(std::int64_t p, int q) : price(p), qty(q) {}
};
}  // namespace

static_assert(!std::is_copy_constructible_v<Arena> && !std::is_move_constructible_v<Arena>);

TEST(Arena, StatementExample) {
    Arena a(64);
    EXPECT_EQ(a.capacity(), 64u);
    char* p = static_cast<char*>(a.allocate(10, 1));
    ASSERT_NE(p, nullptr);
    EXPECT_EQ(a.allocate(1, 1), p + 10);
    EXPECT_EQ(a.allocate(100, 1), nullptr);
    EXPECT_EQ(a.used(), 11u);
    a.reset();
    EXPECT_EQ(a.used(), 0u);
    EXPECT_EQ(a.allocate(10, 1), p);
}

TEST(Arena, ExactFit) {
    Arena a(100);
    EXPECT_NE(a.allocate(100, 1), nullptr);
    EXPECT_EQ(a.allocate(1, 1), nullptr);
    a.reset();
    EXPECT_EQ(a.allocate(101, 1), nullptr);
    EXPECT_NE(a.allocate(99, 1), nullptr);
    EXPECT_NE(a.allocate(1, 1), nullptr);
}

TEST(Arena, AlignmentIsOfTheAddress) {
    for (std::size_t align = 1; align <= 4096; align *= 2) {
        Arena a(3 * 4096);
        ASSERT_NE(a.allocate(1, 1), nullptr);
        void* p = a.allocate(8, align);
        ASSERT_NE(p, nullptr) << align;
        EXPECT_EQ(addr(p) % align, 0u) << align;
        std::memset(p, 1, 8);
    }
}

TEST(Arena, FailedAlignedRequestChangesNothing) {
    Arena a(32);
    ASSERT_NE(a.allocate(1, 1), nullptr);
    const std::size_t before = a.used();
    EXPECT_EQ(a.allocate(32, 32), nullptr);
    EXPECT_EQ(a.used(), before);
    EXPECT_NE(a.allocate(31, 1), nullptr);
}

TEST(Arena, HugeSizesDoNotOverflow) {
    Arena a(64);
    a.allocate(8, 8);
    for (std::size_t s : {SIZE_MAX, SIZE_MAX - 1, SIZE_MAX - 7, SIZE_MAX - 8, SIZE_MAX - 64, SIZE_MAX / 2 + 1})
        for (std::size_t al : {std::size_t{1}, std::size_t{16}, std::size_t{4096}})
            EXPECT_EQ(a.allocate(s, al), nullptr) << s << " " << al;
    EXPECT_EQ(a.used(), 8u);
}

TEST(Arena, ZeroSizeGivesDistinctMemory) {
    Arena a(8);
    void* p = a.allocate(0, 1);
    void* q = a.allocate(0, 1);
    ASSERT_NE(p, nullptr);
    EXPECT_NE(p, q);
}

TEST(Arena, EmptyArena) {
    Arena a(0);
    EXPECT_EQ(a.allocate(1, 1), nullptr);
    EXPECT_EQ(a.allocate(0, 1), nullptr);
    a.reset();
    EXPECT_EQ(a.used(), 0u);
}

TEST(Arena, Create) {
    Arena a(2 * sizeof(Tick) + alignof(Tick));
    a.allocate(1, 1);
    Tick* t = a.create<Tick>(100, 7);
    ASSERT_NE(t, nullptr);
    EXPECT_EQ(addr(t) % alignof(Tick), 0u);
    EXPECT_EQ(t->price, 100);
    EXPECT_EQ(t->qty, 7);
    EXPECT_NE(a.create<char>('x'), nullptr);
    EXPECT_EQ(a.create<Tick>(1, 1), nullptr);
}

TEST(Arena, RandomBlocksDoNotOverlap) {
    std::mt19937 rng(9);
    for (int round = 0; round < 200; ++round) {
        Arena a(4000);
        std::vector<std::pair<std::uintptr_t, std::size_t>> blocks;
        for (;;) {
            const std::size_t size = 1 + rng() % 200, align = std::size_t{1} << (rng() % 8);
            void* p = a.allocate(size, align);
            if (!p) break;
            ASSERT_EQ(addr(p) % align, 0u);
            std::memset(p, 0xab, size);  // ASan checks the bounds of the block
            blocks.emplace_back(addr(p), size);
        }
        ASSERT_GT(blocks.size(), 10u);
        std::sort(blocks.begin(), blocks.end());
        for (std::size_t i = 1; i < blocks.size(); ++i)
            ASSERT_LE(blocks[i - 1].first + blocks[i - 1].second, blocks[i].first);
        ASSERT_LE(a.used(), a.capacity());
    }
}
