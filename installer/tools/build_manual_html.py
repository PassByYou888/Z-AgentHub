# -*- coding: utf-8 -*-
"""Render the offline HTML user manual from docs/INSTALL_GUIDE.md."""

from __future__ import annotations

import argparse
from pathlib import Path

from markdown_it import MarkdownIt

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Z-AgentHub 使用说明</title>
<style>
:root {{ color-scheme: light; }}
* {{ box-sizing: border-box; }}
body {{
  margin: 0; padding: 0 20px 60px;
  font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", system-ui, sans-serif;
  color: #172033; background: #f3f6fb; line-height: 1.75; font-size: 15px;
}}
main {{
  max-width: 960px; margin: 28px auto; background: #fff; border: 1px solid #dce4f0;
  border-radius: 16px; padding: 34px 44px; box-shadow: 0 10px 30px rgba(15, 35, 65, .08);
}}
h1 {{ color: #0c1b30; font-size: 28px; margin-top: 0; border-bottom: 2px solid #e3ebf6; padding-bottom: 14px; }}
h2 {{ color: #0c1b30; font-size: 21px; margin-top: 34px; border-left: 4px solid #2f7df6; padding-left: 10px; }}
h3 {{ color: #17406e; font-size: 17px; margin-top: 24px; }}
a {{ color: #1b66d8; }}
code {{
  background: #eef3fb; color: #12335c; padding: 2px 6px; border-radius: 6px;
  font-family: Consolas, "Cascadia Mono", monospace; font-size: 13.5px;
}}
pre {{
  background: #0d1d34; color: #e6eefb; padding: 14px 16px; border-radius: 10px;
  overflow-x: auto; line-height: 1.55;
}}
pre code {{ background: transparent; color: inherit; padding: 0; }}
table {{ border-collapse: collapse; width: 100%; margin: 14px 0; font-size: 14px; }}
th, td {{ border: 1px solid #dbe4f1; padding: 8px 10px; text-align: left; vertical-align: top; }}
th {{ background: #eef4fc; color: #13385f; }}
blockquote {{
  margin: 14px 0; padding: 10px 14px; border-left: 4px solid #f0b429;
  background: #fff8e6; color: #5d4600; border-radius: 0 8px 8px 0;
}}
hr {{ border: 0; border-top: 1px solid #e3ebf6; margin: 28px 0; }}
footer {{ max-width: 960px; margin: 16px auto 0; color: #64748b; font-size: 12.5px; text-align: center; }}
</style>
</head>
<body>
<main>
{body}
</main>
<footer>Z-AgentHub 1.1.1 · 离线使用说明 · 本地生成，不含任何机器配置信息</footer>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    src = Path(args.input)
    text = src.read_text(encoding="utf-8")
    md = MarkdownIt("commonmark", {"html": False, "linkify": False}).enable("table")
    body = md.render(text)
    html = HTML_TEMPLATE.format(body=body)
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"manual html generated: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())