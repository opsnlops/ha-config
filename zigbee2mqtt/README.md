# House scene compiler

Agents should start with the [single-scene workflow](../AGENTS.md#compile-one-scene)
and check [scene listeners](../scenes/README.md#scene-automations-in-home-assistant).

Keep the look of each scene in [the source YAML](../scenes/). Run
[the compiler](preview_house.py) to translate those settings into a
Zigbee2MQTT payload per endpoint and a proposed Home Assistant (HA) script.
**The compiler only prints a plan.** An operator still needs to check the
live inventory, write and verify the device entries, and deploy script changes.
Editing YAML or reloading HA alone leaves the lights' stored settings unchanged.

## Running a scene

Use the scripts in [scripts.yaml](../scripts.yaml). They send one group
recall on each participating network and run HA's remaining actions in parallel.
The lights begin together even when the fade is long. Each light remembers
its own target, so two lamps can show different colors from the same recall.
The small timing differences between independent networks are expected.

All 17 Detail View controls use `script.<slug>_scene`. The table lists
the number of programmed endpoints on each bridge and entities left to HA.
Dimmable targets fade over two seconds, except for the 20-second Low Key fade.

| ID | Source | A | C | West | HA |
| ---: | --- | ---: | ---: | ---: | ---: |
| 10 | [Normal Evening](../scenes/normal_evening.yaml) | 9 | 28 | 24 | 18 |
| 11 | [Low Key](../scenes/low_key.yaml) | 9 | 28 | 24 | 18 |
| 12 | [Good Morning](../scenes/good_morning.yaml) | 8 | 23 | 24 | 11 |
| 13 | [Lazy Afternoon](../scenes/lazy_afternoon.yaml) | 8 | 6 | 24 | 7 |
| 14 | [At Sunrise](../scenes/at_sunrise.yaml) | 0 | 0 | 13 | 1 |
| 15 | [At Sunset](../scenes/at_sunset.yaml) | 0 | 0 | 13 | 1 |
| 16 | [Away from Home](../scenes/away_from_home.yaml) | 9 | 28 | 24 | 29 |
| 17 | [Clean all the Things](../scenes/clean_all_the_things.yaml) | 8 | 26 | 23 | 15 |
| 18 | [Cooking Time](../scenes/cooking_time.yaml) | 0 | 0 | 11 | 1 |
| 19 | [Goodnight](../scenes/goodnight.yaml) | 9 | 28 | 24 | 29 |
| 20 | [Kitchen Cleanup](../scenes/kitchen_cleanup.yaml) | 0 | 0 | 11 | 1 |
| 21 | [Making Time](../scenes/making_time.yaml) | 0 | 6 | 0 | 4 |
| 22 | [Movie Time](../scenes/movie_time.yaml) | 1 | 7 | 21 | 6 |
| 23 | [Shower Time](../scenes/shower_time.yaml) | 8 | 12 | 0 | 2 |
| 24 | [Sleepy Time](../scenes/sleepy_time.yaml) | 0 | 0 | 13 | 1 |
| 25 | [Up Late](../scenes/up_late.yaml) | 3 | 3 | 5 | 2 |
| 26 | [Work at Home](../scenes/work_at_home.yaml) | 0 | 7 | 11 | 4 |

IDs 1–9 are for local scenes. Check capacity before adding any new IDs.
The [bedroom](z2m-a/README.md) and [family room](z2m-west/README.md) use
group 1, scenes 1 and 2 on separate bridges for double-taps. Indoor
scenes use **group 40** (`house_scenes`). At Sunrise, At Sunset and Sleepy
Time use **group 2** (`outside_lights`) on West, shared with the outdoor
wall switch. Preserve that binding. The group number
selects the recipients. The scene ID selects the stored settings on each
endpoint. A bridge coordinates delivery and the devices retain the entries.

### Dashboard and HomeKit controls

| Entry point | What to check |
| --- | --- |
| Overview, Detail View, Workshop | Use the script rows in the entities card. Each scene should appear once. |
| Kitchen and House | Scene cards call `script.turn_on` on the matching script. |
| Office | Preserve the hold action for more information. |
| Apple Home and Siri | [homekit.yaml](../homekit.yaml) exposes 14 existing script IDs through the non-lights bridge. Keep these IDs stable. |
| Automations | Use the script for synchronized playback. Direct `scene.normal_evening` and `scene.low_key` calls use HA's original per-entity behavior. |

The six live dashboards use HA storage. The three [panel YAML files](../dashboards/)
are separate copies. Check the live Lovelace configs as well as the repo.
Preserve unrelated cards, icons and hold actions. Use a script row or this
tap action on a tile or Mushroom card.

```yaml
entity: script.low_key_scene
tap_action:
  action: perform-action
  perform_action: script.turn_on
  target:
    entity_id: script.low_key_scene
```

HomeKit presents each script as a momentary switch. Turning it on runs
the script. The switch resets and an off command does not reverse the
lighting. Its switch state cannot tell you which look is active. To leave a
scene, run the next one. The full scripts can also operate fans and power
switches. For a lights-only test, limit the HA branch to the intended lights
and check which plugs the group recall will operate.

## Compile and review

From the repository root, use Python 3 with PyYAML. The existing ESPHome
virtual environment also works. The following commands only read the
repo and write a temporary preview. The queries use `jq`.

```sh
plan=$(mktemp)
python3 zigbee2mqtt/preview_house.py > "$plan"
jq '.plans | map_values({target_counts, remaining_HA_entities, must_have_no_entry_for_this_slot})' "$plan"
jq '.plans.low_key_scene.proposed_device_entries["z2m-a/Bedroom Window Light/11/set"]' "$plan"
jq '.plans.low_key_scene.proposed_script' "$plan"
```

1. Edit `scenes/<slug>.yaml`. Preserve the exact first line, for example
   `# Zigbee scene ID 11 for house_scenes on each bridge`. The compiler checks
   the range and duplicate IDs. To add a scene, also register the slug in
   `HOUSE_FILES` and create its `<slug>_scene` script. File order never assigns IDs.
2. Check `INVENTORY` against the HA registry and each bridge's retained
   `bridge/devices` and `bridge/groups`. The snapshot maps an entity to
   one or more names and endpoints. Confirm device identity by IEEE address
   on the live bridge. Recheck after moves, replacements or re-pairing.
   Unknown entities stay with HA. Review that list for accidental omissions.
3. Compare `proposed_device_entries` with the last verified plan and current
   devices. Compare `proposed_script` with the entire script, including follow-up
   effects. The compiler builds a new first action and keeps subsequent actions.
   A previous preview is useful for a diff, but cannot establish what's installed.

### Worked example

Low Key specifies the bedroom window light at HA brightness 180 and XY
`[0.158, 0.05]`. The plan targets `z2m-a/Bedroom Window Light/11/set`.
Here `11` in the topic is the lamp endpoint. The payload's `ID` is the scene.

```json
{
  "scene_add": {
    "group_id": 40, "ID": 11, "name": "Low Key", "transition": 20,
    "state": "ON", "brightness": 179,
    "color": {"x": 0.158, "y": 0.05}
  }
}
```

The compiler converts the HA 1–255 scale to the device 1–254 scale.
It also accepts percentages, XY coordinates, mired color temperatures and
explicit off states. Switches use zero transition. Inspect unsupported
attributes instead of silently dropping them. The live recall is just
`{"scene_recall":11}` on each `<bridge>/house_scenes/set` topic.
Do not send a uniform scene definition to the whole group. That would
overwrite the per-light differences.

## Provision and verify

The original rollout used Zigbee2MQTT 2.14.4. The temporary readback
extensions were removed. There is no persistent programming service.
Use the [Zigbee2MQTT scene operations](https://www.zigbee2mqtt.io/guide/usage/scenes.html)
and check the installed version's command support before a live update.

For live work, identify the active bridges by MQTT base topic and inspect
their retained `bridge/info`, `bridge/devices` and `bridge/groups` messages.
Check the HA container's `/config` mount (previously `/local/ha` on the host).
Use the existing HA connection via `HA_HOSTNAME` and `HA_TOKEN` without
logging credentials. HA's `mqtt.publish` action can send an individual
plan entry. Its `topic` is the full key from `proposed_device_entries`, its
`payload` is the JSON-encoded **value** including the `scene_add` wrapper,
and `retain` is false. The endpoint in the topic may differ from the scene ID.

Establish a readback path before writing. If using a temporary Zigbee2MQTT
extension, use the installed version's endpoint command API. For each
selected endpoint, query `genScenes` command `view` with
`{"groupid":40,"sceneid":11}` for indoor Low Key, substituting the actual
group and slot for other scenes. Record the endpoint identity and device
response, including failures. Remove only the temporary tooling you added.
Keep backups until the deployment is verified. If updating an existing slot
partially fails, the old script already recalls that slot. Restore the changed
entries from backup or explicitly report the mixed state and affected devices.

1. **Preflight.** Confirm group 40 indoors or group 2 outdoors on the intended bridges.
   Check `genGroups.getMembership` and `genScenes.getSceneMembership` on each
   endpoint for actual membership, free space and conflicting entries. A
   missing bridge acknowledgment can hide a successful device join. Reconcile
   the device and bridge before retrying. Preserve other groups and bindings.
2. **Back up and write.** Record current members, previous scene fields and
   live HA config. Only replace entries known to belong to this scene.
   Publish changed `scene_add` messages individually **without retain**.
   Pace writes and retry missing endpoints individually. Avoid competing
   with firmware updates on the same devices.
3. **Handle omissions.** An explicit `OFF` entry switches the device off.
   A device omitted from the scene must keep its current state. Check
   `must_have_no_entry_for_this_slot` for stale records. Remove only the
   specific previously managed group/scene pair on that endpoint. Never
   clear all scenes or remove a device from its wall-switch group.
4. **Read back.** Request `genScenes.view` with the correct group ID (40 or 2) and scene ID.
   Check success, transition and extension fields for on/off (cluster 6),
   level (8) and color (768). Hue may quantize colors or clip to gamut.
   A color temperature may be stored as XY. Investigate larger deviations.
   A bridge log or optimistic HA state alone does not confirm storage.
5. **Deploy.** Keep native endpoints out of `scene.apply` to avoid sending
   duplicate commands. Back up the live file and compare it with the repo
   before editing. Run HA's configuration check, reload scripts while idle,
   then read back the active sequences. Reload HA scenes separately when
   changing the original YAML scenes. Neither reload programs Zigbee devices.
6. **Test.** On an authorized recall, sample one light on each network during
   the fade and read devices again after it ends. Check power, brightness,
   color and fade timing. Verify the HA-only branch separately, especially
   Z-Wave dimmers. Check the actual room for a staggered start.

**Recovery.** If verification fails, keep the previous script in service
or restore its backup. For a temporary fallback, call the original HA scene
with the desired transition. That path can stagger and skips script-only
effects. Restore affected native entries from the last verified payloads
before switching back. There is no automatic fallback on a missed multicast.

## Last verified deployment

On 2026-12-30, 539 entries were verified across 17 scenes. The rollout
included group recalls and sampled lights on each participating network.
See [HA scene automations](../scenes/README.md) for the music, controls,
outdoor schedule, motion behavior and effect checks. The separate Carport
Motion scene still uses its original seven HA targets.

Normal Evening and Low Key each covered 61 endpoints, with 24 on
`z2m-west`, 28 on `z2m-c` and 9 on `z2m-a`. These included 55 dimmable
lights and six plugs. Each script also applied 18 HA entities in parallel.
Recheck these counts whenever group membership changes.

- The family-room floor lamp expands to two bulbs. The broken Office Filing
  Cabinet Light is excluded from both branches. Review the two exclusions
  in the planner if it is repaired. The two multi-endpoint Inovelli controls
  stay in HA. The family-room fairy lights use Z-Wave and reached HA
  brightness 255 in Normal Evening and 21 in Low Key.
- The HA UI automation `automation.bunnys_room_set_lanterns_for_low_key`
  listens for the Low Key script and scene 11 on `z2m-a/house_scenes/set`.
  A Hue test stored one static frame of candlelight. Keep the animation
  separate. Send candle and deep orange XY `[0.64, 0.345]` together, then
  set brightness 41 after effect feedback. The lanterns reported 42.
  Starting candle can reset brightness to 68. The old 15-second delay is gone.
- Normal Evening follows up with the laundry cabinet and workshop strip.
  `script.wled_start_raving` uses `light.turn_on` with Colortwinkles,
  the Rainbow palette select, speed 250, intensity 223 and reverse off.
  The cabinet target is 200. The old `wled.effect` action was unavailable
  and could prevent the workshop Aurora effect from running. The helper
  expects matching entity ID prefixes for the light and its controls.
