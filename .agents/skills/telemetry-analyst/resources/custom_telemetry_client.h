#pragma once

#include <atomic>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <ostream>
#include <random>
#include <string>
#include <string_view>
#include <utility>

namespace studio::telemetry {

enum class ConsentTier : std::uint8_t {
  StrictlyNecessary = 0,
  ConsentedAnalytics = 1,
};

struct EnvelopeRecord {
  char event_id[37];
  char event_name[64];
  char payload_json[512];
  std::uint64_t event_seq;
  std::uint64_t session_mono_ms;
  std::uint64_t client_ts_ms;
  std::uint8_t priority;
  ConsentTier consent_tier;
};

template <std::size_t CapacityPow2 = 256>
class SpscRingBuffer {
  static_assert((CapacityPow2 & (CapacityPow2 - 1)) == 0 && CapacityPow2 >= 2);

 public:
  bool try_push(const EnvelopeRecord& item) noexcept {
    const std::size_t head = head_.load(std::memory_order_relaxed);
    const std::size_t next = (head + 1) & (CapacityPow2 - 1);
    if (next == tail_.load(std::memory_order_acquire)) {
      dropped_.fetch_add(1, std::memory_order_relaxed);
      return false;
    }
    ring_[head] = item;
    head_.store(next, std::memory_order_release);
    return true;
  }

  bool try_pop(EnvelopeRecord& out) noexcept {
    const std::size_t tail = tail_.load(std::memory_order_relaxed);
    if (tail == head_.load(std::memory_order_acquire)) {
      return false;
    }
    out = ring_[tail];
    tail_.store((tail + 1) & (CapacityPow2 - 1), std::memory_order_release);
    return true;
  }

  void record_drop() noexcept {
    dropped_.fetch_add(1, std::memory_order_relaxed);
  }

  std::uint64_t dropped_total() const noexcept {
    return dropped_.load(std::memory_order_relaxed);
  }

 private:
  EnvelopeRecord ring_[CapacityPow2]{};
  std::atomic<std::size_t> head_{0};
  std::atomic<std::size_t> tail_{0};
  std::atomic<std::uint64_t> dropped_{0};
};

class CustomEngineTelemetryClient {
 public:
  CustomEngineTelemetryClient(
      std::string session_id,
      std::string player_hash,
      std::string build_sha,
      std::string ruleset_rev,
      std::string platform)
      : session_id_(std::move(session_id)),
        player_hash_(std::move(player_hash)),
        build_sha_(std::move(build_sha)),
        ruleset_rev_(std::move(ruleset_rev)),
        platform_(std::move(platform)) {
    std::random_device rd;
    uuid_seed_hi_ = (static_cast<std::uint64_t>(rd()) << 32) ^ static_cast<std::uint64_t>(rd());
    uuid_seed_lo_ = (static_cast<std::uint64_t>(rd()) << 32) ^ static_cast<std::uint64_t>(rd());
  }

  void set_analytics_consent(bool granted) noexcept {
    analytics_consent_.store(granted, std::memory_order_release);
  }

  bool enqueue(
      std::string_view event_name,
      std::string_view payload_json,
      std::uint64_t session_mono_ms,
      std::uint64_t client_ts_ms,
      std::uint8_t priority = 1,
      ConsentTier tier = ConsentTier::ConsentedAnalytics) noexcept {
    if (tier == ConsentTier::ConsentedAnalytics &&
        !analytics_consent_.load(std::memory_order_acquire)) {
      return false;
    }
    if (priority > 2 || !is_valid_event_name(event_name)) {
      buffer_.record_drop();
      return false;
    }
    const std::string_view effective_payload = payload_json.empty() ? std::string_view("{}") : payload_json;
    if (!is_safe_inline_json_object(effective_payload, sizeof(EnvelopeRecord::payload_json) - 1)) {
      buffer_.record_drop();
      return false;
    }

    EnvelopeRecord rec{};
    std::memcpy(rec.event_name, event_name.data(), event_name.size());
    rec.event_name[event_name.size()] = '\0';

    std::memcpy(rec.payload_json, effective_payload.data(), effective_payload.size());
    rec.payload_json[effective_payload.size()] = '\0';

    const std::uint64_t seq = next_seq_.fetch_add(1, std::memory_order_relaxed);
    format_uuid_v4(rec.event_id, seq);
    rec.event_seq = seq;
    rec.session_mono_ms = session_mono_ms;
    rec.client_ts_ms = client_ts_ms;
    rec.priority = priority;
    rec.consent_tier = tier;
    return buffer_.try_push(rec);
  }

