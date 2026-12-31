# What are these?

These scenes are created via a dump of the state of my Hue bridge, and then cleaned up to remove things I don't want in each scene.

I'm a visual person. To create a scene I walk around the house with my phone, and set up things in the Hue app the way I want. When I'm done, I come back to my laptop, dump the state of the bridge into a file, and clean it up to make a scene.

I largely don't touch these by paw, they're mostly generated for a specific visual look that I am after.

## Native Zigbee scenes

See the [scene compiler guide](../zigbee2mqtt/README.md) for the full
workflow, including verification, dashboard controls and rollback.

To change the fade, edit the number on **line two** of the scene YAML.
For example, [Good Morning](good_morning.yaml) starts with

```yaml
# Zigbee scene ID 12 for house_scenes on each bridge
# Fade seconds: 15
```

Use whole seconds, or 0 for instant. Ask an agent to recompile, deploy
and verify the scene after editing. This duration controls the dimmable
Zigbee entries and the HA transition request. Separate effects keep their
own timing. Preserve both lines when regenerating a scene.

The first line assigns a stable ID to each Detail View scene and names its target group.
Use the same ID when updating each participating light on each bridge.
Reserve IDs 1–9 for local scenes such as Bedroom Full and Bedroom Night.
IDs 10–26 are assigned. Before expanding the range, check existing entries,
device capacity and the compiler's header validation. A comment alone
doesn't install a scene on the lights.

Indoor scenes use group 40 on the participating bridges. At Sunrise, At Sunset
and Sleepy Time use group 2 on West. Good Morning fades over 15 seconds
and Low Key over 20 seconds. The other native scenes use two seconds.
Use `script.<slug>_scene` for synchronized
playback. Direct `scene.*` calls still use HA's per-device path.

The Low Key lantern automation in HA listens for the script and for a
scene 11 recall on z2m-a. It starts the orange candle effect separately
because a native scene only captured a still frame on the test bulb.

### Updating a scene

