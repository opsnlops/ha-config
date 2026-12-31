"""Trace ESP-IDF LAN87xx link checks on the Ethernet coordinator."""

import esphome.codegen as cg
import esphome.config_validation as cv

DEPENDENCIES = ["esp32", "ethernet"]
CONFIG_SCHEMA = cv.Schema({})


async def to_code(config):
    cg.add_build_flag("-Wl,--wrap=esp_eth_driver_install")