  std::size_t flush_to_jsonl_file(const std::string& spool_path, std::uint64_t batch_sent_mono_ms) {
    std::ofstream out(spool_path, std::ios::out | std::ios::app);
    if (!out.is_open()) return 0;
    return flush_to_stream(out, batch_sent_mono_ms);
  }

  std::size_t flush_to_stream(std::ostream& out, std::uint64_t batch_sent_mono_ms) {
    std::size_t flushed = 0;
    EnvelopeRecord rec{};
    while (buffer_.try_pop(rec)) {
      if (rec.consent_tier == ConsentTier::ConsentedAnalytics &&
          !analytics_consent_.load(std::memory_order_acquire)) {
        continue;
      }
      const char* tier_str = rec.consent_tier == ConsentTier::StrictlyNecessary
                                 ? "strictly_necessary"
                                 : "consented_analytics";
      out << "{\"schema_version\":\"1.0.0\",\"engine\":\"custom\",\"event_id\":\"";
      write_json_escaped(out, rec.event_id);
      out << "\",\"event_name\":\"";
      write_json_escaped(out, rec.event_name);
      out << "\",\"session_id\":\"";
      write_json_escaped(out, session_id_);
      out << "\",\"player_hash\":\"";
      write_json_escaped(out, player_hash_);
      out << "\",\"event_seq\":" << rec.event_seq
          << ",\"session_mono_ms\":" << rec.session_mono_ms
          << ",\"batch_sent_mono_ms\":" << batch_sent_mono_ms
          << ",\"client_ts_ms\":" << rec.client_ts_ms
          << ",\"build_sha\":\"";
      write_json_escaped(out, build_sha_);
      out << "\",\"platform\":\"";
      write_json_escaped(out, platform_);
      out << "\",\"ruleset_rev\":\"";
      write_json_escaped(out, ruleset_rev_);
      out << "\",\"consent_tier\":\"" << tier_str << "\""
          << ",\"source_trust\":\"c2s_unattested\""
          << ",\"priority\":" << static_cast<unsigned>(rec.priority)
          << ",\"client_dropped_events_total\":" << buffer_.dropped_total()
          << ",\"payload\":" << rec.payload_json
          << "}\n";
      if (!out.flush()) {
        buffer_.record_drop();
        break;
      }
      ++flushed;
    }
    return flushed;
  }

  static bool is_safe_inline_json_object(std::string_view text, std::size_t max_len) noexcept {
    if (text.size() < 2 || text.size() > max_len) {
      return false;
    }
    if (text.front() != '{' || text.back() != '}') {
      return false;
    }
    for (unsigned char c : text) {
      if (c < 0x20) {
        return false;
      }
    }
    if (!is_valid_utf8(text)) {
      return false;
    }
    std::size_t pos = 0;
    return parse_json_object(text, pos, 0) && pos == text.size();
  }

 private:
  static constexpr std::size_t kMaxJsonDepth = 32;

  static bool is_valid_utf8(std::string_view text) noexcept {
    std::size_t i = 0;
    const std::size_t n = text.size();
    while (i < n) {
      const unsigned char c0 = static_cast<unsigned char>(text[i]);
      if (c0 < 0x80) {
        ++i;
      } else if (c0 >= 0xc2 && c0 <= 0xdf) {
        if (i + 1 >= n) {
          return false;
        }
        const unsigned char c1 = static_cast<unsigned char>(text[i + 1]);
        if ((c1 & 0xc0) != 0x80) {
          return false;
        }
        i += 2;
      } else if (c0 >= 0xe0 && c0 <= 0xef) {
        if (i + 2 >= n) {
          return false;
        }
        const unsigned char c1 = static_cast<unsigned char>(text[i + 1]);
        const unsigned char c2 = static_cast<unsigned char>(text[i + 2]);
        if ((c1 & 0xc0) != 0x80 || (c2 & 0xc0) != 0x80) {
          return false;
        }
        if ((c0 == 0xe0 && c1 < 0xa0) || (c0 == 0xed && c1 >= 0xa0)) {
          return false;
        }
        i += 3;
      } else if (c0 >= 0xf0 && c0 <= 0xf4) {
        if (i + 3 >= n) {
          return false;
        }
        const unsigned char c1 = static_cast<unsigned char>(text[i + 1]);
        const unsigned char c2 = static_cast<unsigned char>(text[i + 2]);
        const unsigned char c3 = static_cast<unsigned char>(text[i + 3]);
        if ((c1 & 0xc0) != 0x80 || (c2 & 0xc0) != 0x80 || (c3 & 0xc0) != 0x80) {
          return false;
        }
        if ((c0 == 0xf0 && c1 < 0x90) || (c0 == 0xf4 && c1 >= 0x90)) {
          return false;
        }
        i += 4;
      } else {
        return false;
      }
    }
    return true;
  }

