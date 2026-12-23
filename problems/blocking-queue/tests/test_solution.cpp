#include <gtest/gtest.h>

#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <future>
#include <map>
#include <memory>
#include <mutex>
#include <optional>
#include <thread>
#include <utility>
#include <vector>

#include "solution.hpp"

namespace {
using namespace std::chrono_literals;

// Fails the test binary quickly instead of hanging until the runner's timeout.
template <typename F>
void with_deadline(F f) {
    auto done = std::async(std::launch::async, f);
    if (done.wait_for(15s) != std::future_status::ready) {
        std::fputs("deadline exceeded: a thread was never woken up\n", stderr);
        std::_Exit(1);
    }
    done.get();
}
}  // namespace

TEST(BlockingQueue, StatementExample) {
    with_deadline([] {
        BlockingQueue<int> q(2);
        EXPECT_TRUE(q.push(1));
        EXPECT_TRUE(q.push(2));
        EXPECT_EQ(q.size(), 2u);
        q.close();
        EXPECT_FALSE(q.push(3));
        EXPECT_EQ(q.pop(), 1);
        EXPECT_EQ(q.pop(), 2);
        EXPECT_EQ(q.pop(), std::nullopt);
        EXPECT_EQ(q.pop(), std::nullopt);
        q.close();
    });
}

TEST(BlockingQueue, MoveOnly) {
    with_deadline([] {
        BlockingQueue<std::unique_ptr<int>> q(1);
        EXPECT_TRUE(q.push(std::make_unique<int>(5)));
        auto v = q.pop();
        ASSERT_TRUE(v.has_value());
        EXPECT_EQ(**v, 5);
    });
}

TEST(BlockingQueue, PushWaitsForSpace) {
    with_deadline([] {
        BlockingQueue<int> q(1);
        q.push(1);
        std::atomic<bool> pushed{false};
        std::thread t([&] { EXPECT_TRUE(q.push(2)); pushed = true; });
        std::this_thread::sleep_for(50ms);
        EXPECT_FALSE(pushed) << "push must wait while the queue is full";
        EXPECT_EQ(q.pop(), 1);
        EXPECT_EQ(q.pop(), 2);
        t.join();
    });
}

TEST(BlockingQueue, PopWaitsForData) {
    with_deadline([] {
        BlockingQueue<int> q(1);
        std::atomic<bool> popped{false};
        std::thread t([&] { EXPECT_EQ(q.pop(), 7); popped = true; });
        std::this_thread::sleep_for(50ms);
        EXPECT_FALSE(popped);
        q.push(7);
        t.join();
    });
}

TEST(BlockingQueue, CloseWakesAllConsumers) {
    with_deadline([] {
        BlockingQueue<int> q(4);
        std::vector<std::thread> ts;
        for (int i = 0; i < 4; ++i) ts.emplace_back([&] { EXPECT_EQ(q.pop(), std::nullopt); });
        std::this_thread::sleep_for(50ms);
        q.close();
        for (auto& t : ts) t.join();
    });
}

TEST(BlockingQueue, CloseWakesAllProducersAndKeepsAcceptedValues) {
    with_deadline([] {
        BlockingQueue<int> q(1);
        q.push(1);
        std::vector<std::thread> ts;
        for (int i = 0; i < 4; ++i) ts.emplace_back([&] { EXPECT_FALSE(q.push(99)); });
        std::this_thread::sleep_for(50ms);
        q.close();
        for (auto& t : ts) t.join();
        EXPECT_EQ(q.pop(), 1);
        EXPECT_EQ(q.pop(), std::nullopt);
    });
}

TEST(BlockingQueue, SizeMayBeCalledFromAnyThread) {
    with_deadline([] {
        BlockingQueue<int> q(8);
        std::atomic<bool> done{false};
        std::thread observer([&] { while (!done) EXPECT_LE(q.size(), 8u); });
        std::thread consumer([&] { while (q.pop()) {} });
        for (int i = 0; i < 5'000; ++i) q.push(i);
        q.close();
        consumer.join();
        done = true;
        observer.join();
    });
}

TEST(BlockingQueue, ManyToManyDeliversOnceAndInOrder) {
    with_deadline([] {
        constexpr int P = 4, C = 4, N = 5'000;
        for (std::size_t capacity : {std::size_t{1}, std::size_t{16}}) {
            BlockingQueue<std::pair<int, int>> q(capacity);
            std::mutex m;
            std::map<std::pair<int, int>, int> seen;
            std::atomic<bool> disorder{false};
            std::vector<std::thread> producers, consumers;
            for (int p = 0; p < P; ++p)
                producers.emplace_back([&, p] { for (int i = 0; i < N; ++i) ASSERT_TRUE(q.push({p, i})); });
            for (int c = 0; c < C; ++c) {
                consumers.emplace_back([&] {
                    std::vector<int> last(P, -1);
                    std::vector<std::pair<int, int>> mine;
                    while (auto v = q.pop()) {
                        auto& l = last[static_cast<std::size_t>(v->first)];
                        if (v->second <= l) disorder = true;
                        l = v->second;
                        mine.push_back(*v);
                    }
                    std::lock_guard g(m);
                    for (const auto& v : mine) ++seen[v];
                });
            }
            for (auto& t : producers) t.join();
            q.close();
            for (auto& t : consumers) t.join();
            EXPECT_FALSE(disorder);
            ASSERT_EQ(seen.size(), static_cast<std::size_t>(P * N));
            for (const auto& [k, n] : seen) ASSERT_EQ(n, 1);
        }
    });
}
