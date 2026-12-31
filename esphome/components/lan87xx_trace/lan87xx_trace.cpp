#include "lan87xx_trace.h"
#include "trace.h"
#include "esphome/core/defines.h"
#include "esp_eth.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include <cstdio>

#ifndef USE_ETHERNET_LAN8720
#error "lan87xx_trace requires the LAN8720 Ethernet configuration"
#endif

namespace esphome::lan87xx_trace {
static portMUX_TYPE lock = portMUX_INITIALIZER_UNLOCKED;
static Trace trace;

static Trace snapshot() {
  portENTER_CRITICAL(&lock);
  const Trace copy = trace;
  portEXIT_CRITICAL(&lock);
  return copy;
}

static esp_err_t read_phy(esp_eth_handle_t handle, uint32_t addr, uint32_t reg, uint32_t *value) {
  esp_eth_mac_t *mac = nullptr;
  const auto result = esp_eth_get_mac_instance(handle, &mac);
  if (result != ESP_OK)
    return result;
  const auto err = mac->read_phy_reg(mac, addr, reg, value);
  const uint32_t ms = esp_timer_get_time() / 1000;
  portENTER_CRITICAL(&lock);
  const bool dropped = trace.observe(reg, err == ESP_OK ? *value : 0, err, ms);
  portEXIT_CRITICAL(&lock);
  if (dropped) {
    // Read non-clearing status and identity directly, outside the lock.
    // Never resample latch-low BMSR or the read-to-clear interrupt source.
    auto sample = [&](uint32_t index) -> int {
      uint32_t raw;
      return mac->read_phy_reg(mac, addr, index, &raw) == ESP_OK ? int(raw & 0xffff) : -1;
    };
    const int mode = sample(17);
    const int special = sample(31);
    const int id1 = sample(2);
    const int id2 = sample(3);
    portENTER_CRITICAL(&lock);
    trace.mode = mode;
    trace.special = special;
    trace.id1 = id1;
    trace.id2 = id2;
    portEXIT_CRITICAL(&lock);
  }
  return err;
}

// Install IDF's custom register reader only for this firmware. IDF copies
// the config fields during install. Leave any existing custom reader intact.
extern "C" esp_err_t __real_esp_eth_driver_install(const esp_eth_config_t *, esp_eth_handle_t *);
extern "C" esp_err_t __wrap_esp_eth_driver_install(const esp_eth_config_t *config, esp_eth_handle_t *out) {
  if (!config || config->read_phy_reg)
    return __real_esp_eth_driver_install(config, out);
  auto traced = *config;
  traced.read_phy_reg = read_phy;
  return __real_esp_eth_driver_install(&traced, out);
}

std::string status() {
  const auto t = snapshot();
  char buf[224];
  snprintf(buf, sizeof(buf),
           "polls=%lu drops=%lu BMSR=%04x BMCR=%04x ANLPAR=%04x lastUpPSCSR=%04x "
           "MDIO_errors=%lu last_reg=%lu err=%d at=%lums",
           (unsigned long) t.polls, (unsigned long) t.drops, t.current.status, t.current.control,
           t.current.partner, t.speed, (unsigned long) t.errors, (unsigned long) t.error_reg,
           t.error_code, (unsigned long) t.error_ms);
  return buf;
}

static std::string hex_reg(int value) {
  if (value < 0)
    return "????";
  char buf[5];
  snprintf(buf, sizeof(buf), "%04x", unsigned(value) & 0xffff);
  return buf;
}

std::string last_drop() {
  const auto t = snapshot();
  if (!t.drops)
    return "None since boot";
  char buf[224];
  snprintf(buf, sizeof(buf),
           "#%lu at=%lums BMSR=%04x->%04x BMCR=%04x ANLPAR=%04x MCSR=%s energy=%s PSCSR=%04x->%s ID=%s%s",
           (unsigned long) t.drops, (unsigned long) t.down_ms, t.before, t.down.status, t.down.control,
           t.down.partner, hex_reg(t.mode).c_str(), t.mode < 0 || t.mode == 0xffff ? "?" : (t.mode & 2 ? "on" : "off"),
           t.prior_speed, hex_reg(t.special).c_str(), hex_reg(t.id1).c_str(), hex_reg(t.id2).c_str());
  return buf;
}

std::string recovery() {
  const auto t = snapshot();
  if (!t.drops)
    return "None since boot";
  char buf[160];
  if (!t.current.up()) {
    snprintf(buf, sizeof(buf), "#%lu down_polls=%lu pending", (unsigned long) t.drops, (unsigned long) t.down_polls);
  } else {
    snprintf(buf, sizeof(buf), "#%lu down_polls=%lu up_after=%lums BMSR=%04x BMCR=%04x ANLPAR=%04x PSCSR=%s",
             (unsigned long) t.drops, (unsigned long) t.down_polls, (unsigned long) t.recovery_ms,
             t.recovered.status, t.recovered.control, t.recovered.partner, hex_reg(t.waiting_speed ? -1 : t.recovery_speed).c_str());
  }
  return buf;
}
}  // namespace esphome::lan87xx_trace
