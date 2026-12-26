# -*- coding: utf-8 -*-
"""Static sanity check: every getElementById(...) in app.js exists in index.html."""

import pathlib
import re
import sys

root = pathlib.Path(__file__).resolve().parents[3] / "src" / "console_assets"
js = (root / "app.js").read_text(encoding="utf-8")
html = (root / "index.html").read_text(encoding="utf-8")
ids_js = set(re.findall(r"(?:\$|getElementById)\(\s*['\"]([A-Za-z][\w-]*)['\"]", js))
ids_html = set(re.findall(r"id=\"([^\"]+)\"", html))
missing = sorted(i for i in ids_js if i not in ids_html)
print("js_ids=%d html_ids=%d missing=%s" % (len(ids_js), len(ids_html), missing))
sys.exit(1 if missing else 0)