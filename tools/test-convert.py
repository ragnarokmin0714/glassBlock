#!/usr/bin/env python3
"""Tests for convert.py and check-rules.py. Stdlib only: run with python3."""

import importlib.util
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    spec = importlib.util.spec_from_file_location(
        name.replace("-", "_"), os.path.join(HERE, f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


convert = load("convert")
check_rules = load("check-rules")


def rules(*filters):
    return convert.convert(filters)[0]


def condition(line):
    """The condition of the single rule a filter converts to."""
    out = rules(line)
    assert len(out) == 1, f"{line} -> {out}"
    return out[0]["condition"]


class Patterns(unittest.TestCase):
    def test_wildcard_right_after_the_domain_anchor(self):
        # Chrome refuses the whole extension over one `||*`.
        self.assertEqual(condition("||*xav.*/guang/*.gif")["urlFilter"], "xav.*/guang/*.gif")

    def test_plain_domains_are_batched(self):
        self.assertEqual(rules("||a.com^", "||b.com^", "||c.com^$third-party"), [
            {"id": 1, "priority": 1, "action": {"type": "block"},
             "condition": {"requestDomains": ["a.com", "b.com"]}},
            {"id": 2, "priority": 1, "action": {"type": "block"},
             "condition": {"requestDomains": ["c.com"], "domainType": "thirdParty"}},
        ])

    def test_no_pattern_keeps_the_domain_scope(self):
        self.assertEqual(condition("$script,third-party,domain=a.com"), {
            "domainType": "thirdParty", "initiatorDomains": ["a.com"],
            "resourceTypes": ["script"]})
        self.assertNotIn("urlFilter", condition("*$script,domain=a.com"))

    def test_no_pattern_and_no_domain_is_dropped(self):
        for line in ("$script,third-party", "*$image", "||*$script", "$script,domain=~a.com"):
            self.assertEqual(rules(line), [], line)

    def test_case_is_kept_only_for_match_case(self):
        self.assertEqual(condition("/AdServer/x$match-case"),
                         {"urlFilter": "/AdServer/x", "isUrlFilterCaseSensitive": True})
        self.assertEqual(condition("/AdServer/x"),
                         {"urlFilter": "/adserver/x", "isUrlFilterCaseSensitive": False})


class Options(unittest.TestCase):
    def test_excluded_types_leave_page_navigations_alone(self):
        self.assertEqual(condition("||a.com/tracker/$~xmlhttprequest")["excludedResourceTypes"],
                         ["main_frame", "xmlhttprequest"])

    def test_document_still_reaches_page_navigations(self):
        self.assertEqual(condition(".com/smartpop/$document")["resourceTypes"], ["main_frame"])

    def test_to(self):
        cond = condition("/ad.js$to=a.com|~x.a.com,denyallow=y.a.com")
        self.assertEqual(cond["requestDomains"], ["a.com"])
        self.assertEqual(cond["excludedRequestDomains"], ["x.a.com", "y.a.com"])

    def test_dropping_a_wildcard_domain_never_widens_the_rule(self):
        self.assertEqual(rules("/ad.js$domain=a.*|~www.a.com"), [])
        self.assertEqual(condition("/ad.js$domain=a.*|b.com")["initiatorDomains"], ["b.com"])

    def test_exceptions_outrank_blocks(self):
        rule, = rules("@@||a.com/ads.js$script")
        self.assertEqual((rule["action"]["type"], rule["priority"]), ("allow", 2))


class CheckRules(unittest.TestCase):
    def check(self, cond, action="block"):
        return check_rules.problems(
            {"id": 1, "priority": 1, "action": {"type": action}, "condition": cond})

    def test_accepts_what_the_converter_writes(self):
        for rule in rules("||a.com^", "/x.$~script", "@@||a.com^$document",
                          "$websocket,domain=a.com", "||*.gif$third-party",
                          "||0.0.0.0^$third-party,domain=~localhost|~[::1]"):
            self.assertEqual(check_rules.problems(rule), [])

    def test_rejects_what_chrome_rejects(self):
        for cond in ({"urlFilter": "||*x"}, {"urlFilter": ""}, {"urlFilter": "é"},
                     {"requestDomains": []}, {"requestDomains": ["A.com"]},
                     {"urlFilter": "x", "resourceTypes": []},
                     {"urlFilter": "x", "resourceTypes": ["popup"]}):
            self.assertTrue(self.check(cond), cond)
        self.assertTrue(self.check({"urlFilter": "x"}, "allowAllRequests"))

    def test_rejects_accidental_navigation_blocks(self):
        self.assertTrue(self.check({"urlFilter": "x", "excludedResourceTypes": ["script"]}))
        self.assertTrue(self.check({"resourceTypes": ["script"]}))


if __name__ == "__main__":
    unittest.main()