  static bool is_valid_event_name(std::string_view event_name) noexcept {
    if (event_name.empty() || event_name.size() >= sizeof(EnvelopeRecord::event_name)) {
      return false;
    }
    for (unsigned char c : event_name) {
      if (c < 0x20 || c == 0x7f) {
        return false;
      }
    }
    return is_valid_utf8(event_name);
  }

  static std::uint64_t splitmix64(std::uint64_t x) noexcept {
    x += 0x9e3779b97f4a7c15ULL;
    x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL;
    x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL;
    return x ^ (x >> 31);
  }

  static void write_hex_digits(char* dst, std::uint64_t value, std::size_t count) noexcept {
    static constexpr char kHex[] = "0123456789abcdef";
    for (std::size_t idx = count; idx > 0; --idx) {
      dst[idx - 1] = kHex[value & 0x0fULL];
      value >>= 4;
    }
  }

  void format_uuid_v4(char (&out)[37], std::uint64_t seq) const noexcept {
    std::uint64_t hi = splitmix64(uuid_seed_hi_ ^ seq);
    std::uint64_t lo = splitmix64(uuid_seed_lo_ ^ (seq * 0x9e3779b97f4a7c15ULL + 1ULL));
    hi = (hi & 0xffffffffffff0fffULL) | 0x0000000000004000ULL;
    lo = (lo & 0x3fffffffffffffffULL) | 0x8000000000000000ULL;
    write_hex_digits(out + 0, hi >> 32, 8);
    out[8] = '-';
    write_hex_digits(out + 9, hi >> 16, 4);
    out[13] = '-';
    write_hex_digits(out + 14, hi, 4);
    out[18] = '-';
    write_hex_digits(out + 19, lo >> 48, 4);
    out[23] = '-';
    write_hex_digits(out + 24, lo, 12);
    out[36] = '\0';
  }

  static bool is_hex_digit(char c) noexcept {
    return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
  }

  static void skip_spaces(std::string_view text, std::size_t& pos) noexcept {
    while (pos < text.size() && text[pos] == ' ') {
      ++pos;
    }
  }

  static bool parse_json_string(std::string_view text, std::size_t& pos) noexcept {
    if (pos >= text.size() || text[pos] != '"') {
      return false;
    }
    ++pos;
    while (pos < text.size()) {
      const unsigned char c = static_cast<unsigned char>(text[pos++]);
      if (c == '"') {
        return true;
      }
      if (c == '\\') {
        if (pos >= text.size()) {
          return false;
        }
        const char esc = text[pos++];
        switch (esc) {
          case '"':
          case '\\':
          case '/':
          case 'b':
          case 'f':
          case 'n':
          case 'r':
          case 't':
            break;
          case 'u':
            if (pos + 4 > text.size()) {
              return false;
            }
            for (std::size_t k = 0; k < 4; ++k) {
              if (!is_hex_digit(text[pos + k])) {
                return false;
              }
            }
            pos += 4;
            break;
          default:
            return false;
        }
      }
    }
    return false;
  }

  static bool parse_json_number(std::string_view text, std::size_t& pos) noexcept {
    if (pos < text.size() && text[pos] == '-') {
      ++pos;
    }
    if (pos >= text.size()) {
      return false;
    }
    if (text[pos] == '0') {
      ++pos;
      if (pos < text.size() && text[pos] >= '0' && text[pos] <= '9') {
        return false;
      }
    } else if (text[pos] >= '1' && text[pos] <= '9') {
      while (pos < text.size() && text[pos] >= '0' && text[pos] <= '9') {
        ++pos;
      }
    } else {
      return false;
    }
    if (pos < text.size() && text[pos] == '.') {
      ++pos;
      if (pos >= text.size() || text[pos] < '0' || text[pos] > '9') {
        return false;
      }
      while (pos < text.size() && text[pos] >= '0' && text[pos] <= '9') {
        ++pos;
      }
    }
    if (pos < text.size() && (text[pos] == 'e' || text[pos] == 'E')) {
      ++pos;
      if (pos < text.size() && (text[pos] == '+' || text[pos] == '-')) {
        ++pos;
      }
      if (pos >= text.size() || text[pos] < '0' || text[pos] > '9') {
        return false;
      }
      while (pos < text.size() && text[pos] >= '0' && text[pos] <= '9') {
        ++pos;
      }
    }
    return true;
  }