To try a look before deploying, save your YAML and ask “Preview Low Key in
the family room.” Save each edit and say “Preview again.” For quicker
feedback, ask for an instant preview. [Live preview](../zigbee2mqtt/README.md#live-preview)
changes the selected Zigbee and approved HA lights until the next lighting command. When
ready, ask the agent to deploy the scene.

1. Edit the source YAML here. From the repo root, run
   `python3 zigbee2mqtt/preview_house.py > /tmp/house-preview.json` with
   PyYAML installed. This only previews the changes.
2. Compare the inventory with the current group members and endpoints.
   The broken Office Filing Cabinet Light is excluded. Both family-room
   floor lamp bulbs use the same HA entity. The two Inovelli controls stay
   with HA, along with the Z-Wave lights and other non-Zigbee devices.
3. Check the existing slot and publish changed `scene_add` payloads individually
   without retain. Read back power, level, color and transition on each device.
   If a device was dropped from a scene, clear its old managed entry for that
   scene only. Leave the room groups and paddle bindings intact.
4. Compare `proposed_script` with `scripts.yaml`. Update the HA portion for
   any changed non-native targets, validate the configuration, then reload
   scripts when idle. Keep Normal Evening's two follow-up effects.
5. Finish each deployment with `python3 zigbee2mqtt/inspect_scenes.py --post-deploy`.
   Review the [whole-house report](../zigbee2mqtt/README.md#scene-inspector)
   and include its HTML link in the deployment summary.

## Scene automations in Home Assistant

Edit automations in the live HA UI. The stable IDs below also identify their
traces. Before changing a scene, audit **both callers and listeners**.
Check script actions, direct scene calls, state triggers, MQTT recalls,
templates and helpers. A compiled script can finish without touching the
original scene entity. Verify one trigger per activation in the traces.
A reload must never start music.

| Automation ID | Behavior |
| --- | --- |
| `bunnys_room_play_music_on_goodnight`, `kitchen_music_compiled_cleanup` | Play the existing local tracks on Goodnight and Kitchen Cleanup. Both accept script starts and fresh direct scene activations. |
| `kitchen_zwave_house_scenes` | Kitchen controller node 30, central scene class 91. Up calls Normal Evening, down Kitchen Cleanup, double down Goodnight. |
| `family_clock_scene_controls`, `family_clock_display_recovery` | Low Key dims Clocky, Movie Time hides it, Normal Evening, Good Morning and Lazy Afternoon brighten it. Restore the display after eight hours off. |
| `house_movie_time_announcement` | Wait five seconds before the family room announcement. |
| `house_wled_scene_candles` | Low Key and Bedtime select each WLED's named candle preset. Normal Evening, Good Morning, Lazy Afternoon, Movie Time, Away from Home and Goodnight fade them off over ten seconds. |
| `bathroom_vanity_low_key` | After 15 seconds, start candle mode with the bedroom lanterns’ orange XY `[0.64, 0.345]`. Wait up to five seconds for all six bulbs to report the effect and color, then set brightness 25 separately. Sending brightness with the effect can reset it to 68. |
| `outside_scene_schedule` | Run At Sunset 20 minutes before sunset, Sleepy Time at 22:30 and At Sunrise 20 minutes after sunrise. Keep the original phone notifications. |
| `outside_scene_fireplace` | At Sunset starts the maple effect after 15 seconds. Sleepy Time starts four effects after five seconds, then restores both patios to 38, the front door to 43 and maple to 100. Keep those levels aligned with the YAML. |
| `outside_motion_scene_boost` | Control the seven lights in `scene.carport_motion` during the dim period. See below. |

The presence and school-night automations already call the scripts.
Keep the previous two disabled carport automations off. At migration,
six WLED controllers had a matching preset with brightness 19, effect 88
and palette 69. Each preset controls its own fade-in. Check the left
nightstand and workshop presets when those controllers return. The right
nightstand maps to `bedroom_candle_2`. Avoid the unavailable duplicate.

### Outdoor motion

From 22:30 until sunrise, use these UniFi Protect detections. Check **device
names** in the registry after camera replacements. Several IDs have old names.

| Camera | Binary sensor suffix |
| --- | --- |
| Front driveway | `driveway_motion` |
| Carport | `g6_bullet_motion_2` and `carport_person_detected_2` (general motion disabled at migration) |
| Front door | `front_door_motion` |
| Pasture | `carport_camera_motion` |
| Back driveway | `g5_pro_motion` |

The `detections_motion` entities report camera settings. Use actual events.
The carport light must be on and below 80 (Sleepy Time sets 48). The
automation marks `input_boolean.outside_motion_boost`, stops the two
overlapping fireplace effects and recalls the seven-light HA scene.
Any active detection keeps the lights bright. All six sensors must report
off continuously for five minutes. If the helper is on and the light is still
above 225, recall `script.sleepy_time_scene`. A minute check covers a missed
timer after reload. Sunrise, turning off the carport light or choosing
another outdoor scene clears the helper. Check the helper and camera states
if a sensor goes unavailable. The shed light belongs to the HA branch and
was unavailable at migration.

### Cutover and recovery

On 2026-12-30, 28 Node-RED nodes were disabled in a changed-nodes deployment.
The remaining timers publish `sensor.outside_lights_status` and
`binary_sensor.sleepy_time_enabled` for display only. HA owns the schedules
and lighting decisions. The private backup is in the Node-RED container at
`/data/.before-ha-scene-migration-20261230.json`. Keep it out of Git.
To roll back a behavior, disable that HA automation first, compare the
current Node-RED revision with the backup and re-enable only its old nodes.
For Kitchen Cleanup, restore the script-only listener before re-enabling
the direct scene listener in Node-RED. Leave unrelated flows intact.

Check live traces at the next scheduled transitions. The isolated HA tests
used simulated detections and intercepted service calls. Check that another
motion event restarts the quiet interval and that manual bright lighting
stays bright. Confirm the kitchen paddle mapping at the wall.
