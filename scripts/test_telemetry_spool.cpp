#include "../.agents/skills/telemetry-analyst/resources/custom_telemetry_client.h"
#include <sstream>
#include <iostream>
using namespace studio::telemetry;

struct FailingSync : std::stringbuf {
  int sync() override { return -1; }
};

int main() {
  using Client = CustomEngineTelemetryClient;
  for (char c = 0; c < 32; ++c) {
    if (Client::is_safe_inline_json_object(std::string("{\"key\":\"") + c + "\"}", 511)) {
      std::cerr << "raw control accepted\n";
      return 1;
    }
  }
  if (!Client::is_safe_inline_json_object("{\"key\":\"\\n\"}", 511) ||
      Client::is_safe_inline_json_object("{\"a\":1,}", 511)) return 2;
  Client c("s_12345678", "anon_session:s_12345678", "test", "1", "windows");
  c.set_analytics_consent(true);
  if (!c.enqueue("session.resume", "{}", 0, 0) ||
      !c.enqueue("session.resume", "{}", 1, 1, 1, ConsentTier::StrictlyNecessary) ||
      !c.enqueue("session.resume", "{}", 2, 2, 1, ConsentTier::StrictlyNecessary)) return 3;
  c.set_analytics_consent(false);
  if (c.flush_to_jsonl_file("no-such-dir/seg.jsonl", 3) != 0) return 4;
  FailingSync fb;
  std::ostream bad(&fb);
  if (c.flush_to_stream(bad, 3) != 0 || fb.str().empty()) {
    std::cerr << "failed flush reported success\n";
    return 5;
  }
  std::ostringstream good;
  if (c.flush_to_stream(good, 4) != 1 ||
      good.str().find("\"event_seq\":2,") == std::string::npos ||
      good.str().find("\"client_dropped_events_total\":1,") == std::string::npos ||
      good.str().find("consented_analytics") != std::string::npos) return 6;
  std::cout << "failed flush counted, next event intact, 32 controls rejected\n";
}
