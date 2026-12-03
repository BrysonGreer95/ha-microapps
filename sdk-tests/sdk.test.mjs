// node --test sdk-tests/
import assert from "node:assert/strict";
import { test } from "node:test";
import { connect, MicroAppError } from "../custom_components/microapps/sdk/microapps-sdk.js";

const HELLO = {
  host: { name: "Test", version: "1", platform: "web" },
  app: { id: "demo", version: "0.1.0" },
  context: { form: "phone", insets: { top: 10, bottom: 20, left: 0, right: 0 }, locale: "en-US" },
  theme: { scheme: "light", colors: { accent: "#2e8f5b", ink: "#111111" }, radius: 18, radius_small: 12, font: "system-ui" },
};

/** A fake iframe window whose parent answers like a host. */
function fakeFrame(answer) {
  const win = new EventTarget();
  const props = new Map();
  win.document = { documentElement: { style: { setProperty: (k, v) => props.set(k, v) }, dataset: {} } };
  const sent = [];
  win.parent = {
    postMessage(msg) {
      sent.push(msg);
      const reply = answer(msg, (push) => deliver(push));
      if (reply !== undefined) deliver({ microapps: 1, id: msg.id, ...reply });
    },
  };
  function deliver(data, source = win.parent) {
    queueMicrotask(() => win.dispatchEvent(Object.assign(new Event("message"), { data, source })));
  }
  return { win, sent, props, deliver };
}

function host(extra = {}) {
  return (msg, push) => {
    if (msg.type === "hello") return { ok: true, result: HELLO };
    if (extra[msg.type]) return extra[msg.type](msg, push);
    return { ok: false, error: { code: "unknown_type", message: msg.type } };
  };
}

test("hello applies the theme as CSS variables", async () => {
  const { win, sent, props } = fakeFrame(host());
  const app = await connect({ window: win });
  assert.equal(sent[0].type, "hello");
  assert.equal(sent[0].microapps, 1);
  assert.equal(app.app.id, "demo");
  assert.equal(props.get("--ma-accent"), "#2e8f5b");
  assert.equal(props.get("--ma-radius"), "18px");
  assert.equal(props.get("--ma-inset-bottom"), "20px");
});

test("callService sends domain, service, data and target", async () => {
  const { win, sent } = fakeFrame(host({ call_service: () => ({ ok: true, result: null }) }));
  const app = await connect({ window: win });
  assert.equal(await app.callService("light", "turn_on", { brightness_pct: 40 }, { entity_id: "light.eaves" }), null);
  const call = sent.at(-1);
  assert.deepEqual(
    { domain: call.domain, service: call.service, data: call.data, target: call.target },
    { domain: "light", service: "turn_on", data: { brightness_pct: 40 }, target: { entity_id: "light.eaves" } },
  );
});

test("errors reject with the host's code", async () => {
  const { win } = fakeFrame(host({ ws: () => ({ ok: false, error: { code: "not_allowed", message: "nope" } }) }));
  const app = await connect({ window: win });
  await assert.rejects(app.ws({ type: "get_states" }), (err) => err instanceof MicroAppError && err.code === "not_allowed");
});

test("subscriptions use the request id and merge changes", async () => {
  const seen = [];
  const { win, sent, deliver } = fakeFrame(
    host({
      subscribe_entities: (msg) => {
        queueMicrotask(() => {
          deliver({ microapps: 1, type: "entities", subscription: msg.id, states: { "light.a": { state: "on" }, "light.b": { state: "off" } } });
          deliver({ microapps: 1, type: "entities", subscription: msg.id, states: { "light.b": null } });
        });
        return { ok: true, result: null };
      },
      unsubscribe: () => ({ ok: true, result: null }),
    }),
  );
  const app = await connect({ window: win });
  const stop = app.subscribeEntities(["light.a", "light.b"], (states) => seen.push(Object.keys(states).sort()));
  await new Promise((r) => setTimeout(r, 20));
  assert.deepEqual(seen, [["light.a", "light.b"], ["light.a"]]);
  const subId = sent.find((m) => m.type === "subscribe_entities").id;
  stop();
  assert.equal(sent.at(-1).type, "unsubscribe");
  assert.equal(sent.at(-1).subscription, subId);
});

test("ignores messages from anyone but the parent", async () => {
  const { win, deliver } = fakeFrame((msg) => (msg.type === "hello" ? undefined : undefined));
  const pending = connect({ window: win, timeout: 50 });
  deliver({ microapps: 1, id: 1, ok: true, result: HELLO }, {});
  await assert.rejects(pending, (err) => err.code === "timeout");
});

test("theme events update variables and notify", async () => {
  const { win, props, deliver } = fakeFrame(host());
  const app = await connect({ window: win });
  const got = [];
  app.on("theme", (t) => got.push(t.scheme));
  deliver({ microapps: 1, type: "theme", theme: { scheme: "dark", colors: { accent: "#ffffff" } } });
  await new Promise((r) => setTimeout(r, 5));
  assert.deepEqual(got, ["dark"]);
  assert.equal(props.get("--ma-accent"), "#ffffff");
});

test("React Native web views get JSON strings", async () => {
  const win = new EventTarget();
  win.parent = win;
  win.document = Object.assign(new EventTarget(), { documentElement: { style: { setProperty() {} }, dataset: {} } });
  const sent = [];
  win.ReactNativeWebView = {
    postMessage(text) {
      const msg = JSON.parse(text);
      sent.push(msg);
      queueMicrotask(() =>
        win.document.dispatchEvent(Object.assign(new Event("message"), { data: JSON.stringify({ microapps: 1, id: msg.id, ok: true, result: HELLO }) })),
      );
    },
  };
  const app = await connect({ window: win });
  assert.equal(typeof sent[0], "object");
  assert.equal(app.host.name, "Test");
});

test("no host throws no_host", async () => {
  const win = new EventTarget();
  win.parent = win;
  await assert.rejects(connect({ window: win }), (err) => err.code === "no_host");
});

test("touches report activity, at most every 10 seconds", async () => {
  const { win, sent } = fakeFrame(host({ activity: () => ({ ok: true, result: null }) }));
  await connect({ window: win });
  win.dispatchEvent(new Event("pointerdown"));
  win.dispatchEvent(new Event("pointerdown"));
  win.dispatchEvent(new Event("keydown"));
  assert.equal(sent.filter((m) => m.type === "activity").length, 1);
});
