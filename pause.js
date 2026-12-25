/*
 * Turns element hiding off on a paused site.
 *
 * Stylesheets injected from the manifest cannot be withdrawn, so every rule in
 * them sits inside html:not([data-glassblock-off]) and this sets the attribute.
 * It reads the frame's host name and nothing else on the page. The list of
 * paused hosts is written by popup.js, which copies it from the pause rules.
 *
 * Frames above this one count too: pausing a site lets requests through in
 * everything it embeds, and hiding follows the same rule.
 */
(async () => {
  const { pausedHosts = [] } = await chrome.storage.local.get('pausedHosts');
  if (!pausedHosts.length) return;

  const hosts = [location.origin, ...location.ancestorOrigins]
    .filter((origin) => origin !== 'null')
    .map((origin) => new URL(origin).hostname);
  const paused = hosts.some((host) =>
    pausedHosts.some((p) => host === p || host.endsWith('.' + p)));

  if (paused) document.documentElement.setAttribute('data-glassblock-off', '');
})();
