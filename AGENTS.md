# Working in ha-config

## When April asks you to compile a lighting scene

Use [the scene compiler](zigbee2mqtt/README.md) and check the
[HA automation dependencies](scenes/README.md). If Agent Memory is
available, look up the `ha-config` scene compiler technique
`6b35d2d06c58c33067c95b9c`. The repo instructions also work offline.

Distinguish these requests by what April wants to happen in the house.

| Request | What to do |
| --- | --- |
| Preview or compile | Generate and review the plan for the requested scenes. Make any requested source edits and reconcile their HA scripts. A preview alone leaves the house unchanged. |
| Program, deploy or make a change live | Compile, reconcile with live devices, program and verify the affected entries, then deploy the corresponding HA changes. Follow [Provision and verify](zigbee2mqtt/README.md#provision-and-verify). |
| Activate or test in the house | Invoke the matching `script.<slug>_scene` when requested. This can start music, fans, plugs and effects. A device readback can verify storage without activating anything. |

Honor the scope already given in the conversation. April maintains
`scenes/<slug>.yaml` by hand. Use her working tree, including uncommitted
edits. Preserve the first-line ID and group, script IDs, follow-up actions
and unrelated changes. Never derive a scene from the current room state
unless asked to capture it.

### Compile one scene

From the repo root, use Python 3 with PyYAML and `jq`. Substitute the
requested filename stem for `low_key`. The compiler plans **all** scenes.
Select the requested one explicitly before doing anything with the result.

```sh
set -eu
slug=low_key
python=python3
if [ -x esphome/venv/bin/python ]; then python=esphome/venv/bin/python; fi
work=$(mktemp -d)
"$python" zigbee2mqtt/preview_house.py > "$work/house.json"
jq -e --arg key "${slug}_scene" '.plans[$key] // error("Unknown scene")' \
  "$work/house.json" > "$work/scene.json"
jq '{target_counts, remaining_HA_entities, must_have_no_entry_for_this_slot,
     example: (.proposed_device_entries | to_entries | first)}' "$work/scene.json"
```

1. Inspect `proposed_device_entries` and `proposed_script`. Compare against
   the prior plan if available. A native-only change can leave the script
   identical. A script diff cannot tell you which bulbs need programming.
2. Check the HA-only targets for newly unmapped devices and duplicate
   commands. When updating `scripts.yaml`, edit only the affected sequence
   and preserve its comments and trailing actions. Recompile and run
   `"$python" -B -m unittest discover -s zigbee2mqtt/tests -v` and
   `git diff --check`. Investigate any pre-existing drift separately.
3. For live work, read the deployment checklist before publishing. Confirm
   actual device identities, endpoints, memberships and free slots. Back up
   live entries and HA files. Use individual unretained writes for changed
   endpoints. Group recall is for playback. An omitted light must keep its
   current state. Only remove a stale entry if its ownership is established.
4. Report the scene, group, slot, changes by bridge, HA-only changes,
   readback results and any offline or unresolved targets. State separately
   whether you deployed HA files or activated the scene. If live access is
   missing, finish the offline work and describe exactly what remains.

## Home Assistant conventions

Automations are maintained in the HA UI. Check the live storage dashboards
separately from the YAML panel copies. The server checkout may be stale.
Compare with the running container's config mount before deploying. Keep
tokens, private backups and generated plans out of the repository.
