# Micro Apps spec, version 1

A micro app is a small web app that runs inside a host app (a wall panel, a phone app) and works with Home Assistant only through the host. The host owns the Home Assistant login. The micro app never sees a token; it asks the host to do things, and the host checks each request against the permissions in the micro app's manifest.

Three parts:

- **The integration** (`custom_components/microapps`) finds installed micro apps, serves their files, and lists them over the websocket.
- **The SDK** (`/microapps/_sdk/microapps-sdk.js`) is what a micro app imports to talk to its host.
- **A host** lists micro apps, opens one full-screen, and answers its requests. The reference host is the GreerHome wall panel and iPhone app.

## Installing

A micro app is a folder with a `manifest.json`. The integration finds folders in two places:

1. `/config/microapps/<folder>/`: drop a folder in, no restart needed.
2. `/config/custom_components/<integration>/microapp/`: an integration can ship its own micro app, so installing the integration (from HACS or by hand) installs the app too.

If two folders use the same `id`, the one in `/config/microapps` wins.

There is no install screen. The list is read fresh on every `microapps/list` call.

## Manifest

```json
{
  "manifest_version": 1,
  "id": "eave-lights",
  "name": "Eave Lights",
  "version": "0.1.0",
  "description": "Design looks for the permanent outdoor lights.",
  "entry": "index.html",
  "icon": "icon.svg",
  "requires": { "integrations": ["aidot_plus"] },
  "permissions": {
    "entities": ["light.eave_*", "select.eave_*"],
    "services": ["aidot_plus.*", "light.turn_on", "light.turn_off"],
    "websocket": ["aidot_plus/devices"]
  }
}
```

| Key | Required | Meaning |
| --- | --- | --- |
| `manifest_version` | yes | `1`. |
| `id` | yes | Lowercase letters, digits and dashes, 2 to 40 characters. Unique across installed apps. Part of the URL. |
| `name` | yes | Tile title, up to 40 characters. |
| `version` | yes | The app's own version, any string up to 20 characters. |
| `description` | no | One line for the tile, up to 120 characters. |
| `entry` | no | Page to open, relative to the folder. Default `index.html`. |
| `icon` | no | Image for the tile, relative to the folder. SVG recommended. |
| `requires.integrations` | no | Integration domains that must be loaded. If one isn't, the list marks the app `available: false` with the missing domains, and hosts show it greyed with the reason. |
| `permissions` | no | What the app may do. Anything not granted is refused. Missing means nothing. |

### Permissions

Each list holds patterns. `*` matches any run of characters, nothing else is special.

- `entities`: entity IDs the app can read (`get_states`, `subscribe_entities`) and target in service calls.
- `services`: `domain.service` names the app can call. Every entity the call targets (`entity_id` in `data` or `target`) must also match `entities`. A call that targets areas, devices or labels is refused, because the host can't check what they expand to. A call with no target is allowed only when the service pattern grants it.
- `websocket`: message `type`s the app can send with `ws`. Use this for an integration's own commands (`aidot_plus/devices`). Core commands that read or change everything (`get_states`, `call_service`, `subscribe_events`, `auth/*`, `config/*`) are refused even if listed.

Grant the least that works. The host shows nothing at install time; the manifest is the contract.

## Serving

`GET /microapps/<id>/<path>` serves the app's files. No login is needed, because iframes and web views can't send one, so **a micro app folder must not contain secrets**: it is as public as `/config/www`. Paths can't leave the app's folder. Responses send `Cache-Control: no-cache` with an `ETag`, so updates show up on the next open, and `Access-Control-Allow-Origin: *`, because a sandboxed frame has an opaque origin and loads module scripts in CORS mode.

`GET /microapps/_sdk/microapps-sdk.js` serves the SDK that matches the installed integration.

## Listing

Websocket `{"type": "microapps/list"}`, any signed-in user:

```json
[
  {
    "id": "eave-lights",
    "name": "Eave Lights",
    "version": "0.1.0",
    "description": "Design looks for the permanent outdoor lights.",
    "url": "/microapps/eave-lights/index.html",
    "icon_url": "/microapps/eave-lights/icon.svg",
    "permissions": { "entities": ["light.eave_*"], "services": ["aidot_plus.*"], "websocket": [] },
    "available": true,
    "missing": [],
    "source": "integration:aidot_plus"
  }
]
```

Apps are sorted by name. A folder with a bad manifest is skipped and logged, never listed.

## Opening

The host opens `url` (joined to the Home Assistant base URL it already uses) full-screen:

- **Web hosts** use `<iframe sandbox="allow-scripts allow-forms allow-modals">` without `allow-same-origin`. The app gets an opaque origin, so it can't read the host's storage or cookies, and `localStorage` isn't available; use the SDK's storage instead.
- **Native hosts** use a web view with no Home Assistant credentials. Home Assistant uses bearer tokens, not cookies, so the page has no way to reach the API on its own.

A host gives the app a way back (a close button or gesture) that the app can't cover.

## Messages

JSON objects, sent with `postMessage` (web) or the web view's message channel (native). Every message has `"microapps": 1`.

### Requests (app to host)

`{"microapps": 1, "id": 7, "type": "call_service", ...fields}`. `id` is a number the app picks, unique among its open requests. The host answers each request once:

- `{"microapps": 1, "id": 7, "ok": true, "result": ...}`
- `{"microapps": 1, "id": 7, "ok": false, "error": {"code": "not_allowed", "message": "..."}}`

| `type` | Fields | Result |
| --- | --- | --- |
| `hello` | `sdk` (version string) | `{host, app, theme, context}`, see below. Send first. |
| `get_states` | `entity_ids` (optional) | List of state objects (`entity_id`, `state`, `attributes`, `last_changed`) the app may read. |
| `subscribe_entities` | `entity_ids` | `null`. The request's `id` is the subscription. The host sends the current states, then every change, as `entities` events. |
| `unsubscribe` | `subscription` | `null` |
| `call_service` | `domain`, `service`, `data`, `target`, `return_response` | `null`, or the service response when `return_response` is true. |
| `ws` | `message` (object with `type`) | The command's result. |
| `storage_get` | `key` | The stored value or `null`. Per app and per Home Assistant user, kept by the host. |
| `storage_set` | `key`, `value` (JSON, up to 64 KB per app) | `null` |
| `close` | | `null`, then the host closes the app. |
| `haptic` | `style`: `light`, `medium`, `success`, `warning` | `null`. Hosts without haptics ignore it. |
| `activity` | | `null`. The SDK sends it on touches and key presses, at most every 10 seconds, because a host can't see input inside the frame. Hosts with a sleep timer treat it as use. |

Error codes: `not_allowed` (permissions), `bad_request` (malformed), `ha_error` (Home Assistant refused; `message` has its text), `unavailable` (no connection), `unknown_type`.

### Events (host to app)

| `type` | Fields |
| --- | --- |
| `entities` | `subscription`, `states` (object of entity ID to state object, or `null` when an entity is removed) |
| `theme` | `theme`, when the host's look changes |
| `connection` | `connected` (boolean), when the host's Home Assistant connection drops or returns |

### `hello` result

```json
{
  "host": { "name": "GreerHome", "version": "1.4.0", "platform": "ios" },
  "app": { "id": "eave-lights", "version": "0.1.0" },
  "context": { "form": "phone", "insets": { "top": 59, "bottom": 34, "left": 0, "right": 0 }, "locale": "en-US" },
  "theme": {
    "scheme": "light",
    "colors": { "ground": "#f4f6f4", "card": "#ffffff", "ink": "#1c2334", "muted": "#6b7280", "accent": "#2e8f5b", "accent_tint": "#def0e2", "line": "#e5e7eb" },
    "radius": 18,
    "radius_small": 12,
    "font": "system-ui"
  }
}
```

`platform` is `web` or `ios`; `form` is `tablet` or `phone`. The SDK sets the theme as CSS variables on `:root` (`--ma-ground`, `--ma-card`, `--ma-ink`, `--ma-muted`, `--ma-accent`, `--ma-accent-tint`, `--ma-line`, `--ma-radius`, `--ma-radius-small`, `--ma-font`, `--ma-inset-top` and the other insets) and updates them on `theme` events, so an app that uses them matches its host.

## SDK

```js
import { connect } from "/microapps/_sdk/microapps-sdk.js";

const app = await connect();               // hello, theme applied
await app.callService("light", "turn_on", { brightness_pct: 50 }, { entity_id: "light.eave_lights" });
const off = app.subscribeEntities(["light.eave_lights"], (states) => render(states));
const devices = await app.ws({ type: "aidot_plus/devices" });
await app.storage.set("last", { look: "Candy cane" });
app.close();
```

The SDK finds its transport (iframe parent or `window.ReactNativeWebView`), times requests out after 15 seconds, and rejects with an `Error` whose `code` is the error code.

## Versioning

`"microapps": 1` and `manifest_version: 1` change only for breaking changes. New request types, fields and events may be added within version 1; hosts answer unknown types with `unknown_type`, and apps ignore unknown events and fields.