  static bool parse_json_value(std::string_view text, std::size_t& pos, std::size_t depth) noexcept {
    if (pos >= text.size()) {
      return false;
    }
    const char c = text[pos];
    if (c == '{') {
      return parse_json_object(text, pos, depth);
    }
    if (c == '[') {
      return parse_json_array(text, pos, depth);
    }
    if (c == '"') {
      return parse_json_string(text, pos);
    }
    if (c == 't') {
      if (text.substr(pos, 4) == "true") {
        pos += 4;
        return true;
      }
      return false;
    }
    if (c == 'f') {
      if (text.substr(pos, 5) == "false") {
        pos += 5;
        return true;
      }
      return false;
    }
    if (c == 'n') {
      if (text.substr(pos, 4) == "null") {
        pos += 4;
        return true;
      }
      return false;
    }
    if (c == '-' || (c >= '0' && c <= '9')) {
      return parse_json_number(text, pos);
    }
    return false;
  }

  static bool parse_json_array(std::string_view text, std::size_t& pos, std::size_t depth) noexcept {
    if (depth >= kMaxJsonDepth || pos >= text.size() || text[pos] != '[') {
      return false;
    }
    ++pos;
    skip_spaces(text, pos);
    if (pos < text.size() && text[pos] == ']') {
      ++pos;
      return true;
    }
    while (pos < text.size()) {
      if (!parse_json_value(text, pos, depth + 1)) {
        return false;
      }
      skip_spaces(text, pos);
      if (pos >= text.size()) {
        return false;
      }
      if (text[pos] == ']') {
        ++pos;
        return true;
      }
      if (text[pos] != ',') {
        return false;
      }
      ++pos;
      skip_spaces(text, pos);
    }
    return false;
  }

  static bool parse_json_object(std::string_view text, std::size_t& pos, std::size_t depth) noexcept {
    if (depth >= kMaxJsonDepth || pos >= text.size() || text[pos] != '{') {
      return false;
    }
    ++pos;
    skip_spaces(text, pos);
    if (pos < text.size() && text[pos] == '}') {
      ++pos;
      return true;
    }
    while (pos < text.size()) {
      if (!parse_json_string(text, pos)) {
        return false;
      }
      skip_spaces(text, pos);
      if (pos >= text.size() || text[pos] != ':') {
        return false;
      }
      ++pos;
      skip_spaces(text, pos);
      if (!parse_json_value(text, pos, depth + 1)) {
        return false;
      }
      skip_spaces(text, pos);
      if (pos >= text.size()) {
        return false;
      }
      if (text[pos] == '}') {
        ++pos;
        return true;
      }
      if (text[pos] != ',') {
        return false;
      }
      ++pos;
      skip_spaces(text, pos);
    }
    return false;
  }

  static void write_json_escaped(std::ostream& out, std::string_view text) {
    static constexpr char kHex[] = "0123456789abcdef";
    for (unsigned char c : text) {
      switch (c) {
        case '"':
          out << "\\\"";
          break;
        case '\\':
          out << "\\\\";
          break;
        case '\b':
          out << "\\b";
          break;
        case '\f':
          out << "\\f";
          break;
        case '\n':
          out << "\\n";
          break;
        case '\r':
          out << "\\r";
          break;
        case '\t':
          out << "\\t";
          break;
        default:
          if (c < 0x20) {
            char buf[6] = {'\\', 'u', '0', '0', kHex[(c >> 4) & 0x0f], kHex[c & 0x0f]};
            out.write(buf, sizeof(buf));
          } else {
            out.put(static_cast<char>(c));
          }
          break;
      }
    }
  }

  std::string session_id_;
  std::string player_hash_;
  std::string build_sha_;
  std::string ruleset_rev_;
  std::string platform_;
  std::uint64_t uuid_seed_hi_{0};
  std::uint64_t uuid_seed_lo_{0};
  std::atomic<bool> analytics_consent_{false};
  std::atomic<std::uint64_t> next_seq_{0};
  SpscRingBuffer<256> buffer_{};
};

}
