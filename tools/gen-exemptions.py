#!/usr/bin/env python3
"""Keep hide-generic.css off the sites the filter lists exempt from it.

Usage:
    python3 tools/gen-exemptions.py manifest.json easylist.txt easylistchina.txt > new-manifest.json

The lists carry `@@||example.com^$generichide` where the generic hiding rules
are known to break a page. A stylesheet cannot make that exception, but the
manifest can: this rewrites `exclude_matches` and `exclude_globs` on the
content_scripts entry that injects hide-generic.css and leaves the rest of the
manifest as it was. `$elemhide` turns off all hiding upstream; here it exempts
the site from the generic sheet only, since hide-ads.css is hand-written.

Match patterns are used wherever one can say it. They cannot put a wildcard
anywhere but the front of a host (`www.google.*`), so those become globs.
"""

import json
import re
import sys

STYLESHEET = "hide-generic.css"
EXEMPTING = {"generichide", "ghide", "elemhide", "ehide"}

# A complete host name (last label has a letter, so not an IP prefix), then
# either the end of the host or a path or query.
HOST_PATTERN = re.compile(r"^\|\|((?:[a-z0-9_-]+\.)+[a-z][a-z0-9-]*)(?:\^?$|\^?([/?].*)$)")


def ascii_host(host):
    """Lowercase and punycode a host; None if it cannot be one."""
    try:
        return host.lower().encode("idna").decode("ascii")
    except UnicodeError:
        return None


def to_patterns(pattern):
    """(match patterns, globs) covering one filter pattern."""
    host = HOST_PATTERN.match(pattern)
    if host:
        rest = (host.group(2) or "/").replace("^", "*").rstrip("|")
        if not rest.startswith("/"):
            rest = "/" + rest
        return [f"*://*.{host.group(1)}{rest.rstrip('*')}*"], []
    body = pattern.replace("^", "*").strip("|").rstrip("*")
    if pattern.startswith("||"):
        return [], [f"*://{body}*", f"*://*.{body}*"]
    return [], [f"*{body.lstrip('*')}*"]


def exemptions(lines):
    matches, globs = set(), set()
    for line in lines:
        line = line.strip()
        if not line.startswith("@@") or "$" not in line:
            continue
        pattern, _, options = line[2:].rpartition("$")
        options = [o.strip().partition("=") for o in options.split(",")]
        if not {name.lower() for name, _, _ in options} & EXEMPTING:
            continue
        if pattern.strip("*"):
            if pattern.startswith("/") and pattern.endswith("/"):
                continue  # a regex; neither form can hold it
            m, g = to_patterns(pattern)
            matches.update(m)
            globs.update(g)
            continue
        for name, _, value in options:
            if name.lower() in ("domain", "from"):
                hosts = (ascii_host(d) for d in value.split("|")
                         if d and not d.startswith("~") and "*" not in d)
                matches.update(f"*://*.{h}/*" for h in hosts if h)
    return sorted(matches), sorted(globs)


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    with open(sys.argv[1], encoding="utf-8") as f:
        manifest = json.load(f)
    lines = []
    for path in sys.argv[2:]:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines += f
    matches, globs = exemptions(lines)

    entries = [e for e in manifest["content_scripts"] if STYLESHEET in e.get("css", ())]
    if len(entries) != 1:
        sys.exit(f"expected one content_scripts entry with {STYLESHEET}, found {len(entries)}")
    entries[0]["exclude_matches"] = matches
    entries[0]["exclude_globs"] = globs

    json.dump(manifest, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    print(f"gen-exemptions: {len(matches)} match patterns, {len(globs)} globs", file=sys.stderr)


if __name__ == "__main__":
    main()
