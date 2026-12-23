#include <gtest/gtest.h>

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <random>
#include <span>
#include <string>
#include <vector>

#include "solution.hpp"

namespace {
using Bytes = std::vector<std::byte>;
using Frames = std::vector<std::string>;

void put_header(Bytes& out, std::uint32_t n) {
    for (int shift : {24, 16, 8, 0}) out.push_back(static_cast<std::byte>((n >> shift) & 0xff));
}

Bytes encode(const Frames& frames) {
    Bytes out;
    for (const std::string& f : frames) {
        put_header(out, static_cast<std::uint32_t>(f.size()));
        for (char c : f) out.push_back(static_cast<std::byte>(c));
    }
    return out;
}

// Feeds from an exact-size heap copy that dies afterwards: a kept pointer or an
// over-read is visible to ASan.
bool feed(FrameParser& p, std::span<const std::byte> chunk, Frames& got) {
    const auto copy = std::make_unique<std::byte[]>(chunk.size());
    std::copy(chunk.begin(), chunk.end(), copy.get());
    return p.feed(std::span<const std::byte>(copy.get(), chunk.size()), [&](std::span<const std::byte> f) {
        std::string s;
        for (std::byte b : f) s.push_back(static_cast<char>(b));
        got.push_back(std::move(s));
    });
}
}  // namespace

TEST(FrameParser, StatementExample) {
    FrameParser p(1024);
    Frames got;
    const Bytes all = encode({"hi", ""});
    EXPECT_TRUE(feed(p, std::span(all).first(5), got));
    EXPECT_TRUE(got.empty());
    EXPECT_TRUE(feed(p, std::span(all).subspan(5), got));
    EXPECT_EQ(got, (Frames{"hi", ""}));
    Bytes bad;
    put_header(bad, 0xffffffffu);
    EXPECT_FALSE(feed(p, bad, got));
}

TEST(FrameParser, EverySplitPoint) {
    const Frames want{"alpha", "", "b", "gamma-delta"};
    const Bytes all = encode(want);
    for (std::size_t i = 0; i <= all.size(); ++i) {
        for (std::size_t j = i; j <= all.size(); ++j) {
            FrameParser p(64);
            Frames got;
            ASSERT_TRUE(feed(p, std::span(all).first(i), got));
            ASSERT_TRUE(feed(p, std::span(all).subspan(i, j - i), got));
            ASSERT_TRUE(feed(p, std::span(all).subspan(j), got));
            ASSERT_EQ(got, want) << "split at " << i << ", " << j;
        }
    }
}

TEST(FrameParser, LengthIsBigEndian) {
    const Frames want{std::string(0x0102, 'x')};
    FrameParser p(0x0102);
    Frames got;
    EXPECT_TRUE(feed(p, encode(want), got));
    EXPECT_EQ(got, want);
}

TEST(FrameParser, HeaderWithHighBytes) {
    const Frames want{std::string(200, 'y'), std::string(0x80ff, 'z')};
    FrameParser p(1 << 20);
    Frames got;
    EXPECT_TRUE(feed(p, encode(want), got));
    EXPECT_EQ(got, want);
}

TEST(FrameParser, MaxFrameBoundary) {
    Frames got;
    FrameParser ok(5);
    EXPECT_TRUE(feed(ok, encode({"12345"}), got));
    EXPECT_EQ(got, (Frames{"12345"}));
    got.clear();
    FrameParser bad(5);
    EXPECT_FALSE(feed(bad, encode({"ok", "123456", "late"}), got));
    EXPECT_EQ(got, (Frames{"ok"})) << "frames before the broken one are delivered, later ones are not";
}

TEST(FrameParser, ErrorIsStickyUntilReset) {
    FrameParser p(4);
    Frames got;
    EXPECT_FALSE(feed(p, encode({"12345"}), got));
    EXPECT_FALSE(feed(p, encode({"ok"}), got));
    EXPECT_FALSE(feed(p, {}, got));
    EXPECT_TRUE(got.empty());
    p.reset();
    EXPECT_TRUE(feed(p, encode({"ok"}), got));
    EXPECT_EQ(got, (Frames{"ok"}));
}

TEST(FrameParser, ResetDropsPartialFrame) {
    FrameParser p(64);
    Frames got;
    const Bytes all = encode({"partial"});
    feed(p, std::span(all).first(6), got);
    p.reset();
    EXPECT_TRUE(feed(p, encode({"new"}), got));
    EXPECT_EQ(got, (Frames{"new"}));
}

TEST(FrameParser, ByteByByteIsNotQuadratic) {
    const Frames want{std::string(1'000'000, 'q'), "end"};
    const Bytes all = encode(want);
    FrameParser p(1'000'000);
    Frames got;
    for (const std::byte& b : all)
        ASSERT_TRUE(p.feed(std::span(&b, 1), [&](std::span<const std::byte> f) {
            got.emplace_back(reinterpret_cast<const char*>(f.data()), f.size()); }));
    EXPECT_EQ(got, want);
}

TEST(FrameParser, RandomChunks) {
    std::mt19937 rng(21);
    for (int round = 0; round < 200; ++round) {
        Frames want;
        for (unsigned i = 0; i < 20; ++i) want.emplace_back(rng() % 50, static_cast<char>('a' + i));
        const Bytes all = encode(want);
        FrameParser p(50);
        Frames got;
        for (std::size_t pos = 0; pos < all.size();) {
            const std::size_t n = std::min<std::size_t>(rng() % 90, all.size() - pos);
            ASSERT_TRUE(feed(p, std::span(all).subspan(pos, n), got));
            pos += n;
        }
        ASSERT_EQ(got, want);
    }
}
