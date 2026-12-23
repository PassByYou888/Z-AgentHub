# -*- coding: utf-8 -*-
import json
import os
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

try:
    import lingofuse  # noqa: F401
    HAS_LINGOFUSE = True
except Exception:
    HAS_LINGOFUSE = False

from hub_contracts import HUB_VERSION  # noqa: E402
from hub_lf_server import HubLFServer  # noqa: E402


def _config(workspace: Path) -> Path:
    path = workspace / "z_agenthub.json"
    path.write_text(json.dumps({
        "version": 1,
        "workspace": ".",
        "agent": {"provider": "local", "permission_mode": "standard"},
        "deployment": {"host": "127.0.0.1", "port": 19200, "auth": {"enabled": False, "tokens": []}},
        "evaluation": {"enabled": True, "benchmark_file": "benchmarks/hub_smoke.json"},
    }), encoding="utf-8")
    return path


@unittest.skipUnless(HAS_LINGOFUSE, "LingoFuse native Python binding is not available")
class HubLFServerTests(unittest.TestCase):
    def test_service_info_health_manifest_and_sessions_over_ipc(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = _config(root)
            endpoint = f"ipc:z_agenthub_test_{os.getpid()}_{uuid.uuid4().hex[:8]}"
            service = HubLFServer(cfg, endpoint=endpoint, app_name="ZAgentHubTest", no_auth=True)
            try:
                service.start()
                info = service._server.json_call("service_info")
                self.assertTrue(info["ok"])
                self.assertEqual(info["name"], "Z-AgentHub")
                self.assertEqual(info["version"], HUB_VERSION)
                self.assertIn("chat", info["apis"])
                self.assertEqual(info["mcp_provider_language_count"], 26)
                self.assertIn("TypeScript", info["mcp_provider_languages"])
                self.assertIn("Odin", info["mcp_provider_languages"])

                health = service._server.json_call("health")
                self.assertTrue(health["ok"])
                self.assertEqual(health["status"], 200)
                manifest = service._server.json_call("manifest")
                self.assertTrue(manifest["ok"])
                self.assertEqual(manifest["data"]["kind"], "z-agenthub-capability-manifest")
                self.assertIn("lingofuse-server", manifest["data"]["interfaces"])
                self.assertEqual(manifest["data"]["lingofuse_server"]["transport"], "lingofuse-ipc")
                generators = manifest["data"]["mcp_provider_generators"]
                self.assertEqual(generators["target_count"], 26)
                self.assertIn("Odin", generators["languages"])

                created = service._server.json_call("create_session", {"title": "LF session", "token": ""})
                self.assertTrue(created["ok"], created)
                session_id = created["data"]["session"]["id"]
                listed = service._server.json_call("list_sessions", {})
                self.assertTrue(listed["ok"])
                self.assertEqual(listed["data"]["count"], 1)
                fetched = service._server.json_call("get_session", {"session_id": session_id})
                self.assertTrue(fetched["ok"])
                self.assertEqual(fetched["data"]["session"]["id"], session_id)

                generic = service._server.json_call("call", {
                    "method": "GET",
                    "path": "/api/tools",
                    "body": {},
                })
                self.assertTrue(generic["ok"])
                self.assertIn("tools", generic["data"])

                removed = service._server.json_call("delete_session", {"session_id": session_id})
                self.assertTrue(removed["ok"])
            finally:
                service.stop(full_cleanup=True)

    def test_errors_use_stable_envelope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = _config(root)
            endpoint = f"ipc:z_agenthub_err_{os.getpid()}_{uuid.uuid4().hex[:8]}"
            service = HubLFServer(cfg, endpoint=endpoint, app_name="ZAgentHubErr", no_auth=True)
            try:
                service.start()
                missing = service._server.json_call("get_task", {"task_id": "missing-task"})
                self.assertFalse(missing["ok"])
                self.assertEqual(missing["status"], 404)
                self.assertIn("error", missing)
            finally:
                service.stop(full_cleanup=True)


if __name__ == "__main__":
    unittest.main()