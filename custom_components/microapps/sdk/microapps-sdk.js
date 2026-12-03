// Micro Apps SDK, protocol version 1. No dependencies.
// Spec: https://github.com/BrysonGreer95/ha-microapps/blob/main/docs/spec.md

export const SDK_VERSION = "1.0.0";
const PROTOCOL = 1;
const DEFAULT_TIMEOUT = 15000;
const ACTIVITY_EVERY = 10000;

export class MicroAppError extends Error {
  constructor(code, message) {
    super(message || code);
    this.name = "MicroAppError";
    this.code = code;
  }
}

function findTransport(win) {
  const rn = win.ReactNativeWebView;
  if (rn && typeof rn.postMessage === "function") {
    return { native: true, send: (msg) => rn.postMessage(JSON.stringify(msg)) };
  }
  if (win.parent && win.parent !== win) {
    return { native: false, send: (msg) => win.parent.postMessage(msg, "*") };
  }
  return null;
}

const THEME_VARS = {
  ground: "--ma-ground",
  card: "--ma-card",
  ink: "--ma-ink",
  muted: "--ma-muted",
  accent: "--ma-accent",
  accent_tint: "--ma-accent-tint",
  line: "--ma-line",
};

export function applyTheme(theme, context, root) {
  if (!root || !root.style) return;
  const style = root.style;
  const colors = (theme && theme.colors) || {};
  for (const [key, name] of Object.entries(THEME_VARS)) {
    if (typeof colors[key] === "string") style.setProperty(name, colors[key]);
  }
  if (theme && typeof theme.radius === "number") style.setProperty("--ma-radius", `${theme.radius}px`);
  if (theme && typeof theme.radius_small === "number") style.setProperty("--ma-radius-small", `${theme.radius_small}px`);
  if (theme && typeof theme.font === "string") style.setProperty("--ma-font", theme.font);
  if (theme && theme.scheme) {
    style.setProperty("color-scheme", theme.scheme);
    root.dataset && (root.dataset.scheme = theme.scheme);
  }
  const insets = (context && context.insets) || {};
  for (const side of ["top", "right", "bottom", "left"]) {
    style.setProperty(`--ma-inset-${side}`, `${Number(insets[side]) || 0}px`);
  }
}

/**
 * Connect to the host. Resolves once the host answers hello, with the theme applied.
 * Options: { timeout, window, applyTheme }.
 */
export async function connect(options = {}) {
  const win = options.window || globalThis.window;
  const timeout = options.timeout || DEFAULT_TIMEOUT;
  const transport = win && findTransport(win);
  if (!transport) throw new MicroAppError("no_host", "Open this from a Micro Apps host app.");

  let nextId = 1;
  const pending = new Map();
  const subscriptions = new Map();
  const listeners = { theme: new Set(), connection: new Set() };

  function onMessage(event) {
    if (!transport.native && event.source !== win.parent) return;
    let msg = event.data;
    if (typeof msg === "string") {
      try {
        msg = JSON.parse(msg);
      } catch {
        return;
      }
    }
    if (!msg || msg.microapps !== PROTOCOL) return;

    if (typeof msg.id === "number" && "ok" in msg) {
      const wait = pending.get(msg.id);
      if (!wait) return;
      pending.delete(msg.id);
      clearTimeout(wait.timer);
      if (msg.ok) wait.resolve(msg.result === undefined ? null : msg.result);
      else {
        const error = msg.error || {};
        wait.reject(new MicroAppError(error.code || "ha_error", error.message));
      }
      return;
    }

    if (msg.type === "entities") {
      const sub = subscriptions.get(msg.subscription);
      if (sub) {
        Object.assign(sub.states, msg.states || {});
        for (const [id, state] of Object.entries(msg.states || {})) if (state === null) delete sub.states[id];
        sub.callback({ ...sub.states }, msg.states || {});
      }
    } else if (msg.type === "theme") {
      app.theme = msg.theme;
      if (options.applyTheme !== false) applyTheme(msg.theme, app.context, win.document && win.document.documentElement);
      for (const cb of listeners.theme) cb(msg.theme);
    } else if (msg.type === "connection") {
      app.connected = Boolean(msg.connected);
      for (const cb of listeners.connection) cb(app.connected);
    }
  }

  win.addEventListener("message", onMessage);
  if (transport.native && win.document) win.document.addEventListener("message", onMessage);

  function request(type, fields = {}, id = nextId++) {
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        pending.delete(id);
        reject(new MicroAppError("timeout", `The host didn't answer ${type}.`));
      }, timeout);
      pending.set(id, { resolve, reject, timer });
      transport.send({ microapps: PROTOCOL, id, type, ...fields });
    });
  }

  const app = {
    host: null,
    app: null,
    context: null,
    theme: null,
    connected: true,

    getStates(entityIds) {
      return request("get_states", entityIds ? { entity_ids: entityIds } : {});
    },

    callService(domain, service, data = {}, target, opts = {}) {
      const fields = { domain, service, data };
      if (target) fields.target = target;
      if (opts.returnResponse) fields.return_response = true;
      return request("call_service", fields);
    },

    /** Calls back with all current states, then on every change. Returns a function that stops it. */
    subscribeEntities(entityIds, callback) {
      const id = nextId++;
      subscriptions.set(id, { states: {}, callback });
      request("subscribe_entities", { entity_ids: entityIds }, id).catch((err) => {
        subscriptions.delete(id);
        if (options.onError) options.onError(err);
      });
      return () => {
        if (!subscriptions.delete(id)) return;
        request("unsubscribe", { subscription: id }).catch(() => {});
      };
    },

    ws(message) {
      return request("ws", { message });
    },

    storage: {
      get: (key) => request("storage_get", { key }),
      set: (key, value) => request("storage_set", { key, value }),
    },

    haptic(style = "light") {
      return request("haptic", { style }).catch(() => null);
    },

    close() {
      return request("close");
    },

    on(event, callback) {
      listeners[event].add(callback);
      return () => listeners[event].delete(callback);
    },
  };

  const hello = await request("hello", { sdk: SDK_VERSION });

  // The host can't see input inside the frame; tell it someone is using the app.
  let lastActivity = 0;
  const onInput = () => {
    const now = Date.now();
    if (now - lastActivity < ACTIVITY_EVERY) return;
    lastActivity = now;
    request("activity").catch(() => {});
  };
  win.addEventListener("pointerdown", onInput, { passive: true });
  win.addEventListener("keydown", onInput, { passive: true });

  app.host = hello.host;
  app.app = hello.app;
  app.context = hello.context;
  app.theme = hello.theme;
  if (options.applyTheme !== false) applyTheme(hello.theme, hello.context, win.document && win.document.documentElement);
  return app;
}
