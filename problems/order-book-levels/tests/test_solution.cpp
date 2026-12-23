#include <gtest/gtest.h>

#include <algorithm>
#include <cstdint>
#include <iterator>
#include <random>
#include <utility>
#include <vector>

#include "solution.hpp"

using gym::Level;
using gym::OrderBook;
using gym::Side;

namespace {
using Levels = std::vector<std::pair<std::int64_t, std::uint64_t>>;

Levels depth(const OrderBook& b, Side s, std::size_t n) {
    Levels out;
    for (const Level& l : b.depth(s, n)) out.emplace_back(l.price, l.qty);
    return out;
}

void expect_best(const OrderBook& b, Side s, std::int64_t price, std::uint64_t qty) {
    const auto l = b.best(s);
    ASSERT_TRUE(l.has_value());
    EXPECT_EQ(l->price, price);
    EXPECT_EQ(l->qty, qty);
}
}  // namespace

TEST(OrderBook, StatementExample) {
    OrderBook b;
    EXPECT_TRUE(b.add_order(1, Side::Buy, 100, 10));
    EXPECT_TRUE(b.add_order(2, Side::Buy, 100, 5));
    EXPECT_TRUE(b.add_order(3, Side::Buy, 99, 7));
    expect_best(b, Side::Buy, 100, 15);
    EXPECT_EQ(b.front_order(Side::Buy), 1u);
    EXPECT_EQ(depth(b, Side::Buy, 5), (Levels{{100, 15}, {99, 7}}));
    EXPECT_TRUE(b.cancel_order(1));
    EXPECT_EQ(b.front_order(Side::Buy), 2u);
    EXPECT_FALSE(b.reduce_order(2, 5));
    EXPECT_TRUE(b.reduce_order(2, 3));
    EXPECT_EQ(b.qty_at(Side::Buy, 100), 3u);
    EXPECT_TRUE(b.cancel_order(2));
    expect_best(b, Side::Buy, 99, 7);
    EXPECT_FALSE(b.add_order(3, Side::Sell, 101, 1));
}

TEST(OrderBook, EmptyBook) {
    OrderBook b;
    for (Side s : {Side::Buy, Side::Sell}) {
        EXPECT_FALSE(b.best(s).has_value());
        EXPECT_FALSE(b.front_order(s).has_value());
        EXPECT_TRUE(b.depth(s, 10).empty());
        EXPECT_EQ(b.qty_at(s, 0), 0u);
    }
    EXPECT_FALSE(b.cancel_order(1));
    EXPECT_FALSE(b.reduce_order(1, 1));
}

TEST(OrderBook, BestIsHighestBuyAndLowestSell) {
    OrderBook b;
    b.add_order(1, Side::Buy, 10, 1);
    b.add_order(2, Side::Buy, 12, 1);
    b.add_order(3, Side::Buy, 11, 1);
    b.add_order(4, Side::Sell, 22, 1);
    b.add_order(5, Side::Sell, 20, 1);
    b.add_order(6, Side::Sell, 21, 1);
    EXPECT_EQ(depth(b, Side::Buy, 2), (Levels{{12, 1}, {11, 1}}));
    EXPECT_EQ(depth(b, Side::Sell, 9), (Levels{{20, 1}, {21, 1}, {22, 1}}));
    EXPECT_TRUE(b.depth(Side::Sell, 0).empty());
}

TEST(OrderBook, RejectedAddChangesNothing) {
    OrderBook b;
    EXPECT_FALSE(b.add_order(1, Side::Buy, 100, 0));
    EXPECT_FALSE(b.best(Side::Buy).has_value());
    EXPECT_TRUE(b.add_order(1, Side::Buy, 100, 4));
    EXPECT_FALSE(b.add_order(1, Side::Buy, 200, 9));
    expect_best(b, Side::Buy, 100, 4);
    EXPECT_EQ(b.qty_at(Side::Buy, 200), 0u);
}

TEST(OrderBook, ReduceBoundsAndPriority) {
    OrderBook b;
    b.add_order(1, Side::Sell, 5, 10);
    b.add_order(2, Side::Sell, 5, 10);
    EXPECT_FALSE(b.reduce_order(1, 0));
    EXPECT_FALSE(b.reduce_order(1, 10));
    EXPECT_FALSE(b.reduce_order(1, 11));
    EXPECT_EQ(b.qty_at(Side::Sell, 5), 20u);
    EXPECT_TRUE(b.reduce_order(1, 1));
    EXPECT_EQ(b.qty_at(Side::Sell, 5), 11u);
    EXPECT_EQ(b.front_order(Side::Sell), 1u);
}

