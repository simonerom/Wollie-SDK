# Allocation

This independent mini app displays the share of each priced holding. Drag the threshold to highlight concentration. The filter lives in the page and never changes the profile's portfolio settings. The manual account control sends one proposal to Wollie for review.

## Start with the SDK

From the SDK checkout, install the package in a virtual environment and copy this directory to a separate project. The following commands need only Python 3.11 or later and the SDK.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
cp -R examples/allocation ../my-allocation
cd ../my-allocation
python -m wollie_sdk.mini_cli check . --client 200 --host 0.7.13
python -m wollie_sdk.mini_cli preview . --out Allocation.html
python -m wollie_sdk.mini_cli pack . --out app.wollie
```

Open `Allocation.html` locally. Two of four priced holdings exceed 25%. Raise the threshold to 30% and only one exceeds it. The fixture has two pages, a holding without a price and a watch with zero quantity. Enter a fictional account name and choose **Request review**. The preview shows the proposed fields and leaves the request pending. Reload to reset the demo.

For browser tests install `playwright-core` locally and point `CHROME` to a Chrome executable. The tests exercise 320, 390 and 1200 pixel widths in offline mode.

```sh
npm install --no-save --no-package-lock playwright-core
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" node test_ui.cjs Allocation.html
```

## Publish your own version

1. Choose a new app ID, name and version in `manifest.json`. Keep `service` set to `portfolio`. Choose a subset of the [supported operations](https://github.com/simonerom/Wollie-SDK/blob/main/SERVICES.md#portfolio-operation-reference) and update the `allow` section in `fixtures.json` to match. For a read-only variant, change `writes` to `[]` in both files and remove the manual account request from the summary. The account control hides automatically.
2. Edit the interface in `index.html`. Use `backend.js` for UI read adapters. Chat uses the declared read route directly. Test against fictional data. Keep credentials and personal information out of every source file.
3. Run the checks and pack into a fresh output directory. Only `manifest.json`, `index.html` and `backend.js` enter `app.wollie`.
4. Publish the exact `app.wollie` file as a GitHub Release asset in your public repository. Use a tag matching your manifest version, for example `v1.0.0`. Open **Apps → Discover → Install from GitHub** on a compatible Wollie client and review the repository, requested permissions and unverified publisher warning. Only proceed if you trust the source.
5. For updates keep the repository and app ID stable and increase the version. Preserve access to the profile's service. A new review is required for the new package.

The offline preview grants no live permissions. A running installation needs the Portfolio service, a permitted profile and the user's consent. All proposals use Wollie's own review interface. Check the original account list after approval or an uncertain result before trying again.
