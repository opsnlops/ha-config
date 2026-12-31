"""HA websocket transport for one-shot, read-only scene queries."""
import json
import os
from pathlib import Path
import ssl
import sys
import time
import uuid
from contextlib import contextmanager

import certifi
from websockets.sync.client import connect


@contextmanager
def connection():
    with connect("wss://" + os.environ["HA_HOSTNAME"] + "/api/websocket",
                 ssl=ssl.create_default_context(cafile=certifi.where()),
                 max_size=12 * 1024 * 1024, open_timeout=10) as ws:
        if json.loads(ws.recv(timeout=8))["type"] != "auth_required":
            raise RuntimeError("Unexpected HA handshake")
        ws.send(json.dumps(dict(type="auth", access_token=os.environ["HA_TOKEN"])))
        if json.loads(ws.recv(timeout=8))["type"] != "auth_ok":
            raise RuntimeError("HA authentication failed")
        yield HA(ws)


class HA:
    def __init__(self, ws):
        self.ws = ws
        self.serial = 0
        self.messages = {}

    def send(self, method, **data):
        self.serial += 1
        self.ws.send(json.dumps(dict(id=self.serial, type=method, **data)))
        return self.serial

    def receive(self, deadline):
        if time.monotonic() >= deadline:
            raise TimeoutError("Timed out waiting for Home Assistant")
        msg = json.loads(self.ws.recv(timeout=max(.01, deadline - time.monotonic())))
        if msg["type"] == "event":
            event = msg["event"]
            self.messages.setdefault(event["topic"], []).append(json.loads(event["payload"]))
        elif not msg.get("success"):
            raise RuntimeError(str(msg.get("error", "HA request failed"))[:240])
        return msg

    def call(self, method, **data):
        key = self.send(method, **data)
        end = time.monotonic() + 15
        while True:
            msg = self.receive(end)
            if msg["id"] == key and msg["type"] == "result":
                return msg["result"]

    def listen(self, topic):
        if topic not in self.messages:
            self.messages[topic] = []
            self.call("mqtt/subscribe", topic=topic)

    def next(self, topic, timeout=12):
        end = time.monotonic() + timeout
        while not self.messages[topic]:
            self.receive(end)
        return self.messages[topic].pop(0)

    def retained(self, topic):
        self.listen(topic)
        return self.next(topic)

    def extension(self, bridge, name, code=None):
        topic = bridge + "/bridge/extensions"
        self.listen(topic)
        self.messages[topic].clear()
        action = "remove" if code is None else "save"
        payload = dict(name=name, transaction=uuid.uuid4().hex)
        if code is not None:
            payload["code"] = code
        self.call("call_service", domain="mqtt", service="publish", service_data={
            "topic": f"{bridge}/bridge/request/extension/{action}",
            "payload": json.dumps(payload), "retain": False})
        end = time.monotonic() + 15
        while time.monotonic() < end:
            extensions = self.next(topic, end - time.monotonic())
            match = next((x for x in extensions if x["name"] == name), None)
            if code is None and match is None:
                return
            if code is not None and match and match["code"].strip() == code.strip():
                return
        raise TimeoutError("Extension " + action + " not confirmed")


def scan(ha, bridge, targets):
    """Yield only responses matching this run and endpoint. Always remove our own extension."""
    if not targets:
        return
    token = uuid.uuid4().hex
    name = f"scene-inspector-{token}.mjs"
    topic = "scene_inspector/" + token
    full = bridge + "/" + topic
    job = dict(topic=topic, targets=targets, expires=int(time.time() * 1000) + 120000)
    code = Path(__file__).with_name("scene-reader.mjs").read_text()
    code = code.replace("class SceneReader", "class SceneReader" + token)
    code += "\nconst job = " + json.dumps(job) + ";\n"
    ha.listen(full)
    print(f"{bridge} · {len(targets)} endpoints · {name}", file=sys.stderr, flush=True)
    try:
        ha.extension(bridge, name, code)
        for target in targets:
            row = ha.next(full, timeout=120)
            if any(row.get(k) != target[k] for k in ("id", "name", "endpoint")):
                raise RuntimeError("Mismatched endpoint response")
            yield {**row, "model": target.get("model")}
    finally:
        try:
            ha.extension(bridge, name)
        except Exception:
            try:
                with connection() as fresh:
                    if any(x["name"] == name for x in fresh.retained(bridge + "/bridge/extensions")):
                        fresh.extension(bridge, name)
            except Exception as err:
                raise RuntimeError(f"Verify removal of {name} on {bridge}") from err