TEST(OrderBook, ReusedIdLosesPriority) {
    OrderBook b;
    b.add_order(1, Side::Buy, 7, 1);
    b.add_order(2, Side::Buy, 7, 1);
    EXPECT_TRUE(b.cancel_order(1));
    EXPECT_FALSE(b.cancel_order(1));
    EXPECT_TRUE(b.add_order(1, Side::Buy, 7, 1));
    EXPECT_EQ(b.front_order(Side::Buy), 2u);
}

TEST(OrderBook, SamePriceOnBothSidesIsIndependent) {
    OrderBook b;
    b.add_order(1, Side::Buy, 50, 3);
    b.add_order(2, Side::Sell, 50, 4);
    EXPECT_EQ(b.qty_at(Side::Buy, 50), 3u);
    EXPECT_EQ(b.qty_at(Side::Sell, 50), 4u);
    b.cancel_order(1);
    EXPECT_FALSE(b.best(Side::Buy).has_value());
    expect_best(b, Side::Sell, 50, 4);
}

TEST(OrderBook, ExtremeValues) {
    OrderBook b;
    b.add_order(UINT64_MAX, Side::Buy, INT64_MIN, UINT32_MAX);
    b.add_order(0, Side::Buy, INT64_MIN, UINT32_MAX);
    b.add_order(5, Side::Buy, INT64_MAX, 1);
    EXPECT_EQ(b.qty_at(Side::Buy, INT64_MIN), 2ull * UINT32_MAX);
    expect_best(b, Side::Buy, INT64_MAX, 1);
    b.cancel_order(5);
    expect_best(b, Side::Buy, INT64_MIN, 2ull * UINT32_MAX);
}

TEST(OrderBook, RandomAgainstNaiveModel) {
    struct Order { std::uint64_t id; Side side; std::int64_t price; std::uint32_t qty; };
    std::vector<Order> model;  // oldest first
    OrderBook b;
    std::mt19937 rng(42);
    for (int step = 0; step < 20'000; ++step) {
        const std::uint64_t id = rng() % 60;
        const auto it = std::find_if(model.begin(), model.end(), [&](const Order& o) { return o.id == id; });
        const auto op = rng() % 4;
        if (op <= 1) {
            const Side side = rng() % 2 ? Side::Buy : Side::Sell;
            const std::int64_t price = static_cast<std::int64_t>(rng() % 9) - 4;
            const auto qty = static_cast<std::uint32_t>(rng() % 5);
            const bool ok = it == model.end() && qty > 0;
            ASSERT_EQ(b.add_order(id, side, price, qty), ok);
            if (ok) model.push_back({id, side, price, qty});
        } else if (op == 2) {
            ASSERT_EQ(b.cancel_order(id), it != model.end());
            if (it != model.end()) model.erase(it);
        } else {
            const auto qty = static_cast<std::uint32_t>(rng() % 5);
            const bool ok = it != model.end() && qty > 0 && qty < it->qty;
            ASSERT_EQ(b.reduce_order(id, qty), ok);
            if (ok) it->qty = qty;
        }
        for (Side side : {Side::Buy, Side::Sell}) {
            Levels want;
            for (std::int64_t p = -4; p <= 4; ++p) {
                std::uint64_t q = 0;
                for (const Order& o : model) if (o.side == side && o.price == p) q += o.qty;
                if (q) want.emplace_back(p, q);
            }
            if (side == Side::Buy) std::reverse(want.begin(), want.end());
            ASSERT_EQ(depth(b, side, 100), want) << "step " << step;
            const auto front = std::find_if(model.begin(), model.end(), [&](const Order& o) {
                return !want.empty() && o.side == side && o.price == want[0].first; });
            ASSERT_EQ(b.front_order(side).has_value(), front != model.end());
            if (front != model.end()) { ASSERT_EQ(*b.front_order(side), front->id) << "step " << step; }
        }
    }
}

TEST(OrderBook, ManyOrdersAtOnePrice) {
    OrderBook b;
    constexpr std::uint64_t N = 200'000;
    for (std::uint64_t i = 0; i < N; ++i) ASSERT_TRUE(b.add_order(i, Side::Buy, 1, 1));
    // Cancel from the back: a linear search inside the level would be quadratic.
    for (std::uint64_t i = N; i-- > 1;) ASSERT_TRUE(b.cancel_order(i));
    EXPECT_EQ(b.front_order(Side::Buy), 0u);
    EXPECT_EQ(b.qty_at(Side::Buy, 1), 1u);
}
