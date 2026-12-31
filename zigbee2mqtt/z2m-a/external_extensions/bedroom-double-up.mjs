// Group 1 stores Bedroom Full (254) and Bedroom Night (1), both on without color.
// Read the window's cached color before recall, including when the light is off.
const SWITCH = '0x70ac08fffe6bd496';
const WINDOW = '0x0017880106cb1708';
const GROUP = 1;
const scenes = new Map([
    ['up_double', {id: 1, name: 'Bedroom Full'}],
    ['down_double', {id: 2, name: 'Bedroom Night'}],
]);

function colorCommand({color_mode, color_temp, color} = {}) {
    if (color_mode === 'color_temp' && Number.isInteger(color_temp) && color_temp > 0 && color_temp < 65535) {
        return ['moveToColorTemp', {colortemp: color_temp, transtime: 0}];
    }
    const {x, y} = color ?? {};
    if ([x, y].every(v => Number.isFinite(v) && v >= 0 && v <= 1) && x + y > 0 && x + y <= 1.001) {
        return ['moveToColor', {colorx: Math.round(x * 65535), colory: Math.round(y * 65535), transtime: 0}];
    }
}

// Zigbee2MQTT external extension. Listen inside the bridge so no HA automation is required.
// Keep the installed class name so Zigbee2MQTT replaces the original listener on reload.
export default class BedroomDoubleUp {
    constructor(zigbee, mqtt, state, publish, eventBus, enable, restart, add, settings, logger) {
        Object.assign(this, {zigbee, state, eventBus, logger});
    }

    start() {
        this.eventBus.onPublishEntityState(this, ({entity, payload}) => {
            if (entity.ID !== SWITCH) return;
            const scene = scenes.get(payload?.action);
            if (scene) return this.recall(scene);
        });
        this.logger.info('Bedroom Full and Bedroom Night ready for double-tap up and down');
    }

    stop() {
        this.eventBus.removeListeners(this);
    }

    async recall(scene) {
        if (this.busy) return;
        this.busy = true;
        try {
            const group = this.zigbee.resolveEntity('bedroom_lights');
            if (group?.ID !== GROUP) throw Error('Unexpected bedroom group');
            const windowLight = this.zigbee.resolveEntity(WINDOW);
            const color = windowLight && colorCommand(this.state.get(windowLight));
            await group.zh.command('genScenes', 'recall', {groupid: GROUP, sceneid: scene.id, transitionTime: 0xffff});
            if (color) {
                // Allow bulbs to finish turning on before sending the multicast color command.
                await new Promise(resolve => setTimeout(resolve, 150));
                await group.zh.command('lightingColorCtrl', ...color);
                this.logger.info(scene.name + ' sent with ' + color[0]);
            } else {
                this.logger.info(scene.name + ' sent without color, window color unavailable');
            }
        } catch (error) {
            this.logger.error(scene.name + ' double-tap failed: ' + error.message);
        } finally {
            this.busy = false;
        }
    }
}
