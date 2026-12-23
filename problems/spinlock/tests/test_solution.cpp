#include <gtest/gtest.h>

#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <future>
#include <mutex>
#include <string>
#include <thread>
#include <type_traits>
#include <vector>

#include "solution.hpp"

namespace {
// Fails the test binary quickly instead of hanging until the runner's timeout.
template <typename F>
void with_deadline(F f) {
    auto done = std::async(std::launch::async, f);
    if (done.wait_for(std::chrono::seconds(30)) != std::future_status::ready) {
        std::fputs("deadline exceeded: deadlock or lost unlock?\n", stderr);
        std::_Exit(1);
    }
    done.get();
}

void run_threads(int n, const std::function<void(int)>& body) {
    std::vector<std::thread> ts;
    for (int i = 0; i < n; ++i) ts.emplace_back(body, i);
    for (auto& t : ts) t.join();
}
}  // namespace

static_assert(!std::is_copy_constructible_v<SpinLock>);

TEST(SpinLock, TryLockReportsState) {
    SpinLock m;
    EXPECT_TRUE(m.try_lock());
    EXPECT_FALSE(m.try_lock());
    EXPECT_FALSE(m.try_lock());
    m.unlock();
    EXPECT_TRUE(m.try_lock());
    m.unlock();
}

TEST(SpinLock, WorksWithStandardGuards) {
    SpinLock a, b;
    { std::lock_guard g(a); EXPECT_FALSE(a.try_lock()); }
    { std::unique_lock g(a, std::try_to_lock); EXPECT_TRUE(g.owns_lock()); }
    { std::scoped_lock g(a, b); EXPECT_FALSE(b.try_lock()); }
    EXPECT_TRUE(a.try_lock());
    a.unlock();
}

TEST(SpinLock, CounterUnderContention) {
    with_deadline([] {
        SpinLock m;
        long counter = 0;  // deliberately not atomic
        run_threads(4, [&](int) { for (int i = 0; i < 25'000; ++i) { std::lock_guard g(m); ++counter; } });
        EXPECT_EQ(counter, 100'000);
    });
}

TEST(SpinLock, MoreThreadsThanCores) {
    with_deadline([] {
        SpinLock m;
        long counter = 0;
        run_threads(16, [&](int) { for (int i = 0; i < 500; ++i) { std::lock_guard g(m); ++counter; } });
        EXPECT_EQ(counter, 8'000);
    });
}

TEST(SpinLock, TryLockExcludes) {
    with_deadline([] {
        SpinLock m;
        std::atomic<int> inside{0};
        std::atomic<bool> overlap{false};
        long acquired = 0;  // guarded by m
        run_threads(4, [&](int) {
            for (int i = 0; i < 20'000; ++i) {
                if (!m.try_lock()) continue;
                if (inside.fetch_add(1, std::memory_order_relaxed) != 0) overlap = true;
                ++acquired;
                inside.fetch_sub(1, std::memory_order_relaxed);
                m.unlock();
            }
        });
        EXPECT_FALSE(overlap);
        EXPECT_GT(acquired, 0);
    });
}

TEST(SpinLock, PublishesNonAtomicData) {
    with_deadline([] {
        SpinLock m;
        std::string shared;
        run_threads(2, [&](int id) {
            for (int i = 0; i < 5'000; ++i) {
                std::lock_guard g(m);
                shared.assign(40, static_cast<char>('a' + id));
            }
        });
        EXPECT_TRUE(shared == std::string(40, 'a') || shared == std::string(40, 'b'));
    });
}
