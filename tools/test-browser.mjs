/*
 * Loads the extension into a real Chromium and checks that it works.
 *
 *   PLAYWRIGHT_DIR=<folder with playwright installed> node tools/test-browser.mjs
 *
 * This is the only check that catches a rule set Chrome refuses to load, and
 * the only one that runs popup.js and pause.js. Every host name resolves to a
 * server in this process, so nothing leaves the machine.
 */
import { createRequire } from 'node:module';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';

const ROOT = path.dirname(import.meta.dirname);
if (!process.env.PLAYWRIGHT_DIR) {
  console.error('set PLAYWRIGHT_DIR; see tools/run-tests.sh');
  process.exit(2);
}
const { chromium } = createRequire(path.resolve(process.env.PLAYWRIGHT_DIR, 'x.js'))('playwright');

let failed = 0;
function check(name, got, want = true) {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  if (!ok) failed++;
  console.log(ok ? `  PASS  ${name}`
    : `  FAIL  ${name}\n          got=${JSON.stringify(got)} want=${JSON.stringify(want)}`);
}

/* The files as Chrome would load them, minus the repository around them.
   Chrome writes _metadata/ into the folder it loads, so never the repo itself. */
const work = fs.mkdtempSync(path.join(os.tmpdir(), 'glassblock-test-'));
const ext = path.join(work, 'ext');
fs.cpSync(ROOT, ext, {
  recursive: true,
  filter: (p) => !['.git', '_metadata', 'tools', 'node_modules'].includes(path.basename(p)),
});

