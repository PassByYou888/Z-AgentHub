# -*- coding: utf-8 -*-
"""Tests for the local GPU capability bridge and the relay image endpoint."""
import base64
import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agent_tools import ToolRegistry  # noqa: E402
from hub_gpu import (  # noqa: E402
    GpuBridge,
    GpuConfig,
    GpuError,
    GpuRequestError,
    api_base,
    parse_size,
    register_gpu_tools,
)
from relay_server import RelayConfig, RelayError, RelayHTTPServer, RelayService  # noqa: E402

TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII="
)
TINY_B64 = base64.b64encode(TINY_PNG).decode("ascii")


class FakeGpuBackendHandler(BaseHTTPRequestHandler):
    """Serves OpenAI-like /v1/models, /v1/images/generations and /v1/chat/completions."""

    def log_message(self, fmt, *args):
        return

    def _send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.server.get_paths.append(self.path)
        if self.path.endswith("/models"):
            self._send_json({"data": [{"id": "fake-image-model"}]})
            return
        self._send_json({"error": "not found"}, status=404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        body = json.loads(raw.decode("utf-8"))
        self.server.posts.append({"path": self.path, "body": body})
        if self.path.endswith("/images/generations"):
            self._send_json({
                "created": 1735000000,
                "output_format": "png",
                "data": [{"b64_json": TINY_B64} for _ in range(int(body.get("n") or 1))],
            })
            return
        if self.path.endswith("/chat/completions"):
            self._send_json({
                "choices": [{"message": {"role": "assistant", "content": "图片里是一只猫"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            })
            return
        self._send_json({"error": "not found"}, status=404)


class GpuBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeGpuBackendHandler)
        cls.server.posts = []
        cls.server.get_paths = []
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.server.posts.clear()
        self.server.get_paths.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = GpuConfig.from_dict({
            "enabled": True,
            "image_backend_url": self.base,
            "image_model": "fake-image-model",
            "vision_backend_url": self.base + "/v1",
            "vision_model": "fake-vl",
            "output_dir": self.tmp.name,
        }, env={})
        self.bridge = GpuBridge(self.config)

    def test_config_env_fallback_and_helpers(self):
        cfg = GpuConfig.from_dict({}, env={
            "Z_AGENTHUB_IMAGE_BACKEND_URL": "http://127.0.0.1:7860",
            "Z_AGENTHUB_VISION_BACKEND_URL": "http://127.0.0.1:1234/v1",
            "Z_AGENTHUB_IMAGE_MODEL": "sdxl-turbo",
        })
        self.assertTrue(cfg.enabled)
        self.assertEqual(cfg.image_backend_url, "http://127.0.0.1:7860")
        self.assertEqual(api_base(cfg.image_backend_url), "http://127.0.0.1:7860/v1")
        self.assertEqual(api_base(cfg.vision_backend_url), "http://127.0.0.1:1234/v1")
        self.assertEqual(parse_size("512x768"), (512, 768))
        with self.assertRaises(GpuRequestError):
            parse_size("bad")

    def test_generate_image_sends_sd_cpp_extra_args_and_saves_file(self):
        result = self.bridge.generate_image("一只橘猫", size="512x512", steps=3, seed=7)
        self.assertTrue(result["ok"])
        self.assertEqual(result["steps"], 3)
        self.assertEqual(result["seed"], 7)
        self.assertEqual(len(result["images"]), 1)
        saved = Path(result["images"][0]["path"])
        self.assertTrue(saved.exists())
        self.assertEqual(saved.read_bytes(), TINY_PNG)
        self.assertNotIn("b64_json", result["images"][0])
        posted = self.server.posts[-1]
        self.assertTrue(posted["path"].endswith("/v1/images/generations"))
        prompt = posted["body"]["prompt"]
        self.assertIn("<sd_cpp_extra_args>", prompt)
        extra = json.loads(prompt.split("<sd_cpp_extra_args>")[1].split("</sd_cpp_extra_args>")[0])
        self.assertEqual(extra["sample_params"]["sample_steps"], 3)
        self.assertEqual(extra["sample_params"]["guidance"]["txt_cfg"], 1.0)
        self.assertEqual(extra["seed"], 7)
        self.assertEqual(posted["body"]["size"], "512x512")

    def test_generate_image_include_b64(self):
        result = self.bridge.generate_image("cat", include_b64=True)
        self.assertEqual(result["images"][0]["b64_json"], TINY_B64)

    def test_describe_image_sends_data_url(self):
        image_path = Path(self.tmp.name) / "probe.png"
        image_path.write_bytes(TINY_PNG)
        result = self.bridge.describe_image(str(image_path), question="图里是什么？")
        self.assertTrue(result["ok"])
        self.assertEqual(result["answer"], "图片里是一只猫")
        posted = self.server.posts[-1]
        self.assertTrue(posted["path"].endswith("/v1/chat/completions"))
        content = posted["body"]["messages"][0]["content"]
        self.assertEqual(content[0]["text"], "图里是什么？")
        self.assertTrue(content[1]["image_url"]["url"].startswith("data:image/png;base64,"))
        self.assertEqual(posted["body"]["model"], "fake-vl")

    def test_status_probes_backends(self):
        status = self.bridge.status()
        self.assertTrue(status["ok"])
        self.assertTrue(status["image"]["ok"])
        self.assertEqual(status["image"]["models"], ["fake-image-model"])
        self.assertTrue(status["vision"]["ok"])

    def test_disabled_bridge_reports_not_configured(self):
        bridge = GpuBridge(GpuConfig.from_dict({}, env={}))
        self.assertFalse(bridge.enabled)
        self.assertFalse(bridge.status()["ok"])
        with self.assertRaises(GpuError):
            bridge.generate_image("cat")

    def test_register_gpu_tools(self):
        registry = ToolRegistry()
        info = register_gpu_tools(registry, self.bridge, workspace=Path(self.tmp.name))
        self.assertTrue(info["ok"])
        self.assertEqual(sorted(info["registered"]), ["gpu_describe_image", "gpu_generate_image"])
        self.assertEqual(registry.tools["gpu_generate_image"].risk, "write")
        self.assertEqual(registry.tools["gpu_describe_image"].risk, "read")
        out = registry.call("gpu_generate_image", {"prompt": "一只橘猫"})
        self.assertTrue(out["ok"])
        self.assertTrue(Path(out["images"][0]["path"]).exists())
        image_path = Path(self.tmp.name) / "probe.png"
        image_path.write_bytes(TINY_PNG)
        vision = registry.call("gpu_describe_image", {"image": str(image_path)})
        self.assertTrue(vision["ok"])
        self.assertEqual(vision["answer"], "图片里是一只猫")


class RelayImagesTests(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeGpuBackendHandler)
        self.server.posts = []
        self.server.get_paths = []
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = RelayConfig(
            providers=["local"],
            default_provider="local",
            overrides={"local": {"base_url": self.base + "/v1", "api_key": "k", "model": "fake-vl"}},
            timeout=10,
            mcp_mode="off",
            image_backend_url=self.base,
            image_model="fake-image-model",
            gpu_output_dir=self.tmp.name,
        )
        self.service = RelayService(self.config, env={})

    def tearDown(self):
        self.service.close()
        self.server.shutdown()
        self.server.server_close()

    def test_handle_images_ok(self):
        result = self.service.handle_images({"prompt": "一只橘猫", "size": "256x256", "steps": 2})
        self.assertEqual(result["data"][0]["b64_json"], TINY_B64)
        meta = result["z_agenthub"]
        self.assertEqual(meta["provider"], "local-gpu")
        self.assertEqual(meta["size"], "256x256")
        self.assertEqual(meta["steps"], 2)
        self.assertEqual(len(meta["paths"]), 1)
        self.assertTrue(Path(meta["paths"][0]).exists())

    def test_handle_images_requires_prompt(self):
        with self.assertRaises(RelayError) as ctx:
            self.service.handle_images({})
        self.assertEqual(ctx.exception.status, 400)

    def test_handle_images_not_configured(self):
        service = RelayService(RelayConfig(providers=["local"], mcp_mode="off"), env={})
        try:
            with self.assertRaises(RelayError) as ctx:
                service.handle_images({"prompt": "cat"})
            self.assertEqual(ctx.exception.status, 503)
        finally:
            service.close()

    def test_http_images_and_gpu_status(self):
        httpd = RelayHTTPServer(("127.0.0.1", 0), self.service)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{httpd.server_port}"
        try:
            req = urllib.request.Request(
                base + "/v1/images/generations",
                data=json.dumps({"prompt": "一只橘猫", "size": "256x256"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(payload["data"][0]["b64_json"], TINY_B64)
            with urllib.request.urlopen(base + "/v1/gpu/status", timeout=10) as resp:
                status = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(status["ok"])
            self.assertTrue(status["image"]["ok"])
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()