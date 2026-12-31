#pragma once

#include <cstdint>

namespace esphome::lan87xx_trace {

struct Poll {
  uint16_t partner{}, status{}, control{};
  bool up() const { return (status & 0x0004) || (control & 0x4000); }  // Link or loopback
};

struct Trace {
  Poll pending{}, current{}, down{}, recovered{};
  uint32_t polls{}, drops{}, down_ms{}, down_polls{}, recovery_ms{};
  uint32_t errors{}, error_ms{}, error_reg{};
  int error_code{};
  uint16_t before{}, speed{}, prior_speed{}, recovery_speed{};
  int mode{-1}, special{-1}, id1{-1}, id2{-1};
  uint8_t expected{5};
  bool waiting_speed{};

  // ESP-IDF 5.5.6 lan87xx_update_link_duplex_speed reads 5, 1, 0 in order,
  // then 31 only on link-up. Discard partial checks (including init reads).
  // Return true once per up -> down transition to request a snapshot.
  bool observe(uint32_t reg, uint16_t value, int error, uint32_t ms) {
    if (error) {
      ++errors;
      error_ms = ms;
      error_reg = reg;
      error_code = error;
      expected = 5;
      return false;
    }
    if (reg == 5) {
      pending.partner = value;
      expected = 1;
    } else if (reg == 1 && expected == 1) {
      pending.status = value;
      expected = 0;
    } else if (reg == 0 && expected == 0) {
      expected = 5;
      pending.control = value;
      const Poll previous = current;
      current = pending;
      ++polls;
      if (current.up()) {
        if (!previous.up() && drops) {
          recovered = current;
          recovery_ms = ms - down_ms;
          waiting_speed = true;
        }
      } else if (previous.up()) {
        ++drops;
        down_ms = ms;
        before = previous.status;
        prior_speed = speed;
        down = current;
        down_polls = 1;
        mode = special = id1 = id2 = -1;
        return true;
      } else if (drops) {
        ++down_polls;
      }
    } else {
      expected = 5;
      if (reg == 31 && current.up()) {
        speed = value;
        if (waiting_speed) {
          recovery_speed = speed;
          waiting_speed = false;
        }
      }
    }
    return false;
  }
};

}  // namespace esphome::lan87xx_trace
