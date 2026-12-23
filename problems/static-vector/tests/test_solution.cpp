#include <gtest/gtest.h>

#include <cstdint>
#include <memory>
#include <stdexcept>
#include <string>
#include <type_traits>
#include <utility>

#include "solution.hpp"

namespace {
// Counts live objects and catches double destruction. No default constructor.
struct Tracked {
    static inline int live = 0;
    static inline int throw_at = -1;  // copy number that throws; -1 = never
    int v;
    Tracked* self;
    explicit Tracked(int x) : v(x), self(this) { ++live; }
    Tracked(const Tracked& o) : v(o.v), self(this) {
        if (throw_at >= 0 && throw_at-- == 0) throw std::runtime_error("copy");
        ++live;
    }
    Tracked(Tracked&& o) noexcept : v(std::exchange(o.v, -1)), self(this) { ++live; }
    Tracked& operator=(const Tracked& o) { v = o.v; return *this; }
    Tracked& operator=(Tracked&& o) noexcept { v = std::exchange(o.v, -1); return *this; }
    ~Tracked() {
        EXPECT_EQ(self, this) << "destroyed something that was never constructed here";
        self = nullptr;
        --live;
    }
};

struct StaticVectorTest : testing::Test {
    void SetUp() override { Tracked::live = 0; Tracked::throw_at = -1; }
    void TearDown() override { EXPECT_EQ(Tracked::live, 0) << "leaked or over-destroyed elements"; }
};

template <typename V>
void fill(V& v, int n) { for (int i = 0; i < n; ++i) ASSERT_NE(v.try_emplace_back(i), nullptr); }
}  // namespace

static_assert(StaticVector<int, 7>::capacity() == 7);
static_assert(std::is_nothrow_move_constructible_v<StaticVector<std::string, 4>>);

TEST_F(StaticVectorTest, StatementExample) {
    StaticVector<std::string, 2> v;
    EXPECT_TRUE(v.empty());
    EXPECT_TRUE(v.try_push_back("a"));
    std::string* p = v.try_emplace_back(3u, 'b');
    ASSERT_NE(p, nullptr);
    EXPECT_EQ(*p, "bbb");
    EXPECT_EQ(p, &v[1]);
    EXPECT_TRUE(v.full());
    EXPECT_FALSE(v.try_push_back("c"));
    EXPECT_EQ(v.try_emplace_back("d"), nullptr);
    EXPECT_EQ(v.size(), 2u);
}

TEST_F(StaticVectorTest, CapacityHoldsNoObjects) {
    StaticVector<Tracked, 100> v;
    EXPECT_EQ(Tracked::live, 0);
    fill(v, 3);
    EXPECT_EQ(Tracked::live, 3);
    v.pop_back();
    EXPECT_EQ(Tracked::live, 2);
    v.clear();
    EXPECT_EQ(Tracked::live, 0);
    fill(v, 100);
    EXPECT_TRUE(v.full());
}

TEST_F(StaticVectorTest, FailedPushConstructsNothing) {
    StaticVector<Tracked, 1> v;
    fill(v, 1);
    Tracked t(9);
    EXPECT_FALSE(v.try_push_back(std::move(t)));
    EXPECT_EQ(t.v, 9) << "a rejected value must not be moved from";
    EXPECT_EQ(Tracked::live, 2);
}

TEST_F(StaticVectorTest, IterationAndData) {
    StaticVector<int, 8> v;
    for (int i = 0; i < 5; ++i) v.try_push_back(i * i);
    int sum = 0;
    for (int x : v) sum += x;
    EXPECT_EQ(sum, 30);
    const auto& c = v;
    EXPECT_EQ(c.end() - c.begin(), 5);
    EXPECT_EQ(c.data()[4], 16);
    EXPECT_EQ(c[2], 4);
}

TEST_F(StaticVectorTest, CopyIsIndependent) {
    StaticVector<Tracked, 8> a;
    fill(a, 3);
    StaticVector<Tracked, 8> b(a);
    b[0].v = 42;
    EXPECT_EQ(a[0].v, 0);
    EXPECT_EQ(b.size(), 3u);
    EXPECT_EQ(Tracked::live, 6);
}

TEST_F(StaticVectorTest, MoveEmptiesSource) {
    StaticVector<Tracked, 8> a;
    fill(a, 3);
    StaticVector<Tracked, 8> b(std::move(a));
    EXPECT_TRUE(a.empty());  // NOLINT: specified by the statement
    EXPECT_EQ(b.size(), 3u);
    EXPECT_EQ(b[2].v, 2);
    EXPECT_EQ(Tracked::live, 3);
    fill(a, 8);
}

TEST_F(StaticVectorTest, AssignmentBetweenDifferentSizes) {
    for (int from : {0, 2, 5}) {
        for (int to : {0, 2, 5}) {
            StaticVector<Tracked, 5> a, b, c;
            fill(a, from);
            fill(b, to);
            fill(c, to);
            b = a;
            ASSERT_EQ(b.size(), static_cast<std::size_t>(from));
            for (int i = 0; i < from; ++i) ASSERT_EQ(b[static_cast<std::size_t>(i)].v, i);
            c = std::move(a);
            ASSERT_EQ(c.size(), static_cast<std::size_t>(from));
            for (int i = 0; i < from; ++i) ASSERT_EQ(c[static_cast<std::size_t>(i)].v, i);
            ASSERT_TRUE(a.empty());  // NOLINT
            ASSERT_EQ(Tracked::live, 2 * from);
        }
    }
}

TEST_F(StaticVectorTest, SelfAssignment) {
    StaticVector<Tracked, 4> a;
    fill(a, 3);
    auto& alias = a;
    a = alias;
    ASSERT_EQ(a.size(), 3u);
    EXPECT_EQ(a[2].v, 2);
    a = std::move(alias);
    ASSERT_EQ(a.size(), 3u);
    EXPECT_EQ(a[2].v, 2);
}

TEST_F(StaticVectorTest, MoveOnlyElements) {
    StaticVector<std::unique_ptr<int>, 3> a;
    a.try_push_back(std::make_unique<int>(1));
    a.try_emplace_back(new int(2));
    auto b = std::move(a);
    EXPECT_EQ(*b[0] + *b[1], 3);
    b.pop_back();
    EXPECT_EQ(b.size(), 1u);
}

TEST_F(StaticVectorTest, ThrowingCopyConstructorLeaksNothing) {
    StaticVector<Tracked, 8> a;
    fill(a, 5);
    Tracked::throw_at = 3;
    using V = StaticVector<Tracked, 8>;
    EXPECT_THROW(V b(a), std::runtime_error);
    EXPECT_EQ(Tracked::live, 5);
}

TEST_F(StaticVectorTest, OverAlignedElements) {
    struct alignas(64) Line { char c; };
    StaticVector<Line, 4> v;
    v.try_push_back(Line{'x'});
    v.try_push_back(Line{'y'});
    EXPECT_EQ(reinterpret_cast<std::uintptr_t>(&v[0]) % 64, 0u);
    EXPECT_EQ(reinterpret_cast<std::uintptr_t>(&v[1]) % 64, 0u);
}
