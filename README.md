# Micro Apps for Home Assistant

Small web apps that run inside a host app (a wall panel, a phone app) and use Home Assistant through it. The host keeps the login; a micro app never sees a token, and every request is checked against the permissions in its manifest.

- **Install a micro app:** drop its folder in `/config/microapps/`, or install an integration that ships one in its `microapp/` folder. No restart, no install screen.
- **Build one:** a `manifest.json` and a web page that imports the SDK:

```js
import { connect } from "/microapps/_sdk/microapps-sdk.js";

const app = await connect();
app.subscribeEntities(["light.porch"], (states) => render(states));
await app.callService("light", "turn_on", { brightness_pct: 60 }, { entity_id: "light.porch" });
```

- **Host one:** call `microapps/list` over the websocket, open an app's `url` in a sandboxed iframe or web view, and answer its messages.

Spec: [docs/spec.md](docs/spec.md). Example: [examples/hello](examples/hello).

## Install the integration

HACS > Custom repositories > add this repo as an Integration > Download, restart, then Settings > Devices & services > Add integration > Micro Apps.

## Develop

```bash
uv venv -p 3.13 .venv && . .venv/bin/activate && uv pip install -r requirements-test.txt
scripts/verify.sh
```

MIT licensed.
