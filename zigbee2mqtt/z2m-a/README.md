# Bedroom double-tap on z2m-a

These are local scenes in group 1. The [house scene compiler](../README.md)
uses group 40 on the same lights. Preserve both sets when replacing a bulb.

Double-tap up on the Inovelli door switch for **Bedroom Full** (254) or down
for **Bedroom Night** (1). The Zigbee2MQTT extension handles `up_double` and
`down_double`, recalls the scene on `bedroom_lights` (group 1) and sends the window light’s last
reported XY color or white temperature. The fairy lights only dim. The scene
still works without a cached color. The switch’s direct on/off and dimming
bindings are independent of the extension. Leave the HA automation
`bunnys_room_double_up_match_window` disabled.

The extension lives in `/local/z2m-a/external_extensions/bedroom-double-up.mjs`
on the bridge host. To update it, save the matching file from this directory
in the Zigbee2MQTT external extensions editor. Test locally with
`node --test zigbee2mqtt/tests/bedroom-double-up.test.mjs` from the repo root.

## Adding a light

After adding a light to group 1, install both scenes on its lighting endpoint.
Check that slots 1 and 2 are free or already hold these scenes. Adding a scene
replaces an existing scene with the same IDs. Publish each JSON object separately, without
retain, to `z2m-a/<friendly_name>/<endpoint>/set`.

```jsonl
{"scene_add":{"group_id":1,"ID":1,"name":"Bedroom Full","state":"ON","brightness":254,"transition":0}}
{"scene_add":{"group_id":1,"ID":2,"name":"Bedroom Night","state":"ON","brightness":1,"transition":0}}
```

A successful Zigbee Scenes View response for group 1 should include
cluster 6 with value 1 and cluster 8 with value 254 for scene 1 or 1 for scene 2. Leave color out of the scene
so the extension can match the window at the time of the tap.
