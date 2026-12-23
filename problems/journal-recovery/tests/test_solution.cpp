#include <gtest/gtest.h>

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <random>
#include <span>
#include <string>
#include <string_view>
#include <vector>

#include "solution.hpp"

namespace {
using Log = std::vector<std::byte>;
using Payloads = std::vector<std::string>;

std::span<const std::byte> bytes(std::string_view s) { return std::as_bytes(std::span(s.data(), s.size())); }

Log make_log(const Payloads& ps) {
    Log log;
    for (const std::string& p : ps) append(log, bytes(p));
    return log;
}

struct Result { Payloads payloads; std::size_t valid; };

// Recovers from an exact-size heap copy, so that ASan sees any over-read.
Result run(std::span<const std::byte> log) {
    const auto copy = std::make_unique<std::byte[]>(log.size());
    std::copy(log.begin(), log.end(), copy.get());
    const Recovered r = recover({copy.get(), log.size()});
    Result out{{}, r.valid_bytes};
    for (auto s : r.records) {
        EXPECT_TRUE(s.empty() || (s.data() >= copy.get() && s.data() + s.size() <= copy.get() + log.size()));
        std::string p;
        for (std::byte b : s) p.push_back(static_cast<char>(b));
        out.payloads.push_back(p);
    }
    return out;
}
}  // namespace

TEST(Journal, CrcCheckValues) {
    EXPECT_EQ(crc32(bytes("123456789")), 0xCBF43926u);
    EXPECT_EQ(crc32({}), 0u);
    EXPECT_EQ(crc32(bytes("a")), 0xE8B7BE43u);
}

TEST(Journal, RecordLayout) {
    const Log log = make_log({"AB"});
    ASSERT_EQ(log.size(), 10u);
    const std::uint32_t c = crc32(bytes("AB"));
    const Log want{std::byte{2}, std::byte{0}, std::byte{0}, std::byte{0},
                   std::byte(c & 0xff), std::byte((c >> 8) & 0xff), std::byte((c >> 16) & 0xff), std::byte(c >> 24),
                   std::byte{'A'}, std::byte{'B'}};
    EXPECT_EQ(log, want);
}

TEST(Journal, RoundTrip) {
    const Payloads ps{"first", "", std::string(70'000, 'x'), "last"};
    const Log log = make_log(ps);
    const Result r = run(log);
    EXPECT_EQ(r.payloads, ps);
    EXPECT_EQ(r.valid, log.size());
}

TEST(Journal, EmptyLog) {
    const Result r = run({});
    EXPECT_TRUE(r.payloads.empty());
    EXPECT_EQ(r.valid, 0u);
}

TEST(Journal, EveryPossibleCut) {
    const Payloads ps{"one", "", "three"};
    const Log log = make_log(ps);
    const std::vector<std::size_t> ends{0, 11, 19, 32};
    ASSERT_EQ(log.size(), ends.back());
    for (std::size_t cut = 0; cut <= log.size(); ++cut) {
        std::size_t n = 0;
        while (n + 1 < ends.size() && ends[n + 1] <= cut) ++n;
        const Result r = run(std::span(log).first(cut));
        ASSERT_EQ(r.valid, ends[n]) << "cut at " << cut;
        ASSERT_EQ(r.payloads, Payloads(ps.begin(), ps.begin() + static_cast<std::ptrdiff_t>(n))) << "cut at " << cut;
    }
}

TEST(Journal, StopsAtDamagedRecord) {
    Log log = make_log({"good", "damaged", "also good"});
    log[12 + 8] ^= std::byte{1};
    const Result r = run(log);
    EXPECT_EQ(r.payloads, (Payloads{"good"}));
    EXPECT_EQ(r.valid, 12u);
}

TEST(Journal, GarbageLengths) {
    for (int fill : {0xff, 0x7f, 0x80}) {
        Log log = make_log({"ok"});
        const std::size_t good = log.size();
        log.insert(log.end(), 9, static_cast<std::byte>(fill));
        const Result r = run(log);
        EXPECT_EQ(r.payloads, (Payloads{"ok"}));
        EXPECT_EQ(r.valid, good);
    }
}

TEST(Journal, ZeroFilledTail) {
    // Filesystems often leave zeros after a crash. Eight zero bytes decode as a
    // valid empty record: length 0 and crc32 of nothing, which is 0.
    Log log = make_log({"ok"});
    log.insert(log.end(), 20, std::byte{0});
    const Result r = run(log);
    EXPECT_EQ(r.payloads, (Payloads{"ok", "", ""}));
    EXPECT_EQ(r.valid, 26u);
}

TEST(Journal, RandomBytesNeverCrash) {
    std::mt19937 rng(33);
    for (int i = 0; i < 20'000; ++i) {
        Log log(rng() % 40);
        for (std::byte& b : log) b = static_cast<std::byte>(rng() % 3 ? 0u : rng() & 0xffu);
        ASSERT_LE(run(log).valid, log.size());
    }
}
