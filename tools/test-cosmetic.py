#!/usr/bin/env python3
"""Tests for gen-cosmetic.py and gen-exemptions.py. Stdlib only."""

import contextlib
import importlib.util
import io
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    spec = importlib.util.spec_from_file_location(
        name.replace("-", "_"), os.path.join(HERE, f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gen_cosmetic = load("gen-cosmetic")
gen_exemptions = load("gen-exemptions")


def generate(*lines):
    """Run gen-cosmetic.py on a list made of these lines; return its CSS."""
    with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8") as f:
        f.write("\n".join(lines))
        f.flush()
        out, argv = io.StringIO(), sys.argv
        sys.argv = ["gen-cosmetic.py", f.name]
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                gen_cosmetic.main()
        finally:
            sys.argv = argv
    return out.getvalue().split("*/", 1)[1]


class Cosmetic(unittest.TestCase):
    def test_only_generic_plain_selectors_survive(self):
        css = generate("##.ad", "a.com##.scoped", "##.x:has-text(ad)", "##div",
                       "##.un[closed", "##html.ad", "||a.com^", "! ##.comment")
        self.assertEqual("".join(css.split()),
                         "html:not([data-glassblock-off]){.ad{display:none!important}}")

    def test_an_unhidden_selector_is_dropped_everywhere(self):
        self.assertNotIn(".b", generate("##.a", "##.b", "a.com#@#.b"))

    def test_braces_balance_across_chunks(self):
        css = generate(*(f"##.ad{i}" for i in range(250)))
        self.assertEqual(css.count("{"), css.count("}"))
        self.assertEqual(css.count("{display:none!important}"), 3)


class Exemptions(unittest.TestCase):
    def check(self, line, matches=(), globs=()):
        self.assertEqual(gen_exemptions.exemptions([line]), (list(matches), list(globs)))

    def test_host(self):
        self.check("@@||a.com^$generichide", ["*://*.a.com/*"])
        self.check("@@||a.com^$genericblock,generichide", ["*://*.a.com/*"])
        self.check("@@||a.com^$elemhide", ["*://*.a.com/*"])

    def test_path_and_query(self):
        self.check("@@||a.com/embed/$generichide", ["*://*.a.com/embed/*"])
        self.check("@@||a.com/search?$generichide", ["*://*.a.com/search?*"])

    def test_domain_list(self):
        self.check("@@$generichide,domain=a.com|~x.a.com|b.com",
                   ["*://*.a.com/*", "*://*.b.com/*"])

    def test_wildcard_hosts_and_ip_prefixes_become_globs(self):
        self.check("@@||www.a.*/search?$generichide",
                   globs=["*://*.www.a.*/search?*", "*://www.a.*/search?*"])
        self.check("@@://10.0.0.$generichide", globs=["*://10.0.0.*"])

    def test_other_filters_exempt_nothing(self):
        for line in ("@@||a.com^$script", "||a.com^$generichide", "a.com#@#.ad",
                     r"@@/^https?:\/\/a/$generichide"):
            self.check(line)


if __name__ == "__main__":
    unittest.main()
