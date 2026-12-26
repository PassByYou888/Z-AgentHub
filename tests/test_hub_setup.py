# -*- coding: utf-8 -*-
"""Tests for hub_setup: installer init, model configuration, models probe, doctor."""

import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
for entry in (str(SRC), str(ROOT / "tests")):
    if entry not in sys.path:
        sys.path.insert(0, entry)

import hub_setup  # noqa: E402


class _MockHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # noqa: A003
        pass

    def _json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        if self.path == "/v1/models":
            self._json(200, {"object": "list", "data": [{"id": "mock-chat"}, {"id": "mock-embed"}]})
        elif self.path == "/api/health":
            self._json(200, {"ok": True, "data": {"status": "running"}})
        elif self.path == "/api/stats":
            self._json(200, {"ok": True, "data": {"pages": 2, "revisions": 3, "pending": 0}})
        else:
            self._json(404, {"ok": False, "error": {"message": "not found"}})


class HubSetupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.app = self.root / "app"
        self.data = self.root / "data"
        (self.app / "wiki" / "app" / "config").mkdir(parents=True)
        (self.app / "z_agenthub.example.json").write_text(
            (ROOT / "z_agenthub.example.json").read_text(encoding="utf-8"), encoding="utf-8"
        )
        wiki_template = {
            "app": "Wiki",
            "host": "0.0.0.0",
            "port": 8790,
            "submit_token": "",
            "admin_token": "",
            "allow_direct_put": True,
            "mcp": {"http_enabled": True, "token": ""},
            "agenthub": {"base_url": ""},
            "rag": {"base_url": "", "auto_push": False},
        }
        (self.app / "wiki" / "app" / "config" / "service.json").write_text(
            json.dumps(wiki_template, ensure_ascii=False), encoding="utf-8"
        )
        self.server = None

    def tearDown(self):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
        self.tmp.cleanup()

    def _start_mock(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _MockHandler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def test_init_install_creates_configs_and_dirs(self):
        summary = hub_setup.init_install(self.app, self.data, version="1.1.1")
        self.assertTrue(summary["ok"])
        hub = json.loads((self.app / "z_agenthub.json").read_text(encoding="utf-8"))
        wiki = json.loads((self.app / "config" / "wiki-service.json").read_text(encoding="utf-8"))
        self.assertEqual(hub["workspace"], str((self.data / "data" / "workspace").resolve()))
        self.assertEqual(hub["rag"]["store_dir"], str((self.data / "data" / "rag").resolve()))
        self.assertTrue(hub["rag"]["enabled"])
        self.assertTrue(hub["rag"]["weaver"]["wiki_enabled"])
        self.assertEqual(hub["rag"]["weaver"]["wiki_base_url"], "http://127.0.0.1:8790")
        self.assertTrue(hub["rag"]["weaver"]["wiki_token"])
        self.assertEqual(hub["rag"]["weaver"]["wiki_token"], wiki["submit_token"])
        self.assertEqual(wiki["host"], "127.0.0.1")
        self.assertEqual(wiki["port"], 8790)
        self.assertEqual(wiki["data_dir"], str((self.data / "data" / "wiki").resolve()))
        self.assertEqual(wiki["log_dir"], str((self.data / "logs" / "wiki").resolve()))
        roles = {t["role"]: t["token"] for t in hub["deployment"]["auth"]["tokens"]}
        self.assertEqual(set(roles), {"admin", "operator", "viewer"})
        self.assertEqual(len(set(roles.values())), 3)
        self.assertEqual(wiki["agenthub"]["token"], roles["operator"])
        self.assertEqual(wiki["rag"]["base_url"], "http://127.0.0.1:19200")
        for rel in ("data/workspace", "data/rag", "data/wiki", "logs/hub", "logs/wiki", "run", "config"):
            self.assertTrue((self.data / rel).is_dir(), rel)

    def test_init_install_upgrade_preserves_user_config_and_tokens(self):
        hub_setup.init_install(self.app, self.data)
        hub_path = self.app / "z_agenthub.json"
        hub = json.loads(hub_path.read_text(encoding="utf-8"))
        operator_token = next(t["token"] for t in hub["deployment"]["auth"]["tokens"] if t["role"] == "operator")
        hub["agent"]["model"] = "my-custom-model"
        hub["deployment"]["port"] = 19333
        hub_path.write_text(json.dumps(hub, ensure_ascii=False, indent=2), encoding="utf-8")

        summary = hub_setup.init_install(self.app, self.data)
        self.assertFalse(summary["created"])
        updated = json.loads(hub_path.read_text(encoding="utf-8"))
        self.assertEqual(updated["agent"]["model"], "my-custom-model")
        self.assertEqual(updated["deployment"]["port"], 19333)
        updated_operator = next(t["token"] for t in updated["deployment"]["auth"]["tokens"] if t["role"] == "operator")
        self.assertEqual(updated_operator, operator_token)

    def test_configure_non_interactive_updates_expected_fields(self):
        hub_setup.init_install(self.app, self.data)
        hub_path = self.app / "z_agenthub.json"
        hub_setup.configure_config(
            hub_path,
            provider="lmstudio",
            backend_url="http://127.0.0.1:1234/v1/",
            api_key="secret-key",
            model="qwen3-test",
            embed_backend_url="http://127.0.0.1:1234/v1",
            embed_model="mock-embed",
            wiki_base_url="http://127.0.0.1:8790/",
            wiki_enabled=True,
        )
        hub = json.loads(hub_path.read_text(encoding="utf-8"))
        self.assertEqual(hub["agent"]["provider"], "local")
        self.assertEqual(hub["agent"]["backend_url"], "http://127.0.0.1:1234/v1")
        self.assertEqual(hub["agent"]["api_key"], "secret-key")
        self.assertEqual(hub["agent"]["model"], "qwen3-test")
        self.assertEqual(hub["rag"]["embed_backend_url"], "http://127.0.0.1:1234/v1")
        self.assertEqual(hub["rag"]["embed_model"], "mock-embed")
        self.assertTrue(hub["rag"]["enabled"])
        self.assertEqual(hub["rag"]["weaver"]["wiki_base_url"], "http://127.0.0.1:8790")
        # unrelated keys survive
        self.assertIn("orchestration", hub)
        self.assertIn("security", hub)
        hub_setup.configure_config(hub_path, no_embed=True)
        cleared = json.loads(hub_path.read_text(encoding="utf-8"))
        self.assertEqual(cleared["rag"]["embed_backend_url"], "")

    def test_models_and_doctor_with_mock_endpoints(self):
        base = self._start_mock()
        hub_setup.init_install(self.app, self.data)
        hub_path = self.app / "z_agenthub.json"
        hub_setup.configure_config(
            hub_path,
            provider="local",
            backend_url=base + "/v1",
            api_key="mock-key",
            model="mock-chat",
            embed_backend_url=base + "/v1",
            embed_model="mock-embed",
            wiki_base_url=base,
            wiki_enabled=True,
        )
        ok, models, err = hub_setup.list_models(base + "/v1", "mock-key")
        self.assertTrue(ok, err)
        self.assertIn("mock-chat", models)
        self.assertIn("mock-embed", models)

        report = hub_setup.build_doctor_report(hub_path)
        self.assertTrue(report["ok"], json.dumps(report, ensure_ascii=False, indent=2))
        self.assertEqual(report["summary"]["fail"], 0)
        checks = {item["id"]: item for item in report["checks"]}
        self.assertEqual(checks["model_endpoint"]["status"], "ok")
        self.assertEqual(checks["embedding"]["status"], "ok")
        self.assertEqual(checks["wiki"]["status"], "ok")
        self.assertEqual(checks["rag"]["status"], "ok")
        # output is human readable and never contains raw API key
        text = hub_setup.format_doctor_report(report)
        self.assertIn("Z-AgentHub 系统诊断", text)
        self.assertNotIn("mock-key", text)

    def test_doctor_reports_warnings_for_unconfigured_and_down_services(self):
        hub_setup.init_install(self.app, self.data)
        hub_path = self.app / "z_agenthub.json"
        # default installed config: no model chosen, wiki port likely unused in test context
        report = hub_setup.build_doctor_report(hub_path, skip_probe=True)
        self.assertTrue(report["ok"])
        checks = {item["id"]: item for item in report["checks"]}
        self.assertEqual(checks["model"]["status"], "warn")
        self.assertEqual(checks["rag"]["status"], "ok")
        self.assertEqual(checks["embedding"]["status"], "ok")
        # unreachable wiki is a warning, not a failure
        hub = json.loads(hub_path.read_text(encoding="utf-8"))
        hub["rag"]["weaver"]["wiki_base_url"] = "http://127.0.0.1:1"
        hub_path.write_text(json.dumps(hub, ensure_ascii=False, indent=2), encoding="utf-8")
        report2 = hub_setup.build_doctor_report(hub_path)
        self.assertTrue(report2["ok"])
        checks2 = {item["id"]: item for item in report2["checks"]}
        self.assertEqual(checks2["wiki"]["status"], "warn")
        self.assertIn("zWiki-LF", checks2["wiki"]["detail"])

    def test_doctor_unconfigured_embedding_with_offline_index_is_ok(self):
        from hub_rag import RagConfig, RagIndex  # noqa: E402

        hub_setup.init_install(self.app, self.data)
        hub_path = self.app / "z_agenthub.json"
        hub = json.loads(hub_path.read_text(encoding="utf-8"))
        rag_cfg = RagConfig.from_dict(hub["rag"], base_dir=self.data / "data" / "rag", workspace=Path(hub["workspace"]))
        RagIndex(rag_cfg).ingest_text("# 离线索引\n\n未配置外部 Embedding 时写入 hash-lexical-v1 向量。", title="离线索引")
        report = hub_setup.build_doctor_report(hub_path, skip_probe=True)
        checks = {item["id"]: item for item in report["checks"]}
        self.assertTrue(report["ok"], json.dumps(report, ensure_ascii=False, indent=2))
        self.assertEqual(checks["embedding"]["status"], "ok")
        self.assertIn("hash-lexical-v1", checks["embedding"]["detail"])

    def test_doctor_missing_config_fails(self):
        report = hub_setup.build_doctor_report(self.root / "missing.json")
        self.assertFalse(report["ok"])
        self.assertEqual(report["checks"][-1]["status"], "fail")


if __name__ == "__main__":
    unittest.main()