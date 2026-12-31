// The Inovelli's ordinary on/off and level bindings work independently.
const SWITCH = '0x9035eafffec6f4c6';
const GROUP = 1;
const scenes = new Map([['up_double', 1], ['down_double', 2]]);

export default class FamilyRoomDoubleTap {
    constructor(zigbee, mqtt, state, publish, eventBus, enable, restart, add, settings, logger) {
        Object.assign(this, {zigbee, eventBus, logger});
    }

    start() {
        this.eventBus.onPublishEntityState(this, ({entity, payload}) => {
            if (entity.ID !== SWITCH) return;
            const sceneid = scenes.get(payload?.action);
            if (sceneid) return this.recall(sceneid);
        });
        this.logger.info('Family Room double-tap ready on family_room_lights');
    }

    stop() {
        this.eventBus.removeListeners(this);
    }

    async recall(sceneid) {
        try {
            const group = this.zigbee.resolveEntity('family_room_lights');
            if (group?.ID !== GROUP) throw Error('Unexpected family room group');
            await group.zh.command('genScenes', 'recall', {
                groupid: GROUP, sceneid, transitionTime: 0xffff,
            });
            this.logger.info('Family Room double-tap recalled scene ' + sceneid);
        } catch (error) {
            this.logger.error('Family Room double-tap failed: ' + error.message);
        }
    }
}
