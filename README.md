# April's Home Automation Config

This is my config for [Home Assistant](https://www.home-assistant.io)!

We're an Apple household, so be sure and check out the HomeKit config!

## Lighting scenes

The [scene compiler guide](zigbee2mqtt/README.md) explains how I keep the
look of each scene in YAML and start the lights together across three
Zigbee networks. The [Detail View](https://home.opsnlops.io/detail-view/home)
controls run all 17 compiled scripts. Home Assistant handles the
[scene automations](scenes/README.md), including music and outdoor lighting.

## Hardware Used

### Server

An arm64 server running Debian Trixie

### Zigbee

I use [TubesZB](https://www.tubeszb.com) Zigbee Coordinators — three of them, all PoE, and I keep them up to date with the latest version of ESPHome. Two are CC2652 based and one is EFR32/MGM24.

Most of the lights are [Philips Hue](https://www.philips-hue.com) bulbs.

### Z-Wave

I use a [Home Assistant Connect ZWA-2](https://www.home-assistant.io/connectzwa-2/) as the Z-Wave controller.

There's a healthy mix of Zooz and Inovelli Z-Wave devices, along with some others.

### ESPHome

My current efforts are on getting more and more devices moved to ESPHome! I use generic ESP32 boards, [Shelly 1 Relays](https://shelly.cloud/products/shelly-1-smart-home-automation-relay/), lots of Sonoff S31 plugs, Athom smart plugs, and a few [Apollo Automation](https://apolloautomation.com) MSR-2 sensors.
