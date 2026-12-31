import test from 'node:test';
import assert from 'node:assert/strict';
import BedroomDoubleUp from '../z2m-a/external_extensions/bedroom-double-up.mjs';

const scene = ['genScenes', 'recall', {groupid: 1, sceneid: 1, transitionTime: 65535}];
const press = {entity: {ID: '0x70ac08fffe6bd496'}, payload: {action: 'up_double'}};

function setup(state) {
    const calls = [];
    const group = {ID: 1, zh: {command: (...args) => calls.push(args)}};
    const entities = {bedroom_lights: group, '0x0017880106cb1708': {state}};
    const bus = {
        onPublishEntityState(owner, fn) { this.handler = fn; },
        removeListeners() { delete this.handler; },
    };
    const extension = new BedroomDoubleUp(
        {resolveEntity: key => entities[key]}, null, {get: entity => entity.state}, null,
        bus, null, null, null, null, {info() {}, warn() {}, error: assert.fail},
    );
    extension.start();
    return {bus, calls, extension};
}

test('reads the latest window color on each tap, including while off', async () => {
    const state = {state: 'OFF', color_mode: 'xy', color: {x: 0.4550698100251774, y: 0.3856870374608988}};
    const {bus, calls} = setup(state);
    await bus.handler(press);
    Object.assign(state, {color_mode: 'color_temp', color_temp: 370});
    await bus.handler(press);
    assert.deepEqual(calls, [
        scene, ['lightingColorCtrl', 'moveToColor', {colorx: 29823, colory: 25276, transtime: 0}],
        scene, ['lightingColorCtrl', 'moveToColorTemp', {colortemp: 370, transtime: 0}],
    ]);
});

test('double-tap down recalls Bedroom Night, then matches the window just like up', async () => {
    const down = {...press, payload: {action: 'down_double'}};
    const night = ['genScenes', 'recall', {groupid: 1, sceneid: 2, transitionTime: 65535}];
    const state = {state: 'OFF', color_mode: 'xy', color: {x: 0.4, y: 0.2}};
    const {bus, calls} = setup(state);
    await bus.handler(down);
    Object.assign(state, {color_mode: 'color_temp', color_temp: 450});
    await bus.handler(down);
    assert.deepEqual(calls, [
        night, ['lightingColorCtrl', 'moveToColor', {colorx: 26214, colory: 13107, transtime: 0}],
        night, ['lightingColorCtrl', 'moveToColorTemp', {colortemp: 450, transtime: 0}],
    ]);
    const noColor = setup({});
    await noColor.bus.handler(down);
    assert.deepEqual(noColor.calls, [night]);
});

test('missing or invalid window color still gives full brightness', async () => {
    for (const state of [{}, {color: {x: null, y: 0.2}}, {color_mode: 'color_temp', color_temp: 0}]) {
        const {bus, calls} = setup(state);
        await bus.handler(press);
        assert.deepEqual(calls, [scene]);
    }
});

test('other switches, single presses and cached messages do nothing', async () => {
    const {bus, calls, extension} = setup({});
    await bus.handler({...press, entity: {ID: 'another'}});
    for (const action of ['up_single', 'down_single', 'down_held', 'down_release']) {
        await bus.handler({...press, payload: {action}});
    }
    await bus.handler({...press, payload: {}, message: press.payload});
    assert.deepEqual(calls, []);
    extension.stop();
    assert.equal(bus.handler, undefined);
});
