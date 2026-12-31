// Single-use Zigbee2MQTT external extension. inspect_scenes.py appends the job.
// No command listener. The only Zigbee operations below are three table queries.
export default class SceneReader {
    constructor(zigbee, mqtt) {
        Object.assign(this, {zigbee, mqtt});
    }

    start() {
        if (Date.now() > job.expires) return;
        this.timer = setTimeout(() => this.run(), 500);
    }

    stop() {
        this.stopped = true;
        clearTimeout(this.timer);
    }

    async query(ep, cluster, command, payload) {
        for (let attempt = 0; ; attempt++) {
            if (this.stopped) throw Error('Stopped');
            try {
                const result = await ep.command(cluster, command, payload, {timeout: 4500});
                if (!result || (result.status != null && result.status !== 0)) {
                    throw Error(command + ' status ' + result?.status);
                }
                return result;
            } catch (err) {
                if (attempt) throw err;
            } finally {
                await new Promise(resolve => setTimeout(resolve, 130));
            }
        }
    }

    async read(target) {
        const {id, name, endpoint, groups, dump} = target;
        const row = {id, name, endpoint, tables: [], errors: []};
        try {
            const device = this.zigbee.resolveEntity(id);
            if (device?.ID !== id || device.name !== name) throw Error('Device identity changed');
            const ep = device.zh.getEndpoint(endpoint);
            const membership = await this.query(ep, 'genGroups', 'getMembership', {groupcount: 0, grouplist: []});
            const ids = membership.grouplist;
            if (!Array.isArray(ids) || ids.length !== membership.groupcount) throw Error('Invalid group membership');
            row.groups = ids;
            const requested = dump ? new Set([0, ...ids, ...Object.keys(groups).map(Number)]) : Object.keys(groups).map(Number);
            for (const groupid of requested) {
                if (this.stopped) break;
                try {
                    const table = await this.query(ep, 'genScenes', 'getSceneMembership', {groupid});
                    if (table.groupid !== groupid || table.status !== 0 ||
                        !Array.isArray(table.scenelist) || table.scenelist.length !== table.scenecount) {
                        throw Error('Invalid scene membership');
                    }
                    table.views = [];
                    row.tables.push(table);
                    for (const sceneid of table.scenelist) {
                        if (!dump && !groups[groupid].includes(sceneid)) continue;
                        if (this.stopped) break;
                        try {
                            const view = await this.query(ep, 'genScenes', 'view', {groupid, sceneid});
                            if (view.status !== 0 || view.groupid !== groupid || view.sceneid !== sceneid) {
                                throw Error('Unexpected view response');
                            }
                            table.views.push(view);
                        } catch (err) {
                            row.errors.push(groupid + '/' + sceneid + ' ' + err.message);
                        }
                    }
                } catch (err) {
                    row.errors.push('Group ' + groupid + ' ' + err.message);
                }
            }
        } catch (err) {
            row.errors.push(err.message);
        }
        return row;
    }

    async run() {
        for (const target of job.targets) {
            if (this.stopped) return;
            const row = await this.read(target);
            if (!this.stopped) await this.mqtt.publish(job.topic, JSON.stringify(row), {retain: false});
        }
    }
}
