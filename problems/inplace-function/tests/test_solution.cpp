#include <gtest/gtest.h>

#include <array>
#include <functional>
#include <memory>
#include <string>
#include <type_traits>
#include <utility>

#include "solution.hpp"

namespace {
struct Probe {  // counts live callables
    static inline int live = 0;
    int id;
    explicit Probe(int i) : id(i) { ++live; }
    Probe(Probe&& o) noexcept : id(std::exchange(o.id, -1)) { ++live; }
    Probe(const Probe&) = delete;
    ~Probe() { --live; }
    int operator()(int x) { return id + x; }
};

int twice(int x) { return 2 * x; }

struct InplaceFunctionTest : testing::Test {
    void SetUp() override { Probe::live = 0; }
    void TearDown() override { EXPECT_EQ(Probe::live, 0) << "callable leaked or destroyed twice"; }
};
using IntFn = InplaceFunction<int(int)>;
}  // namespace

static_assert(!std::is_copy_constructible_v<IntFn>);
static_assert(std::is_nothrow_move_constructible_v<IntFn> && std::is_nothrow_move_assignable_v<IntFn>);

TEST_F(InplaceFunctionTest, StatementExample) {
    int hits = 0;
    InplaceFunction<void(int)> f = [&hits](int n) { hits += n; };
    f(3);
    EXPECT_EQ(hits, 3);
    auto g = std::move(f);
    EXPECT_FALSE(f);  // NOLINT: specified by the statement
    g(4);
    EXPECT_EQ(hits, 7);
    f = nullptr;
    EXPECT_FALSE(f);
}

TEST_F(InplaceFunctionTest, EmptyThrows) {
    IntFn f;
    EXPECT_FALSE(f);
    EXPECT_THROW(f(1), std::bad_function_call);
    IntFn g = nullptr;
    EXPECT_THROW(g(1), std::bad_function_call);
    IntFn h = std::move(f);
    EXPECT_FALSE(h);
}

TEST_F(InplaceFunctionTest, FunctionPointer) {
    IntFn f = &twice;
    EXPECT_EQ(f(21), 42);
    IntFn g = twice;
    EXPECT_EQ(g(4), 8);
}

TEST_F(InplaceFunctionTest, MutableState) {
    InplaceFunction<int()> f = [n = 0]() mutable { return ++n; };
    f();
    f();
    EXPECT_EQ(f(), 3);
    auto g = std::move(f);
    EXPECT_EQ(g(), 4) << "state must travel with the move";
}

TEST_F(InplaceFunctionTest, DestroysExactlyOnce) {
    { IntFn f = Probe(1); EXPECT_EQ(Probe::live, 1); EXPECT_EQ(f(1), 2); }
    EXPECT_EQ(Probe::live, 0);
    IntFn a = Probe(10);
    IntFn b = Probe(20);
    b = std::move(a);
    EXPECT_EQ(Probe::live, 1);
    EXPECT_FALSE(a);  // NOLINT
    EXPECT_EQ(b(1), 11);
    b = Probe(30);
    EXPECT_EQ(Probe::live, 1);
    EXPECT_EQ(b(1), 31);
    b = nullptr;
    EXPECT_EQ(Probe::live, 0);
}

TEST_F(InplaceFunctionTest, SelfMove) {
    IntFn f = Probe(5);
    IntFn& alias = f;
    f = std::move(alias);
    ASSERT_TRUE(f);
    EXPECT_EQ(f(1), 6);
}

TEST_F(InplaceFunctionTest, MoveOnlyCaptureAndArgument) {
    InplaceFunction<int(std::unique_ptr<int>)> f =
        [p = std::make_unique<int>(5)](std::unique_ptr<int> q) { return *p + *q; };
    auto g = std::move(f);
    EXPECT_EQ(g(std::make_unique<int>(6)), 11);
}

TEST_F(InplaceFunctionTest, ReferencesAreNotCopied) {
    InplaceFunction<int&(int&)> f = [](int& x) -> int& { ++x; return x; };
    int v = 1;
    int& r = f(v);
    EXPECT_EQ(v, 2);
    EXPECT_EQ(&r, &v);
}

TEST_F(InplaceFunctionTest, VoidIgnoresResult) {
    int seen = 0;
    InplaceFunction<void(int)> f = [&seen](int x) { seen = x; return x; };
    f(9);
    EXPECT_EQ(seen, 9);
}

TEST_F(InplaceFunctionTest, FillsWholeCapacity) {
    std::array<char, 64> big{};
    big[63] = 'z';
    InplaceFunction<char(), 64> f = [big] { return big[63]; };
    auto g = std::move(f);
    EXPECT_EQ(g(), 'z');
}

TEST_F(InplaceFunctionTest, NonTrivialCaptureSurvivesMoves) {
    std::string s(100, 'q');
    InplaceFunction<std::size_t()> f = [s] { return s.size(); };
    for (int i = 0; i < 5; ++i) { auto g = std::move(f); f = std::move(g); }
    EXPECT_EQ(f(), 100u);
}
