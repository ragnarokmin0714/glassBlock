const RULESETS = ['custom', 'easylist', 'easylistchina', 'easyprivacy'];

// Dynamic-rule ids for per-site pauses live in their own range so they can
// never collide with the static rulesets, whose ids start at 1 in each file.
const PAUSE_ID_BASE = 1_000_000;

const statusEl = document.getElementById('status');
const hostEl = document.getElementById('host');
const pauseEl = document.getElementById('pause');
const blockedEl = document.getElementById('blocked');

let currentTab = null;
let currentHost = null;

/** The registrable-ish domain: enough to cover www. and other subdomains. */
function hostOf(url) {
  try {
    const { protocol, hostname } = new URL(url);
    if (protocol !== 'http:' && protocol !== 'https:') return null;
    return hostname.replace(/^www\./, '');
  } catch {
    return null;
  }
}

/** The two rules that pause a host, on the lowest unused ids. Hashing the host
    would be shorter but two hosts could collide, and pausing one would silently
    unpause the other.

    allowAllRequests covers everything the page embeds, but Chrome applies it to
    a frame only once it has handled the navigation. Moving between two pages of
    one site, the new page's first requests can get there earlier and be
    blocked. The second rule needs no such bookkeeping. */
async function pauseRules(host) {
  const used = new Set((await pauses()).map((p) => p.id));
  const ids = [];
  for (let id = PAUSE_ID_BASE; ids.length < 2; id++) {
    if (!used.has(id)) ids.push(id);
  }
  const priority = 100; // above every static rule, including the $important ones at 2
  return [
    {
      id: ids[0],
      priority,
      action: { type: 'allowAllRequests' },
      condition: { requestDomains: [host], resourceTypes: ['main_frame', 'sub_frame'] },
    },
    {
      id: ids[1],
      priority,
      action: { type: 'allow' },
      condition: { initiatorDomains: [host] },
    },
  ];
}

/** Every pause rule there is, as { id, host }. */
async function pauses() {
  const rules = await chrome.declarativeNetRequest.getDynamicRules();
  return rules
    .filter((r) => r.id >= PAUSE_ID_BASE)
    .map(({ id, condition: c }) => ({ id, host: (c.requestDomains || c.initiatorDomains)[0] }));
}

/** The ones that cover a host: its own, and any set on a parent domain, since
    the rules match subdomains too. */
async function pausesCovering(host) {
  return (await pauses()).filter((p) => host === p.host || host.endsWith('.' + p.host));
}

/** Copy the paused hosts to where pause.js can read them; content scripts have
    no access to the rules. The rules stay the one source of truth. */
async function publishPauses() {
  const pausedHosts = [...new Set((await pauses()).map((p) => p.host))];
  await chrome.storage.local.set({ pausedHosts });
}

async function refreshRulesets() {
  const enabled = await chrome.declarativeNetRequest.getEnabledRulesets();
  for (const id of RULESETS) {
    document.getElementById(id).checked = enabled.includes(id);
  }
  statusEl.textContent = enabled.length
    ? `Blocking with ${enabled.length}/${RULESETS.length} rulesets`
    : 'Network blocking is off; element hiding is still on';
}

async function refreshSite() {
  [currentTab] = await chrome.tabs.query({ active: true, currentWindow: true });
  currentHost = currentTab ? hostOf(currentTab.url || '') : null;

  if (!currentHost) {
    hostEl.textContent = 'Not a web page';
    pauseEl.disabled = true;
    pauseEl.textContent = 'Pause on this site';
    pauseEl.dataset.paused = 'false';
    blockedEl.innerHTML = '&nbsp;';
    return;
  }

  hostEl.innerHTML = 'Site: <b></b>';
  hostEl.querySelector('b').textContent = currentHost;
  pauseEl.disabled = false;

  const pauses = await pausesCovering(currentHost);
  const paused = pauses.length > 0;
  const parent = pauses.find((p) => p.host !== currentHost);
  pauseEl.dataset.paused = paused ? 'true' : 'false';
  if (parent) pauseEl.textContent = `Resume on ${parent.host}`;
  else pauseEl.textContent = paused ? 'Resume on this site' : 'Pause on this site';

  await refreshBlockedCount(paused);
}

async function refreshBlockedCount(paused) {
  if (paused) {
    blockedEl.textContent = 'Blocking and hiding are off here';
    return;
  }
  try {
    const { rulesMatchedInfo } = await chrome.declarativeNetRequest.getMatchedRules({
      tabId: currentTab.id,
    });
    const n = rulesMatchedInfo.length;
    blockedEl.textContent =
      n === 0 ? 'No rule matches on this tab yet' : `${n} rule matches on this tab`;
  } catch {
    // getMatchedRules needs the declarativeNetRequestFeedback permission, which
    // Chrome only grants to unpacked extensions. Packed? Just say nothing.
    blockedEl.innerHTML = '&nbsp;';
  }
}

pauseEl.addEventListener('click', async () => {
  if (!currentHost) return;
  pauseEl.disabled = true;

  const existing = await pausesCovering(currentHost);
  if (existing.length) {
    await chrome.declarativeNetRequest.updateDynamicRules({
      removeRuleIds: existing.map((p) => p.id),
    });
  } else {
    await chrome.declarativeNetRequest.updateDynamicRules({
      addRules: await pauseRules(currentHost),
    });
  }

  await publishPauses();
  await refreshSite();
  if (currentTab) chrome.tabs.reload(currentTab.id);
});

for (const id of RULESETS) {
  document.getElementById(id).addEventListener('change', async (e) => {
    await chrome.declarativeNetRequest.updateEnabledRulesets(
      e.target.checked
        ? { enableRulesetIds: [id] }
        : { disableRulesetIds: [id] }
    );
    refreshRulesets();
  });
}

refreshRulesets();
refreshSite();
publishPauses();
