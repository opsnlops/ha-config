# Family room double-taps on z2m-west

The Inovelli Blue Family Room Light Switch (VZM31-SN) is bound on endpoint
2 to `family_room_lights` (group 1) for on/off and level. Preserve those
bindings. [The extension](external_extensions/family-room-double-tap.mjs)
handles only that switch's double taps. It sends one native recall to
group 1 on West. This needs Zigbee2MQTT running and works with HA down.

| Action | Scene | Level |
| --- | --- | ---: |
| `up_double` | 1 • Family Room Full | 254 |
| `down_double` | 2 • Family Room Night | 1 |

Both scenes turn the lights on immediately. They use the fixed warm white
from the bedroom window in [Normal Evening](../../scenes/normal_evening.yaml).
The [bedroom](../z2m-a/README.md) follows its window dynamically. The
family room keeps its warm white even when the window changes color.

The original 13 endpoints are the sofa, TV backlighting, Pink, Purple,
Yellow, Blue, Rabbit, Over Fireplace, Temp Office, Beaky, Bird and both
floor lamp bulbs. Keep fairy lights, window table lights, candles,
bookshelf and plugs outside this action. No HA companion automation is needed.

## Maintenance

1. Check live group 1 membership on West and the target endpoint's
   `genScenes.getSceneMembership`. Preserve group 40 and all house scene
   entries. Confirm slots 1 and 2 are free or already belong to these scenes.
2. Publish each payload separately without retain to
   `z2m-west/<friendly_name>/<endpoint>/set`. The original lamps use
   endpoint 11. For the white-only Bird Light, replace the entire
   `color` property with `"color_temp":382` on both writes, matching
   its Normal Evening setting.

   ```jsonl
   {"scene_add":{"group_id":1,"ID":1,"name":"Family Room Full","state":"ON","brightness":254,"color":{"x":0.455,"y":0.3857},"transition":0}}
   {"scene_add":{"group_id":1,"ID":2,"name":"Family Room Night","state":"ON","brightness":1,"color":{"x":0.455,"y":0.3857},"transition":0}}
   ```

3. Read back both scenes with `genScenes.view`. Check group, scene ID,
   zero transition, on/off (6), level (8) and color (768). Expect XY
   near 29824/25277 or about 383 mired for Bird Light.
4. After replacing the switch, check its IEEE address in the extension
   and test fixture. Run `node --test zigbee2mqtt/tests/*.test.mjs` from
   the repo root. Save the matching file in West's external extensions
   editor and verify the code in `z2m-west/bridge/extensions`. Removing
   only this extension stops double-tap handling without disturbing bindings.
