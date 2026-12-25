#!/usr/bin/env python3
"""Check declarativeNetRequest rule files for anything Chrome would reject.

Usage:
    python3 tools/check-rules.py                 every ruleset in manifest.json
    python3 tools/check-rules.py rules_*.json    these files

One bad rule is enough for Chrome to refuse the whole extension, and it only
says so when the extension is loaded. This runs without a browser, so
tools/update-lists.sh can refuse a refresh that would not load.

Two rules that Chrome accepts are errors here too: one that blocks page
navigations by accident (an exclusion list without main_frame), and a block
rule with nothing to narrow it down.
"""

import json
import os
import sys

RESOURCE_TYPES = {
    "main_frame", "sub_frame", "stylesheet", "script", "image", "font",
    "object", "xmlhttprequest", "ping", "csp_report", "media", "websocket",
    "webtransport", "webbundle", "other",
}
DOMAIN_KEYS = {
    "initiatorDomains", "excludedInitiatorDomains",
    "requestDomains", "excludedRequestDomains",
}
CONDITION_KEYS = DOMAIN_KEYS | {
    "urlFilter", "isUrlFilterCaseSensitive", "domainType",
    "resourceTypes", "excludedResourceTypes",
}
ACTIONS = {"block", "allow", "allowAllRequests"}
SCOPES = {"urlFilter", "initiatorDomains", "requestDomains"}


def is_id(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def problems(rule):
    """Everything wrong with one rule, as short phrases."""
    out = []
    if not is_id(rule.get("id")):
        out.append("id is not a positive integer")
    if "priority" in rule and not is_id(rule["priority"]):
        out.append("priority is not a positive integer")

    action = rule.get("action", {}).get("type")
    if action not in ACTIONS:
        out.append(f"unexpected action {action!r}")

    cond = rule.get("condition", {})
    unknown = cond.keys() - CONDITION_KEYS
    if unknown:
        out.append(f"unexpected condition keys {sorted(unknown)}")

    if "urlFilter" in cond:
        url_filter = cond["urlFilter"]
        if not url_filter:
            out.append("urlFilter is empty")
        elif not url_filter.isascii():
            out.append(f"urlFilter is not ASCII: {url_filter!r}")
        elif url_filter.startswith("||*"):
            out.append(f"urlFilter starts with '||*': {url_filter!r}")

    for key in DOMAIN_KEYS & cond.keys():
        if not cond[key]:
            out.append(f"{key} is empty")
        for domain in cond[key]:
            if not domain or not domain.isascii() or domain != domain.lower() \
                    or any(c in domain for c in "*/ "):
                out.append(f"{key} has a bad domain: {domain!r}")

    if cond.get("domainType", "firstParty") not in ("firstParty", "thirdParty"):
        out.append(f"unexpected domainType {cond['domainType']!r}")

    included = set(cond.get("resourceTypes", ()))
    excluded = set(cond.get("excludedResourceTypes", ()))
    if "resourceTypes" in cond and not included:
        out.append("resourceTypes is empty")
    if (included | excluded) - RESOURCE_TYPES:
        out.append(f"unknown resource types {sorted((included | excluded) - RESOURCE_TYPES)}")
    if included & excluded:
        out.append("a resource type is both included and excluded")
    if action == "allowAllRequests" and (not included or included - {"main_frame", "sub_frame"}):
        out.append("allowAllRequests needs resourceTypes of main_frame / sub_frame only")

    if action == "block":
        if excluded and "main_frame" not in excluded:
            out.append("excludedResourceTypes without main_frame blocks page navigations")
        if not cond.keys() & SCOPES:
            out.append("blocks everything: no urlFilter and no domain to narrow it")
    return out


def check_file(path):
    """Return (rule count, list of messages) for one ruleset."""
    try:
        with open(path, encoding="utf-8") as f:
            rules = json.load(f)
    except (OSError, ValueError) as e:
        return 0, [f"cannot be read: {e}"]
    if not isinstance(rules, list):
        return 0, ["is not a list of rules"]

    messages, seen = [], set()
    for rule in rules:
        rule_id = rule.get("id")
        if rule_id in seen:
            messages.append(f"rule {rule_id}: duplicate id")
        seen.add(rule_id)
        messages += [f"rule {rule_id}: {p}" for p in problems(rule)]
    return len(rules), messages


def manifest_rulesets(root):
    with open(os.path.join(root, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    return [os.path.join(root, r["path"])
            for r in manifest["declarative_net_request"]["rule_resources"]]


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    paths = sys.argv[1:] or manifest_rulesets(root)
    failed = False
    for path in paths:
        count, messages = check_file(path)
        print(f"  {os.path.basename(path)}: {count} rules, "
              f"{len(messages) or 'no'} problem{'' if len(messages) == 1 else 's'}")
        for message in messages[:10]:
            print(f"    {message}")
        if len(messages) > 10:
            print(f"    ... and {len(messages) - 10} more")
        failed = failed or bool(messages)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