const selectors = fs.readFileSync(path.join(ROOT, 'hide-generic.css'), 'utf8')
  .replace(/\/\*[\s\S]*?\*\//g, '')
  .replace(/^\s*html:not\(\[data-glassblock-off\]\)\{/, '')
  .split('{display:none!important}').slice(0, -1).map((s) => s.trim());
// Any plain class from the generated sheet will do; it differs per refresh.
const generic = selectors.flatMap((s) => s.split(',\n')).find((s) => /^\.[a-z][\w-]*$/i.test(s));

const PAGE = `<title>page</title>
  <div id="own" class="ad-banner">ad</div>
  <div id="generic" class="${generic.slice(1)}">ad</div>
  <script src="http://doubleclick.net/ad.js"></script>
  <iframe src="http://frame.test/inner"></iframe>`;
let requested = [];
const server = http.createServer((req, res) => {
  requested.push(req.headers.host);
  res.setHeader('cache-control', 'no-store'); // or a cached ad looks blocked
  res.setHeader('content-type', req.url.endsWith('.js') ? 'text/javascript' : 'text/html');
  if (req.url.endsWith('.js')) res.end('');
  else res.end(req.url === '/inner' ? '<div id="own" class="ad-banner">ad</div>' : PAGE);
});
await new Promise((r) => server.listen(0, '127.0.0.1', r));

const context = await chromium.launchPersistentContext(path.join(work, 'profile'), {
  channel: 'chromium',
  headless: true,
  args: [
    `--disable-extensions-except=${ext}`,
    `--load-extension=${ext}`,
    `--host-resolver-rules=MAP * 127.0.0.1:${server.address().port}`,
  ],
});

async function run() {
  const page = await context.newPage();

  console.log('\n=== loading ===');
  await page.goto('chrome://extensions');
  let id = null;
  for (let i = 0; i < 40 && !id; i++) {
    id = await page.evaluate(async () => {
      const all = await chrome.developerPrivate.getExtensionsInfo({ includeDisabled: true });
      return all.find((e) => e.name === 'GlassBlock' && e.state === 'ENABLED')?.id;
    });
    if (!id) await page.waitForTimeout(250);
  }
  check('Chrome accepts the extension', Boolean(id));
  if (!id) {
    console.log('          Chrome names the bad rule under "Load unpacked"; '
      + 'tools/check-rules.py may name it too');
    return;
  }

  const popup = await context.newPage();
  // The popup runs as a tab here, so tell it which tab the toolbar icon was
  // clicked on, and let reload() reach the page through Playwright instead.
  await popup.addInitScript(() => {
    if (!globalThis.chrome?.tabs) return;
    chrome.tabs.query = async () => [{ id: 1, url: sessionStorage.getItem('url') }];
    chrome.tabs.reload = () => {};
  });
  const popupUrl = `chrome-extension://${id}/popup.html`;
  await popup.goto(popupUrl);
  async function openPopup(url) {
    await popup.evaluate((u) => sessionStorage.setItem('url', u), url);
    await popup.reload();
    await popup.waitForFunction(() => !document.getElementById('pause').disabled);
    return popup.textContent('#pause');
  }
  async function clickPause(expected) {
    await popup.click('#pause');
    await popup.waitForFunction(
      (t) => document.getElementById('pause').textContent === t, expected);
  }
  const text = (sel) => popup.textContent(sel);

  /** What a page shows and what it fetched. */
  async function visit(url) {
    requested = [];
    await page.goto(url);
    const shown = (frame, el) => frame.evaluate(
      (i) => getComputedStyle(document.getElementById(i)).display !== 'none', el);
    const frame = page.frames().find((f) => f.url().includes('/inner'));
    return {
      adLoaded: requested.includes('doubleclick.net'),
      own: await shown(page, 'own'),
      generic: await shown(page, 'generic'),
      frameOwn: await shown(frame, 'own'),
    };
  }
  const HIDDEN = { adLoaded: false, own: false, generic: false, frameOwn: false };
  const SHOWN = { adLoaded: true, own: true, generic: true, frameOwn: true };

  const enabled = await popup.evaluate(() => chrome.declarativeNetRequest.getEnabledRulesets());
  check('all four rulesets are on', enabled.sort(),
    ['custom', 'easylist', 'easylistchina', 'easyprivacy']);

  console.log('\n=== ordinary pages ===');
  check('ads are blocked and hidden, in frames too', await visit('http://site.test/'), HIDDEN);
  // Each matches a filter written with an exclusion ($~xmlhttprequest and the
  // like), which must not reach the page itself. No real hosts here: Chrome
  // forces HTTPS on many of them, and this server only speaks HTTP.
  for (const url of ['http://site.ca/ads/listing', 'http://site.test/blog/my-ad-manager/',
    'http://site.test/v4/analytics/dashboard']) {
    const opened = await page.goto(url).then((r) => r.ok(), () => false);
    check(`opens ${url}`, opened);
  }
  const invalid = await page.evaluate((lists) => lists.filter((list) => {
    try { document.querySelector(list); return false; } catch { return true; }
  }).length, selectors);
  check(`Chrome parses all ${selectors.length} chunks of the generic sheet`, invalid, 0);
  check('a site the lists exempt keeps its generic elements',
    await visit('http://www.canva.com/'), { ...HIDDEN, generic: true });

  console.log('\n=== pause ===');
  check('offers to pause', await openPopup('http://site.test/'), 'Pause on this site');
  await clickPause('Resume on this site');
  check('says so', await text('#blocked'), 'Blocking and hiding are off here');
  check('blocking and hiding both stop', await visit('http://site.test/'), SHOWN);
  // Page after page on one site is where Chrome can be late with the pause.
  let late = 0;
  for (let i = 0; i < 20; i++) late += !(await visit('http://site.test/')).adLoaded;
  check('and stay stopped while moving around the site', late, 0);
  check('subdomains are paused too', await visit('http://sub.site.test/'), SHOWN);
  check('other sites are not', await visit('http://other.test/'), HIDDEN);
  check('a subdomain names the site that is paused',
    await openPopup('http://sub.site.test/'), 'Resume on site.test');
  await clickPause('Pause on this site');
  check('resuming there resumes the site', await visit('http://site.test/'), HIDDEN);

  console.log('\n=== rulesets ===');
  for (const box of ['custom', 'easylist', 'easylistchina', 'easyprivacy']) {
    await popup.click(`#${box}`);
  }
  await popup.waitForFunction(
    () => document.getElementById('status').textContent.startsWith('Network'));
  check('all off: the popup says hiding is still on', await text('#status'),
    'Network blocking is off; element hiding is still on');
  check('all off: and it is', await visit('http://site.test/'),
    { ...HIDDEN, adLoaded: true });
}

try {
  await run();
} finally {
  await context.close();
  server.close();
  fs.rmSync(work, { recursive: true, force: true });
}
console.log(failed ? `\n${failed} failed` : '\nall passed');
process.exit(failed ? 1 : 0);
