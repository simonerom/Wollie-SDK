# Connecting a service to a mini app

This preview introduces `mini/connector-v1` for one OAuth provider per package. Use it for read access to a service that has no built-in Wollie adapter. A developer can build the package entirely in this repository. A server operator reviews the service separately. The owner then approves the package and authorizes each account through Wollie.

## Run the weather example

Follow [the lab setup](MINI_LAB.md) first. Use the local SDK checkout and a working Docker installation.

```sh
python -m wollie_sdk.mini_cli check examples/weather
python -m wollie_sdk.mini_cli preview examples/weather --out weather.html
python -m wollie_sdk.mini_cli pack examples/weather --out weather.wollie
```

Open the HTML file to see the sample forecast. [The example](examples/weather) uses fictional domains. No login, live service or Wollie source checkout is required. The preview loads responses from `fixtures.json`, validates the query and projects each response before the backend can read it. Extra fields in the forecast never reach the page. The fixtures stay outside the package.

## Write a connector

Start with the three application files in the example. Edit the [manifest](examples/weather/manifest.json) and use only public information. Never put secrets in package files or fixtures.

- Set `connector.contract` to `connector/v1`. Give the provider a stable identifier and a three-part connector version. Bump that version when changing the policy and bump the app version for each new artifact.
- Declare a public OAuth client using authorization code with PKCE S256. Use an HTTPS issuer origin, fixed authorization and token endpoints, and a registered HTTPS callback controlled by the trusted host. The callback must include exactly `code`, `state` and `iss`. The client and provider must support this profile. Scopes are a sorted, unique list equal to the union of the operations' scopes. Avoid broad permissions, especially write scopes.
- Each of up to 12 named routes specifies a fixed HTTPS GET endpoint on a single resource host. Use a simple path without query, port, user information, fragment or placeholders. Give each route the exact scopes needed. Mirror every route as an operation with the same name in `reads`.
- Declare up to six required query fields. A `slug` accepts 1–100 ASCII letters, digits, hyphens or underscores. Use `integer` for whole values within ±2147483647 and `boolean` for true or false. Wollie encodes all values.
- Describe the result as an object. List every required field, with nested objects and single-item list schemas up to five levels deep. Supported leaves are `text`, `integer`, `boolean` and `number`. Lists hold up to 500 items and strings up to 4,096 characters. The host drops unlisted fields and rejects missing fields or a type mismatch. The response limit is 256 KiB before projection and 64,000 bytes after it.
- Read data in `backend.js` with `await api.read("forecast", {station: api.input.station})`. The host supplies the chosen account. Treat returned text as untrusted and render it with `textContent`. Never ask users to paste provider credentials into the mini app.

## Review and installation

The check command prints a policy pin consisting of a SHA-256 digest and the sorted token and resource hostnames. The digest covers the complete connector in canonical JSON. A fixture records the same pin to detect drift during offline development. Anyone can calculate this value. It is not proof of approval.

The operator must independently verify provider ownership, redirect control, exact read semantics, minimum scopes, allowed parameters and every projected field, including potentially sensitive data. Reject ambiguous operations and endpoints that accept arbitrary instructions or URLs. A GET request can have side effects. An app signature alone grants no network access.

On a compatible trial host the operator configures `WOLLIE_MINI_RUNTIME=1` and a comma-separated `WOLLIE_MINI_CONNECTORS` list of approved pins. Self-hosted installations use the same policy as Cloud. Cloud additionally requires a managed gateway, a family credential key and the family relay. Removing a pin blocks use when the host reloads its configuration.

The trusted host handles package review, consent, OAuth, account selection and disconnect. It owns the tokens, handles refresh and limits delivery to the selected account. A fresh login creates a new connection. Updating, disabling or restoring the installation requires fresh consent. An interrupted refresh may require a new login. Only synthetic trial clients are covered at this stage. See [interactive chat tools](CHAT.md) and [confirmed changes](CHANGES.md) for the optional contracts. See [scheduled app checks](JOBS.md) for optional recurring reads. Native account setup remains a separate trial.
