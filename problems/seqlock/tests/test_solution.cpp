#include <gtest/gtest.h>

#include <array>
#include <atomic>
#include <cstdint>
#include <cstring>
#include <thread>
#include <type_traits>
#include <vector>

#include "solution.hpp"

namespace {
struct Quote {
    std::int64_t bid, ask;
    std::uint32_t qty;
    bool operator==(const Quote&) const = default;
};

struct Odd { unsigned char b[13]; };

// Every word holds the same number, so any mix of two writes is visible.
struct Wide {
    std::array<std::uint64_t, 32> w;
};
static_assert(sizeof(Wide) == 256);

Wide wide(std::uint64_t n) {
    Wide x;
    x.w.fill(n);
    return x;
}

bool torn(const Wide& x) {
    for (std::uint64_t v : x.w) if (v != x.w[0]) return true;
    return false;
}
}  // namespace

static_assert(!std::is_copy_constructible_v<SeqLock<int>>);

TEST(SeqLock, InitialValue) {
    SeqLock<Quote> q;
    EXPECT_EQ(q.load(), Quote{});
    Quote out{1, 2, 3};
    EXPECT_TRUE(q.try_load(out));
    EXPECT_EQ(out, Quote{});
}

TEST(SeqLock, StoreThenLoad) {
    SeqLock<Quote> q;
    for (std::int64_t i = 1; i < 100; ++i) {
        const Quote v{i, i + 1, 7};
        q.store(v);
        EXPECT_EQ(q.load(), v);
    }
}

TEST(SeqLock, OddAndSmallSizes) {
    SeqLock<char> c;
    c.store('x');
    EXPECT_EQ(c.load(), 'x');
    SeqLock<Odd> s;
    Odd v{};
    for (int i = 0; i < 13; ++i) v.b[i] = static_cast<unsigned char>(i + 200);
    s.store(v);
    const Odd r = s.load();
    EXPECT_EQ(std::memcmp(r.b, v.b, 13), 0);
}

TEST(SeqLock, ReadersNeverSeeTornOrOlderValues) {
    SeqLock<Wide> lock;
    constexpr std::uint64_t N = 200'000;
    std::atomic<bool> done{false};
    std::atomic<int> bad{0};
    std::vector<std::thread> readers;
    for (int r = 0; r < 3; ++r) {
        readers.emplace_back([&, r] {
            std::uint64_t last = 0;
            while (!done.load(std::memory_order_acquire)) {
                Wide x = wide(last);
                if (r == 0) { if (!lock.try_load(x)) { if (x.w[0] != last || torn(x)) ++bad; continue; } }
                else x = lock.load();
                if (torn(x) || x.w[0] < last) ++bad;
                last = x.w[0];
            }
            if (lock.load().w[0] != N) ++bad;
        });
    }
    for (std::uint64_t i = 1; i <= N; ++i) {
        lock.store(wide(i));
        if (i % 64 == 0) std::this_thread::yield();
    }
    done.store(true, std::memory_order_release);
    for (auto& t : readers) t.join();
    EXPECT_EQ(bad.load(), 0) << "torn value, older value, or modified `out` after a failed try_load";
}
