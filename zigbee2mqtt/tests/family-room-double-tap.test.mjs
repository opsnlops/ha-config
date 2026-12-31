import test from 'node:test';
import assert from 'node:assert/strict';
import FamilyRoomDoubleTap from '../z2m-west/external_extensions/family-room-double-tap.mjs';

const paddle = {ID: '0x9035eafffec6f4c6'};

function setup(id = 1) {
    const calls = [], errors = [];
    const group = {ID: id, zh: {command: (...args) => calls.push(args)}};
    const bus = {
        onPublishEntityState(owner, fn) { this.handler = fn; },
        removeListeners() { delete this.handler; },
    };
    const ext = new FamilyRoomDoubleTap(
        {resolveEntity: key => key === 'family_room_lights' ? group : undefined},
        null, null, null, bus, null, null, null, null,
        {info() {}, error: msg => errors.push(msg)},
    );
    ext.start();
    return {calls, errors, bus, ext};
}

test('each family room double tap sends one local scene recall', async () => {
    const {calls, errors, bus} = setup();
    for (const action of ['up_double', 'down_double']) {
        await bus.handler({entity: paddle, payload: {action}});
    }
    assert.deepEqual(errors, []);
    assert.deepEqual(calls, [1, 2].map(sceneid =>
        ['genScenes', 'recall', {groupid: 1, sceneid, transitionTime: 65535}]));
});

test('ignores single taps, holds, cached actions, and other devices', async () => {
    const {calls, bus, ext} = setup();
    for (const action of ['up_single', 'down_single', 'up_held', 'down_release', 'config_double']) {
        await bus.handler({entity: paddle, payload: {action}});
    }
    await bus.handler({entity: paddle, payload: {}, message: {action: 'up_double'}});
    await bus.handler({entity: {ID: 'other'}, payload: {action: 'down_double'}});
    assert.deepEqual(calls, []);
    ext.stop();
    assert.equal(bus.handler, undefined);
});

test('refuses an unexpected group ID', async () => {
    const {calls, errors, bus} = setup(40);
    await bus.handler({entity: paddle, payload: {action: 'up_double'}});
    assert.deepEqual(calls, []);
    assert.match(errors[0], /Unexpected family room group/);
});
