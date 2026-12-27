# -*- coding: utf-8 -*-
"""Tests for Z-series MCP wiring tool and Vulkan runtime backend config."""

import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
for p in (str(SRC),):
    if p not in sys.path:
        sys.path.insert(0, p)

import hub_config  # noqa: E402


def _load_wirer():
    path = ROOT / "tools" / "wire_zseries_mcp.py"
    spec = importlib.util.spec_from_file_location("wire_zseries_mcp", str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ZSeriesWiringTests(unittest.TestCase):
    def test_vulkan_backend_accepted_and_aliases(self):
        for value, expected in (("vulkan", "vulkan"), ("vk", "vulkan"),
                                ("vulkan-llama", "vulkan"), ("CPU", "cpu"),
                                ("cuda", "cuda")):
            cfg = hub_config.HubConfig({"runtime": {"backend": value}}, path=ROOT / "z_agenthub.json")
            self.assertEqual(cfg.runtime["backend"], expected)
        with self.assertRaises(hub_config.HubConfigError):
            hub_config.HubConfig({"runtime": {"backend": "metal"}}, path=ROOT / "z_agenthub.json")

    def test_merge_is_idempotent_and_preserves_foreign_servers(self):
        mod = _load_wirer()
        pkg = Path(tempfile.mkdtemp())
        try:
            (pkg / "sd-turbo").mkdir()
            (pkg / "sd-turbo" / "model.bin").write_bytes(b"x")
            (pkg / "sd-turbo" / "zsd_model.json").write_text(
                json.dumps({"model": "model.bin"}), encoding="utf-8")
            fake_py = pkg / "python.exe"
            fake_py.write_bytes(b"")
            root = pkg / "repos"
            for name, marker in (("ZSearch-Studio", "core/zsearch_mcp.py"),
                                 ("zWiki-LF", "wiki_mcp.py"),
                                 ("Z-ImLang", "demos/lazarus/Binary/imlang-mcp.exe")):
                target = root / name / marker
                target.parent.mkdir(parents=True)
                side = root / name / "wiki_mcp.py" if name == "zWiki-LF" else None
                if side:
                    target = side
                if name == "Z-ImLang":
                    target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("", encoding="utf-8")
            zsd = root / "zSDCPP-LF" / "deploy"
            zsd.mkdir(parents=True)
            (zsd / "zsd_mcp.exe").write_bytes(b"")
            env = {
                "ZSEARCH_DIR": str(root / "ZSearch-Studio"),
                "ZWIKI_DIR": str(root / "zWiki-LF"),
                "IMLANG_DIR": str(root / "Z-ImLang"),
                "ZSDCPP_DIR": str(root / "zSDCPP-LF"),
                "ZSDCPP_MODELS": str(pkg),
            }
            old = {k: os.environ.get(k) for k in env}
            os.environ.update(env)
            try:
                cfg_path = pkg / "z_agenthub.json"
                cfg_path.write_text(json.dumps({
                    "sources": {"mcp_servers": [{"id": "custom", "enabled": True, "transport": "http", "url": "http://127.0.0.1:1/mcp"}]}
                }), encoding="utf-8")
                argv = ["--config", str(cfg_path), "--python", str(fake_py), "--workspace", str(pkg / "out"), "--apply"]
                self.assertEqual(mod.main(argv), 0)
                self.assertEqual(mod.main(argv), 0)
                data = json.loads(cfg_path.read_text(encoding="utf-8"))
                servers = data["sources"]["mcp_servers"]
                ids = [s["id"] for s in servers]
                self.assertEqual(ids, ["custom", "zsearch", "zwiki", "imlang", "zsd"])
                by = {s["id"]: s for s in servers}
                self.assertTrue(all(by[i]["enabled"] for i in ("zsearch", "zwiki", "imlang", "zsd")))
                self.assertIn("--stdio", by["zsearch"]["args"])
                self.assertIn("wiki_mcp.py", " ".join(by["zwiki"]["args"]))
            finally:
                for k, v in old.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
        finally:
            import shutil
            shutil.rmtree(pkg, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()