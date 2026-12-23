#include <gtest/gtest.h>

#include <algorithm>
#include <type_traits>
#include <utility>
#include <vector>

#include "solution.hpp"

namespace {
std::vector<int> closed;

struct Fake {
    using Type = int;
    static Type invalid() noexcept { return -1; }
    static void close(Type h) noexcept { closed.push_back(h); }
};
using Handle = UniqueHandle<Fake>;
using Closed = std::vector<int>;

struct UniqueHandleTest : testing::Test {
    void SetUp() override { closed.clear(); }
};
}  // namespace

static_assert(sizeof(Handle) == sizeof(int));
static_assert(!std::is_copy_constructible_v<Handle> && !std::is_copy_assignable_v<Handle>);
static_assert(std::is_nothrow_move_constructible_v<Handle> && std::is_nothrow_move_assignable_v<Handle>);
static_assert(!std::is_convertible_v<int, Handle>, "the constructor must be explicit");
static_assert(!std::is_convertible_v<Handle, bool>, "operator bool must be explicit");

TEST_F(UniqueHandleTest, DefaultOwnsNothing) {
    { Handle h; EXPECT_FALSE(h); EXPECT_EQ(h.get(), -1); }
    { Handle h(-1); EXPECT_FALSE(h); }
    EXPECT_TRUE(closed.empty());
}

TEST_F(UniqueHandleTest, ClosesOnce) {
    { Handle h(0); EXPECT_TRUE(h); EXPECT_EQ(h.get(), 0); }
    EXPECT_EQ(closed, (Closed{0}));
}

TEST_F(UniqueHandleTest, MoveConstruct) {
    {
        Handle a(3);
        Handle b(std::move(a));
        EXPECT_FALSE(a);  // NOLINT: moved-from state is specified
        EXPECT_EQ(b.get(), 3);
        EXPECT_TRUE(closed.empty());
    }
    EXPECT_EQ(closed, (Closed{3}));
}

TEST_F(UniqueHandleTest, MoveAssignClosesOldHandle) {
    {
        Handle a(1), b(2);
        b = std::move(a);
        EXPECT_EQ(closed, (Closed{2})) << "the overwritten handle must be closed right away";
        EXPECT_FALSE(a);  // NOLINT
        EXPECT_EQ(b.get(), 1);
    }
    EXPECT_EQ(closed, (Closed{2, 1}));
}

TEST_F(UniqueHandleTest, SelfMoveKeepsHandle) {
    {
        Handle a(4);
        Handle& alias = a;
        a = std::move(alias);
        EXPECT_EQ(a.get(), 4);
        EXPECT_TRUE(closed.empty());
    }
    EXPECT_EQ(closed, (Closed{4}));
}

TEST_F(UniqueHandleTest, Release) {
    { Handle a(5); EXPECT_EQ(a.release(), 5); EXPECT_FALSE(a); EXPECT_EQ(a.release(), -1); }
    EXPECT_TRUE(closed.empty());
}

TEST_F(UniqueHandleTest, Reset) {
    Handle a(6);
    a.reset(7);
    EXPECT_EQ(closed, (Closed{6}));
    a.reset(a.get());
    EXPECT_EQ(a.get(), 7);
    EXPECT_EQ(closed, (Closed{6})) << "reset to the same handle must keep it open";
    a.reset();
    a.reset();
    EXPECT_FALSE(a);
    EXPECT_EQ(closed, (Closed{6, 7}));
}

TEST_F(UniqueHandleTest, Swap) {
    Handle a(8), b;
    a.swap(b);
    EXPECT_FALSE(a);
    EXPECT_EQ(b.get(), 8);
    EXPECT_TRUE(closed.empty());
}

TEST_F(UniqueHandleTest, WorksInVector) {
    {
        std::vector<Handle> v;
        for (int i = 0; i < 100; ++i) v.emplace_back(i);
        v.erase(v.begin(), v.begin() + 50);
        EXPECT_EQ(closed.size(), 50u);
    }
    std::sort(closed.begin(), closed.end());
    ASSERT_EQ(closed.size(), 100u);
    for (int i = 0; i < 100; ++i) EXPECT_EQ(closed[static_cast<std::size_t>(i)], i);
}
