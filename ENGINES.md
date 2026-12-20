# Building a service separately from a mini app

Most developers only need the [service guide](SERVICES.md) and [Allocation](examples/allocation). A mini app can build its own interface, query authorized connections and request changes for review. Its signed package contains the manifest, frontend and backend. A user can also install a personal package after reviewing the warning and permissions.

The [Argo](https://github.com/simonerom/Wollie-App-Argo/tree/main/service) and [Portfolio](https://github.com/simonerom/Wollie-App-Portfolio/tree/main/service) repositories also include the privileged implementations of their services. Service authors can build and test these offline without a Wollie checkout. An operator must review and integrate each service with the server. Installing a mini app never installs a privileged service.

## Reproduce the service build

Install this SDK in an isolated Python environment. In the app repository run the following commands with Node 22.13 or later and Python 3.13 or later. Review the repository before running its build or tests.

```sh
cd service
npm ci --ignore-scripts
npm test
npm run build
python -m pip install pydantic==2.13.4
python -m unittest -v test_policy test_adapter
python -m wollie_sdk.engine_check dist
```

The check reads files as data. It compares the declared resources, selection, reads, writes, chat access and schema with the local SDK catalog and recomputes all three digests. A matching local build alone cannot establish authorship. Operators must compare the complete contract with their reviewed copy, pin the release version and digests independently and authenticate the server distribution. A developer can supply a local catalog with `--catalog` for offline testing.

## Trusted interface

- `service.mjs` exports the service ID, API and runtime factory. The runtime declares its module, scoped routes and Cloud operation filter. The host supplies authenticated context, clock, scoped store and approved transports.
- `policy.py` validates inputs and projects responses. Credentials and raw provider identifiers stay outside the mini app.
- `adapter.py` exports `bind(host, policy)`. The host supplies permission, identity, persistence, approval and transport functions. The result declares the resource and operation sets and provides connection choices, reads, proposal preparation and authorization checks. Services may require additional trusted hooks for final approval and credentials. See each adapter and its fixture for the exact bindings.
- `release.json` declares the contract, API, version and digests. The host must refuse unknown or changed components. Only an operator-reviewed server update may replace them.

A server component runs with server privileges. Never load a component from a mini app, a user-supplied path, a chat message or an unreviewed download. Keep irreversible actions behind host confirmation and verify the resulting state before reporting success.
