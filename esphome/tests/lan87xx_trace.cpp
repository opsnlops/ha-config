// Run with c++ -std=c++17 lan87xx_trace.cpp -o /tmp/trace-test && /tmp/trace-test
#include "../components/lan87xx_trace/trace.h"
#include <cassert>

int main() {
  esphome::lan87xx_trace::Trace trace;
  auto poll = [&](uint32_t ms, uint16_t status, uint16_t control = 0x1000) {
    trace.observe(5, 0xc5e1, 0, ms);
    trace.observe(1, status, 0, ms);
    return trace.observe(0, control, 0, ms);
  };
  // Ignore initial reads, startup without carrier and partial/error polls.
  trace.observe(1, 0x782d, 0, 0);
  trace.observe(0, 0, 0, 0);
  assert(trace.polls == 0);
  assert(!poll(100, 0x7809));
  assert(!poll(2100, 0x782d));
  trace.observe(31, 0x1018, 0, 2100);
  trace.observe(5, 0, 0, 3100);
  trace.observe(1, 0, 263, 3100);
  trace.observe(0, 0, 0, 3100);
  assert(trace.errors == 1 && trace.error_reg == 1 && trace.current.up());
  assert(trace.drops == 0 && trace.polls == 2);

  assert(poll(4100, 0x7829));
  assert(!poll(6100, 0x7809));
  assert(!poll(8100, 0x782d));
  trace.observe(31, 0x1014, 0, 8100);
  assert(trace.before == 0x782d && trace.down.status == 0x7829 && trace.down.partner == 0xc5e1);
  assert(trace.prior_speed == 0x1018 && trace.recovery_speed == 0x1014);
  assert(trace.drops == 1 && trace.down_polls == 2 && trace.recovery_ms == 4000);

  // Loopback forces link up. A subsequent single low sample replaces the old drop.
  assert(!poll(10100, 0x7809, 0x4000));
  assert(poll(12100, 0));
  assert(!poll(14100, 0x782d));
  assert(trace.waiting_speed && trace.drops == 2 && trace.down_polls == 1 && trace.recovery_ms == 2000);
}
