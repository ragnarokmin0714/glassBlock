# GlassBlock

A minimal, self-built Chrome ad blocker based on the Manifest V3 `declarativeNetRequest` API, with full **EasyList**, **EasyList China** and **EasyPrivacy** coverage converted to native Chrome rule format. The name says the pitch: like a pane of glass, everything about it is transparent — you can see (and audit) exactly what it does.

The extension code is a few hundred lines with zero dependencies, and filtering is declarative — the browser engine does the matching, not a content script reading your pages. You can audit every line, and nobody can push a malicious update to you.

It holds four permissions, and it is worth knowing exactly what each buys:

| Permission | Why | Scope |
|---|---|---|
| `declarativeNetRequest` | The blocking itself | No page access; rules are evaluated by Chrome |
| `activeTab` | Reading the current tab's hostname, so "Pause on this site" knows which site you mean | Granted only for the tab you are on, only when you click the toolbar icon, and it lapses on navigation |
| `declarativeNetRequestFeedback` | The match counter in the popup | Chrome grants it to unpacked extensions only. Drop it from `manifest.json` if you ever pack this — the popup degrades quietly |
| `storage` | The list of paused sites, for `pause.js` | Local to the extension; no page access |

One content script, `pause.js`, runs on every page: it compares the host name with your paused sites and switches element hiding off on a match. It reads nothing else.

If you would rather not grant `activeTab`, delete it from `manifest.json` and delete the `.site` block from `popup.html`; everything else keeps working.

## File structure

| File | Purpose |
|------|---------|
| `manifest.json` | Extension manifest (permissions, rulesets, content scripts, popup). The `exclude_matches` / `exclude_globs` lists in it are **generated** |
| `rules_easylist.json` | EasyList converted to declarativeNetRequest rules (ads) |
| `rules_easylistchina.json` | EasyList China converted to declarativeNetRequest rules (mainland ad networks) |
| `rules_easyprivacy.json` | EasyPrivacy converted to declarativeNetRequest rules (trackers) |
| `rules_custom.json` | Your own hand-written rules |
| `pause.js` | Content script that switches element hiding off on a paused site |
| `hide-generic.css` | **Generated.** EasyList/EasyList China generic element-hiding rules as plain CSS (~14k selectors) |
| `hide-ads.css` | Hand-written cosmetic filtering, applied to every site |
| `popup.html` / `popup.js` | Toolbar popup with per-ruleset on/off toggles |
| `tools/convert.py` | Converter: Adblock Plus filter syntax → MV3 rule JSON |
| `tools/gen-cosmetic.py` | Generator: generic `##` element-hiding filters → `hide-generic.css` |
| `tools/gen-exemptions.py` | Generator: `$generichide` exceptions → the sites `hide-generic.css` stays off, in `manifest.json` |
| `tools/check-rules.py` | Checks the rule files for anything Chrome would refuse to load |
| `tools/update-lists.sh` | One-command refresh of everything generated from the lists |
| `tools/deploy-timer.sh` | Installs a weekly systemd timer for `update-lists.sh` (units in `tools/systemd/`) |
| `tools/run-tests.sh` | Runs every test, including loading the extension in Chromium |
| `LICENSE` | MIT, for the extension code; see "Licensing and attribution" |
| `CHANGELOG.md` | Version history and release notes |
| `icons/` | Master `icon.svg` plus exported `icon16/48/128.png` used by the manifest |

## Installation

This is an unpacked extension for personal use — no Chrome Web Store required:

1. Open Chrome and navigate to `chrome://extensions`
2. Enable **Developer mode** (top-right toggle)
3. Click **Load unpacked** (top-left)
4. Select this folder (`glassblock/`)
5. Done. The icon appears in the toolbar (it may be tucked into the puzzle-piece menu — pin it if you like)

> **Note:** An unpacked extension is bound to its folder path. Do not move or delete this folder, or the extension will stop working. Chrome may occasionally remind you about developer-mode extensions on startup — click "Keep" to dismiss.

### Verifying it works

Open any ad-heavy news site, press F12 → **Network** tab, and reload. Requests to domains like `doubleclick.net` or `googlesyndication.com` should show up in red as `(blocked:other)`.

## Daily use

- **Toggle rulesets**: click the toolbar icon. Each ruleset (Custom / EasyList / EasyList China / EasyPrivacy) can be enabled or disabled independently and takes effect immediately. The cosmetic CSS is not affected by these toggles.
- **A site broke?** Pause the rulesets via the popup and reload to confirm the blocker is the cause. If it is, see "Whitelisting a site" below.

## Configuration

After editing any file, go back to `chrome://extensions` and click the **reload (↻) icon** on the extension card. Then reload any open tabs.

### Updating the filter lists

The bundled EasyList/EasyPrivacy snapshots are current as of the commit date. Upstream, both lists change daily (new ad domains, false-positive fixes), so refresh them every week or two:

```bash
tools/update-lists.sh
```

The script downloads the latest lists, converts them, checks that Chrome will accept every rule and that the total stays under its guaranteed 30,000-rule limit, and only then replaces the files — a failed download can never leave you with corrupt rules. Afterwards, reload the extension at `chrome://extensions` (Chrome only reads static rule files at load time, so this last click cannot be automated).

To run it every Monday at 09:00, install the systemd user timer:

```bash
tools/deploy-timer.sh            # install; --status shows the last run, --remove undoes it
```

A run missed because the machine was off happens once it is back. The refreshed files are left uncommitted.

You'll still need to click reload in Chrome once after each refresh.

Under the hood, `tools/convert.py` handles the standard network-filter syntax (`||domain^`, `$third-party`, `$script`, `$domain=`, `@@` exceptions, ...) and skips what declarativeNetRequest cannot express (cosmetic rules, regex filters, `$csp`, `$redirect`, `$removeparam`, `$popup`); it prints a summary of what was converted and skipped.

### Adding your own blocking rules

Edit `rules_custom.json`. To block another ad domain (subdomains included), add it to the `requestDomains` array of rule 1:

```json
"requestDomains": [
  "doubleclick.net",
  "new-ad-domain.com"
]
```

To add a different kind of rule, append a new object with a unique `id`:

```json
{
  "id": 3,
  "priority": 1,
  "action": { "type": "block" },
  "condition": {
    "urlFilter": "/ads/banner/",
    "resourceTypes": ["image", "script"]
  }
}
```

Common `urlFilter` syntax:
- `||example.com^` — all requests to the domain and its subdomains
- `/ads/` — URL path contains `/ads/`
- `*` — wildcard

Full reference: [Chrome declarativeNetRequest documentation](https://developer.chrome.com/docs/extensions/reference/api/declarativeNetRequest).

### Whitelisting a site

The quick way: open the popup and click **Pause on this site**. That writes a
pair of dynamic allow rules for the current hostname (and its subdomains) at
priority 100, above every static rule, switches element hiding off there, and
reloads the tab. Click **Resume on this site** to undo it; on a subdomain the
button names the site that is paused. Pauses survive browser restarts and are
not touched by `tools/update-lists.sh`.

For a permanent entry you want under version control, add an `allow` rule to
`rules_custom.json` with a higher `priority` than the block rules:

```json
{
  "id": 100,
  "priority": 10,
  "action": { "type": "allow" },
  "condition": {
    "initiatorDomains": ["site-to-whitelist.com"]
  }
}
```

### Hiding more ad elements

Edit `hide-ads.css` — **not** `hide-generic.css`, which is regenerated from
upstream on every `tools/update-lists.sh` run and will lose your edits. To find a selector: right-click the ad → **Inspect**, find the ad container's `id` or `class`, and add it **inside the outer `html:not(...)` rule**, which is what lets Pause switch it off:

```css
html:not([data-glassblock-off]) {
  .some-ad-class,
  #some-ad-id {
    display: none !important;
  }
}
```

> Beware of overly broad selectors (e.g. `.ad` will also hide legitimate elements that happen to use that class name).

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| Rule changes don't take effect | Click reload (↻) on `chrome://extensions`, then reload the page |
| Chrome refuses to load the extension | Run `python3 tools/check-rules.py`; one bad rule is enough to reject the whole extension |
| Extension card shows a red "Errors" badge | Open it — usually a JSON syntax error in a rules file (trailing comma, duplicate `id`) |
| A site's layout broke | Pause via the popup to confirm (it turns off blocking and hiding); add an `allow` rule if it's network blocking, or remove the CSS selector if it's cosmetic |
| Ads still showing | F12 → Network, find the ad request's domain, add it to `rules_custom.json` |
| Ruleset fails to enable | Chrome guarantees 30,000 static rules and this extension ships ~19,300, so it fits; if you add more lists, watch the total. `tools/update-lists.sh` refuses to install a set that would exceed the limit |

## Limitations (by design)

- Cosmetic filtering is partial. The ~14,000 *generic* element-hiding rules from EasyList/EasyList China ship in `hide-generic.css`, but the ~15,900 *domain-scoped* ones (`example.com##.promo`) do not — a global stylesheet cannot scope by site, so those need a per-site stylesheet of their own. uBlock's procedural filters (`:has-text()`, `:upward()`) need a DOM engine and are out of scope entirely.
- `#@#` un-hide exceptions cannot be expressed in a global stylesheet, so any selector carrying one is dropped rather than applied — erring toward showing an ad over breaking a page.
- `hide-generic.css` covers the page itself but not the iframes in it: it costs about 6 ms per iframe, and most ad iframes are already blocked at network level. `hide-ads.css` covers both.
- `$generichide` exceptions are honoured through the manifest. `$elemhide` ones are treated the same, so `hide-ads.css` still applies on those few sites.
- Cannot block YouTube in-video ads or first-party ads (served from the same domain as the content).
- No anti-adblock countermeasures — some sites will detect blocking and complain.
- Regex filters and `$csp`/`$redirect`/`$removeparam` filters from EasyList are skipped (declarativeNetRequest cannot express them; they are a small fraction of the list).

## Tests

```bash
tools/run-tests.sh
```

The converter and generator tests need only Python. The browser tests load the extension into a real Chromium through Playwright, which lives outside this repo; the top of the script says how to install it. Run them before committing refreshed lists: nothing else proves that Chrome accepts the result. GitHub Actions runs all of it on every push.

## Licensing and attribution

- Extension code (everything not listed below): MIT, see `LICENSE`.
- `rules_easylist.json`, `rules_easylistchina.json`, `rules_easyprivacy.json`, **`hide-generic.css`** and the exclusion lists in `manifest.json` are derived from [EasyList, EasyList China and EasyPrivacy](https://easylist.to/), © The EasyList authors, dual-licensed under [GPLv3](https://www.gnu.org/licenses/gpl-3.0.html) and [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). These files remain under those licenses.
