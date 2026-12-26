# -*- coding: utf-8 -*-
"""Tests for hub_runtime_backends: CPU / CUDA / vLLM backend selection, detection, API."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
for entry in (str(SRC), str(ROOT / "tests")):
    if entry not in sys.path:
        sys.path.insert(0, entry)

import hub_llama as hl  # noqa: E402
import hub_runtime_backends as rb  # noqa: E402


def _write_minimal_gguf(path: Path) -> None:
    import struct
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = bytearray()
    buf += b"GGUF"
    buf += struct.pack("<I", 3)
    buf += struct.pack("<Q", 0)
    buf += struct.pack("<Q", 1)
    key = b"general.architecture"
    buf += struct.pack("<Q", len(key)) + key
    buf += struct.pack("<I", 8)
    val = b"llama"
    buf += struct.pack("<Q", len(val)) + val
    path.write_bytes(bytes(buf))


class _Tmp(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name)
        self.addCleanup(self._td.cleanup)
        self.cpu_bin = self.root / "llama-cpu" / ("llama-server.exe" if rb.os.name == "nt" else "llama-server")
        self.cuda_bin = self.root / "llama-cuda" / ("llama-server.exe" if rb.os.name == "nt" else "llama-server")
        for p in (self.cpu_bin, self.cuda_bin):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"fake llama-server")
        self.model = self.root / "models" / "demo-8b-Q4_K_M.gguf"
        _write_minimal_gguf(self.model)

    def _raw_config(self, **runtime):
        rt = {
            "backend": "auto",
            "cpu_binary": "",
            "cuda_binary": "",
            "apply_agent": True,
            "vllm": {
                "enabled": False,
                "python": "",
                "binary": "",
                "model": "",
                "host": "127.0.0.1",
                "port": 19210,
                "log_dir": str(self.root / "logs" / "vllm"),
                "startup_timeout_s": 20,
                "stop_timeout_s": 3,
            },
        }
        rt.update(runtime)
        return {
            "version": 1,
            "workspace": str(self.root / "ws"),
            "agent": {"provider": "local", "model": "", "backend_url": ""},
            "deployment": {"host": "127.0.0.1", "port": 19444},
            "llama": {
                "enabled": False,
                "binary": "",
                "binary_candidates": [str(self.cpu_bin), str(self.cuda_bin)],
                "model_dirs": [str(self.root / "models")],
                "host": "127.0.0.1",
                "port": 18096,
                "api_key": "",
                "profile": "balanced",
                "log_dir": str(self.root / "logs" / "llama"),
            },
            "runtime": rt,
        }

    def _fake_probe_binary(self, binary, config=None):
        low = str(binary).lower()
        cuda = "cuda" in low
        return {
            "ok": True,
            "binary": binary,
            "version": "b4000" if cuda else "b3800",
            "build": "built with CUDA" if cuda else "built with CPU",
            "devices": ["CUDA0: Test GPU 24GB"] if cuda else [],
            "help_options": ["--ctx-size"],
            "error": "",
        }


class ConfigTests(unittest.TestCase):
    def test_runtime_defaults_and_aliases(self):
        cfg = rb.RuntimeConfig.from_dict({})
        self.assertEqual(cfg.backend, "auto")
        self.assertEqual(cfg.vllm.port, 19210)
        self.assertEqual(cfg.vllm.tensor_parallel_size, 1)
        self.assertTrue(cfg.apply_agent)
        self.assertEqual(rb.RuntimeConfig.from_dict({"backend": "gpu"}).backend, "cuda")
        self.assertEqual(rb.RuntimeConfig.from_dict({"backend": "llama.cpp"}).backend, "cpu")
        self.assertEqual(rb.RuntimeConfig.from_dict({"backend": "nope"}).backend, "auto")
        self.assertEqual(rb.RuntimeConfig.from_dict({"backend": "VLLM"}).backend, "vllm")

    def test_vllm_public_masks_secrets(self):
        cfg = rb.VllmConfig.from_dict({
            "api_key": "sk-vllm-secret",
            "model": "Qwen/Qwen2.5-7B-Instruct",
            "env": {"HF_TOKEN": "hf-secret", "CUDA_VISIBLE_DEVICES": "0,1"},
            "tensor_parallel_size": 2,
            "gpu_memory_utilization": 0.85,
            "max_model_len": 8192,
            "max_num_seqs": 32,
            "trust_remote_code": True,
        })
        pub = cfg.to_public()
        self.assertNotIn("sk-vllm-secret", json.dumps(pub))
        self.assertTrue(pub["api_key_set"])
        self.assertEqual(pub["env"]["HF_TOKEN"], "***")
        self.assertEqual(pub["env"]["CUDA_VISIBLE_DEVICES"], "0,1")
        self.assertEqual(pub["tensor_parallel_size"], 2)
        self.assertEqual(pub["max_model_len"], 8192)
        self.assertEqual(pub["base_url"], "http://127.0.0.1:19210/v1")

    def test_default_runtime_settings_shape(self):
        settings = rb.default_runtime_settings()
        self.assertEqual(settings["backend"], "auto")
        self.assertIn("vllm", settings)
        self.assertEqual(settings["vllm"]["host"], "127.0.0.1")
        self.assertEqual(settings["vllm"]["port"], 19210)


class BinaryResolutionTests(_Tmp):
    def test_cpu_and_cuda_binary_classification(self):
        rt = rb.RuntimeConfig.from_dict({"backend": "auto"})
        llama_raw = {"binary_candidates": [str(self.cuda_bin), str(self.cpu_bin)]}
        cpu_bin, cpu_src = rb.resolve_cpu_binary(rt, llama_raw)
        cuda_bin, cuda_src = rb.resolve_cuda_binary(rt, llama_raw)
        self.assertEqual(Path(cpu_bin), self.cpu_bin)
        self.assertEqual(cpu_src, "auto:cpu-build")
        self.assertEqual(Path(cuda_bin), self.cuda_bin)
        self.assertEqual(cuda_src, "auto:cuda-build")

    def test_explicit_binary_overrides(self):
        other_cpu = self.root / "custom" / "my-llama-server"
        other_cpu.parent.mkdir(parents=True)
        other_cpu.write_bytes(b"fake")
        rt = rb.RuntimeConfig.from_dict({
            "backend": "cpu",
            "cpu_binary": str(other_cpu),
            "cuda_binary": str(self.cuda_bin),
        })
        cpu_bin, cpu_src = rb.resolve_cpu_binary(rt, {"binary_candidates": [str(self.cpu_bin)]})
        self.assertEqual(Path(cpu_bin), other_cpu)
        self.assertEqual(cpu_src, "runtime.cpu_binary")
        cuda_bin, cuda_src = rb.resolve_cuda_binary(rt, {})
        self.assertEqual(Path(cuda_bin), self.cuda_bin)
        self.assertEqual(cuda_src, "runtime.cuda_binary")

    def test_apply_runtime_to_llama_config(self):
        llama_raw = {
            "binary_candidates": [str(self.cpu_bin), str(self.cuda_bin)],
            "profile": "balanced",
            "model_dirs": [str(self.root / "models")],
        }
        cfg = hl.LlamaRuntimeConfig.from_dict(llama_raw)
        cfg_cpu = rb.apply_runtime_to_llama_config(
            hl.LlamaRuntimeConfig.from_dict(llama_raw),
            llama_raw,
            {"backend": "cpu"},
        )
        self.assertEqual(Path(cfg_cpu.binary), self.cpu_bin)
        self.assertEqual(cfg_cpu.profile, "cpu-only")
        cfg_cuda = rb.apply_runtime_to_llama_config(cfg, llama_raw, {"backend": "cuda"})
        self.assertEqual(Path(cfg_cuda.binary), self.cuda_bin)
        self.assertEqual(cfg_cuda.profile, "balanced")
        # 自定义预设不被强制覆盖
        custom_raw = dict(llama_raw, profile="my-preset", profiles={"my-preset": {"ctx_size": 2048}})
        cfg_custom = rb.apply_runtime_to_llama_config(
            hl.LlamaRuntimeConfig.from_dict(custom_raw),
            custom_raw,
            {"backend": "cpu"},
        )
        self.assertEqual(cfg_custom.profile, "my-preset")

    def test_manager_from_hub_config_respects_runtime(self):
        cfg = self._raw_config(backend="cpu")
        mgr = hl.manager_from_hub_config(cfg)
        self.assertEqual(Path(mgr.config.binary), self.cpu_bin)
        self.assertEqual(mgr.config.profile, "cpu-only")
        cfg_cuda = self._raw_config(backend="cuda")
        mgr_cuda = hl.manager_from_hub_config(cfg_cuda)
        self.assertEqual(Path(mgr_cuda.config.binary), self.cuda_bin)
        self.assertEqual(mgr_cuda.config.profile, "balanced")


class DetectBackendsTests(_Tmp):
    def test_auto_prefers_cuda_then_cpu(self):
        cfg = self._raw_config(backend="auto")
        with mock.patch.object(hl, "probe_hardware", return_value={"gpus": [{"name": "Test GPU"}], "cpu_count": 8}), \
             mock.patch.object(hl, "probe_binary", side_effect=self._fake_probe_binary), \
             mock.patch.object(rb, "probe_vllm_runtime", return_value={"installed": False, "error": "未安装 vLLM"}):
            report = rb.detect_backends(cfg, probe=True)
        self.assertTrue(report["ok"])
        self.assertEqual(report["selected"], "auto")
        self.assertEqual(report["effective"], "cuda")
        self.assertTrue(report["usable"])
        by_id = {b["id"]: b for b in report["backends"]}
        self.assertTrue(by_id["cuda"]["available"])
        self.assertTrue(by_id["cuda"]["active"])
        self.assertTrue(by_id["cpu"]["available"])
        self.assertFalse(by_id["vllm"]["available"])
        self.assertEqual(by_id["vllm"]["status"], "missing")

    def test_auto_falls_back_to_cpu_without_gpu(self):
        cfg = self._raw_config(backend="auto")
        no_device_probe = lambda binary, config=None: {  # noqa: E731
            "ok": True, "binary": binary, "version": "b4000", "build": "built with CUDA",
            "devices": [], "help_options": ["--ctx-size"], "error": "",
        }
        with mock.patch.object(hl, "probe_hardware", return_value={"gpus": [], "cpu_count": 4}), \
             mock.patch.object(hl, "probe_binary", side_effect=no_device_probe), \
             mock.patch.object(rb, "probe_vllm_runtime", return_value={"installed": False, "error": "未安装 vLLM"}):
            report = rb.detect_backends(cfg, probe=True)
        self.assertEqual(report["effective"], "cpu")
        by_id = {b["id"]: b for b in report["backends"]}
        self.assertFalse(by_id["cuda"]["available"])
        self.assertEqual(by_id["cuda"]["status"], "no_gpu")

    def test_vllm_selected_and_needs_model(self):
        cfg = self._raw_config(backend="vllm")
        installed = {
            "installed": True, "kind": "python", "python": "/usr/bin/python3", "binary": "",
            "version": "0.8.5", "error": "",
        }
        with mock.patch.object(hl, "probe_hardware", return_value={"gpus": [], "cpu_count": 4}), \
             mock.patch.object(hl, "probe_binary", side_effect=self._fake_probe_binary), \
             mock.patch.object(rb, "probe_vllm_runtime", return_value=installed):
            report = rb.detect_backends(cfg, probe=True)
        by_id = {b["id"]: b for b in report["backends"]}
        self.assertEqual(by_id["vllm"]["status"], "needs_model")
        self.assertFalse(by_id["vllm"]["available"])
        self.assertFalse(report["usable"])
        cfg["runtime"]["vllm"]["model"] = "Qwen/Qwen2.5-7B-Instruct"
        cfg["runtime"]["vllm"]["served_model_name"] = "qwen-chat"
        cfg["runtime"]["vllm"]["tensor_parallel_size"] = 2
        with mock.patch.object(hl, "probe_hardware", return_value={"gpus": [], "cpu_count": 4}), \
             mock.patch.object(hl, "probe_binary", side_effect=self._fake_probe_binary), \
             mock.patch.object(rb, "probe_vllm_runtime", return_value=installed):
            report = rb.detect_backends(cfg, probe=True)
        by_id = {b["id"]: b for b in report["backends"]}
        self.assertTrue(by_id["vllm"]["available"])
        self.assertIn("TP2", by_id["vllm"]["detail"])
        self.assertTrue(report["usable"])
        self.assertEqual(report["effective"], "vllm")

    def test_cpu_missing_binary(self):
        cfg = self._raw_config(backend="cpu")
        cfg["llama"]["binary_candidates"] = []
        cfg["runtime"]["cpu_binary"] = ""
        with mock.patch.object(hl, "probe_hardware", return_value={"gpus": [], "cpu_count": 4}), \
             mock.patch.object(hl, "_candidate_binary_paths", return_value=[]), \
             mock.patch.object(rb.shutil, "which", return_value=None), \
             mock.patch.object(rb, "probe_vllm_runtime", return_value={"installed": False, "error": "x"}):
            report = rb.detect_backends(cfg, probe=True)
        by_id = {b["id"]: b for b in report["backends"]}
        self.assertFalse(by_id["cpu"]["available"])
        self.assertEqual(by_id["cpu"]["status"], "missing")
        self.assertFalse(report["usable"])


class VllmArgvTests(_Tmp):
    def test_python_argv_flags(self):
        cfg = rb.VllmConfig.from_dict({
            "python": sys.executable,
            "model": "Qwen/Qwen2.5-7B-Instruct",
            "host": "127.0.0.1",
            "port": 19210,
            "served_model_name": "qwen-chat",
            "dtype": "float16",
            "tensor_parallel_size": 2,
            "pipeline_parallel_size": 2,
            "gpu_memory_utilization": 0.9,
            "max_model_len": 8192,
            "max_num_seqs": 16,
            "trust_remote_code": True,
            "enforce_eager": True,
            "api_key": "sk-vllm",
            "extra_args": ["--enable-prefix-caching"],
        })
        argv, warnings = rb.build_vllm_argv(cfg, {"installed": True, "kind": "python", "python": sys.executable})
        self.assertEqual(warnings, [])
        self.assertEqual(argv[0], sys.executable)
        self.assertIn("vllm.entrypoints.openai.api_server", argv)
        for flag in ("--model", "--host", "--port", "--served-model-name", "--dtype", "--tensor-parallel-size",
                     "--pipeline-parallel-size", "--gpu-memory-utilization", "--max-model-len",
                     "--max-num-seqs", "--trust-remote-code", "--enforce-eager", "--api-key"):
            self.assertIn(flag, argv, flag)
        self.assertIn("--enable-prefix-caching", argv)
        redacted = rb.redact_vllm_argv(argv)
        self.assertIn("sk-vllm", argv)
        self.assertNotIn("sk-vllm", redacted)
        self.assertIn("***", redacted)

    def test_binary_argv_uses_serve(self):
        cfg = rb.VllmConfig.from_dict({"binary": str(self.cpu_bin), "model": "org/model"})
        argv, _warn = rb.build_vllm_argv(cfg, {"installed": True, "kind": "binary", "binary": str(self.cpu_bin)})
        self.assertEqual(argv[1], "serve")
        self.assertEqual(argv[2], "org/model")

    def test_start_without_model_raises(self):
        cfg = rb.VllmConfig.from_dict({"log_dir": str(self.root / "logs" / "vllm")})
        mgr = rb.VllmServerManager(cfg)
        with self.assertRaises(rb.VllmError):
            mgr.start(wait=False)
        st = mgr.status(probe=False)
        self.assertEqual(st["phase"], "stopped")
        self.assertFalse(st["running"])


class ApplySelectionTests(_Tmp):
    def test_select_cpu_updates_llama_and_agent(self):
        data = self._raw_config(backend="auto")
        info = rb.apply_backend_selection(data, "cpu")
        self.assertEqual(data["runtime"]["backend"], "cpu")
        self.assertEqual(data["llama"]["profile"], "cpu-only")
        self.assertTrue(data["llama"]["enabled"])
        self.assertEqual(data["agent"]["provider"], "local")
        self.assertEqual(data["agent"]["backend_url"], "http://127.0.0.1:18096/v1")
        self.assertTrue(data["agent"]["model"].endswith("demo-8b-Q4_K_M.gguf"))
        self.assertTrue(info["agent"]["applied"])

    def test_select_vllm_updates_runtime_agent_with_vllm_updates(self):
        data = self._raw_config(backend="auto")
        info = rb.apply_backend_selection(
            data,
            "vllm",
            vllm_updates={"model": "Qwen/Qwen2.5-7B-Instruct", "served_model_name": "qwen-chat",
                          "port": 19211, "tensor_parallel_size": 2, "api_key": "sk-vllm"},
        )
        self.assertEqual(data["runtime"]["backend"], "vllm")
        vllm = data["runtime"]["vllm"]
        self.assertEqual(vllm["port"], 19211)
        self.assertEqual(vllm["tensor_parallel_size"], 2)
        self.assertTrue(vllm["enabled"])
        self.assertEqual(data["agent"]["backend_url"], "http://127.0.0.1:19211/v1")
        self.assertEqual(data["agent"]["model"], "qwen-chat")
        self.assertEqual(data["agent"]["api_key"], "sk-vllm")
        self.assertEqual(info["agent"]["service"], "vllm")

    def test_auto_does_not_touch_agent(self):
        data = self._raw_config(backend="cuda")
        data["agent"]["backend_url"] = "http://example.invalid/v1"
        info = rb.apply_backend_selection(data, "auto")
        self.assertFalse(info["agent"]["applied"])
        self.assertEqual(data["agent"]["backend_url"], "http://example.invalid/v1")

    def test_invalid_backend_raises(self):
        with self.assertRaises(ValueError):
            rb.apply_backend_selection(self._raw_config(), "tpu")

    def test_apply_agent_disabled(self):
        data = self._raw_config(backend="auto", apply_agent=False)
        rb.apply_backend_selection(data, "cpu")
        self.assertEqual(data["agent"].get("backend_url", ""), "")


class ServiceAndApiTests(_Tmp):
    def _write_cfg(self, **runtime):
        cfg_path = self.root / "z_agenthub.json"
        cfg_path.write_text(json.dumps(self._raw_config(**runtime), ensure_ascii=False, indent=2), encoding="utf-8")
        (self.root / "ws").mkdir(parents=True, exist_ok=True)
        return cfg_path

    def test_handle_runtime_api_get_select(self):
        cfg_path = self._write_cfg()
        service = rb.RuntimeBackendService(rb._load_hub_config(str(cfg_path)), config_path=cfg_path)
        with mock.patch.object(hl, "probe_hardware", return_value={"gpus": [{"name": "Test GPU"}]}), \
             mock.patch.object(hl, "probe_binary", side_effect=self._fake_probe_binary), \
             mock.patch.object(rb, "probe_vllm_runtime", return_value={"installed": False, "error": "未安装"}):
            code, data = rb.handle_runtime_api(service, "GET", ["backends"], {"probe": ["1"]}, None)
            self.assertEqual(code, 200)
            self.assertEqual(data["effective"], "cuda")
            code, data = rb.handle_runtime_api(service, "POST", ["select"], {}, {"backend": "cpu", "probe": False})
            self.assertEqual(code, 200)
            self.assertTrue(data["saved"])
            self.assertEqual(data["selected"], "cpu")
            self.assertEqual(data["selection"]["backend"], "cpu")
        disk = json.loads(cfg_path.read_text(encoding="utf-8"))
        self.assertEqual(disk["runtime"]["backend"], "cpu")
        self.assertEqual(disk["llama"]["profile"], "cpu-only")
        self.assertEqual(disk["agent"]["backend_url"], "http://127.0.0.1:18096/v1")
        with mock.patch.object(hl, "probe_hardware", return_value={"gpus": [], "cpu_count": 4}), \
             mock.patch.object(hl, "probe_binary", side_effect=self._fake_probe_binary), \
             mock.patch.object(rb, "probe_vllm_runtime", return_value={"installed": False, "error": "未安装"}):
            code, data = rb.handle_runtime_api(service, "POST", ["select"], {}, {"backend": "tpu"})
            self.assertEqual(code, 400)
            code, data = rb.handle_runtime_api(service, "GET", ["nope"], {}, None)
            self.assertEqual(code, 404)
            code, data = rb.handle_runtime_api(service, "GET", ["status"], {}, None)
            self.assertEqual(code, 200)
            self.assertIn("services", data)
            self.assertEqual(data["services"]["llama"]["phase"], "stopped")
            code, data = rb.handle_runtime_api(service, "POST", ["stop"], {}, {})
            self.assertEqual(code, 200)
            self.assertTrue(data["ok"])
            code, data = rb.handle_runtime_api(service, "GET", ["logs"], {"lines": ["10"]}, None)
            self.assertEqual(code, 200)
            self.assertIn("lines", data)
            code, data = rb.handle_runtime_api(service, "GET", ["config"], {}, None)
            self.assertEqual(code, 200)
            self.assertEqual(data["runtime"]["backend"], "cpu")

    def test_hub_server_routes_and_reload(self):
        cfg_path = self._write_cfg()
        import hub_server

        app = hub_server.HubServerApp(cfg_path, no_auth=True, host="127.0.0.1", port=19445)
        self.addCleanup(app.close)
        with mock.patch.object(hl, "probe_hardware", return_value={"gpus": [{"name": "Test GPU"}]}), \
             mock.patch.object(hl, "probe_binary", side_effect=self._fake_probe_binary), \
             mock.patch.object(rb, "probe_vllm_runtime", return_value={"installed": False, "error": "未安装"}):
            code, data = app.dispatch_api("GET", "/api/runtime/backends", token="")
            self.assertEqual(code, 200)
            self.assertEqual(data["selected"], "auto")
            self.assertEqual(data["effective"], "cuda")
            code, data = app.dispatch_api("POST", "/api/runtime/select", {"backend": "cpu", "probe": False}, token="")
            self.assertEqual(code, 200)
            self.assertTrue(data.get("saved"))
            self.assertEqual(data.get("selected"), "cpu")
            code, data = app.dispatch_api("GET", "/api/runtime/status", token="")
            self.assertEqual(code, 200)
            self.assertEqual(data["selected"], "cpu")
            # 重载后 agent 指向所选 llama 后端
            runtime = app.runtimes["default"]
            self.assertEqual(runtime.config.runtime["backend"], "cpu")
            self.assertEqual(runtime.config.agent["backend_url"], "http://127.0.0.1:18096/v1")
            # llama 管理器的默认预设同步为 cpu-only
            self.assertEqual(runtime.llama_manager.config.profile, "cpu-only")

    def test_cli_backends_json(self):
        cfg_path = self._write_cfg()
        buf = io.StringIO()
        with mock.patch.object(hl, "probe_hardware", return_value={"gpus": [], "cpu_count": 4}), \
             mock.patch.object(hl, "probe_binary", side_effect=self._fake_probe_binary), \
             mock.patch.object(rb, "probe_vllm_runtime", return_value={"installed": False, "error": "x"}), \
             contextlib.redirect_stdout(buf):
            code = rb._cli_main(["--config", str(cfg_path), "backends", "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["selected"], "auto")


class HubSetupRuntimeTests(_Tmp):
    def setUp(self):
        super().setUp()
        self.app = self.root / "app"
        self.data = self.root / "data"
        (self.app / "wiki" / "app" / "config").mkdir(parents=True)
        (self.app / "z_agenthub.example.json").write_text(
            (ROOT / "z_agenthub.example.json").read_text(encoding="utf-8"), encoding="utf-8"
        )
        (self.app / "wiki" / "app" / "config" / "service.json").write_text(
            json.dumps({"app": "Wiki", "host": "0.0.0.0", "port": 8790, "submit_token": "", "admin_token": "",
                        "allow_direct_put": True, "mcp": {"http_enabled": True, "token": ""},
                        "agenthub": {"base_url": ""}, "rag": {"base_url": "", "auto_push": False}}, ensure_ascii=False),
            encoding="utf-8",
        )

    def test_init_install_writes_runtime_defaults(self):
        import hub_setup

        hub_setup.init_install(self.app, self.data, version="1.1.3")
        hub = json.loads((self.app / "z_agenthub.json").read_text(encoding="utf-8"))
        self.assertIn("runtime", hub)
        self.assertEqual(hub["runtime"]["backend"], "auto")
        self.assertEqual(hub["runtime"]["vllm"]["port"], 19210)
        self.assertEqual(hub["install_version"], "1.1.3")

    def test_configure_runtime_backend_cli(self):
        import hub_setup

        hub_setup.init_install(self.app, self.data)
        cfg_path = self.app / "z_agenthub.json"
        hub_setup.configure_config(
            cfg_path,
            runtime_backend="vllm",
            vllm_model="Qwen/Qwen2.5-7B-Instruct",
            vllm_port=19215,
            vllm_tensor_parallel_size=2,
            vllm_served_model_name="qwen-chat",
            cuda_binary=str(self.cuda_bin),
            cpu_binary=str(self.cpu_bin),
        )
        hub = json.loads(cfg_path.read_text(encoding="utf-8"))
        self.assertEqual(hub["runtime"]["backend"], "vllm")
        self.assertEqual(hub["runtime"]["vllm"]["port"], 19215)
        self.assertEqual(hub["runtime"]["vllm"]["tensor_parallel_size"], 2)
        self.assertEqual(hub["runtime"]["cuda_binary"], str(self.cuda_bin))
        self.assertEqual(hub["runtime"]["cpu_binary"], str(self.cpu_bin))
        self.assertEqual(hub["agent"]["backend_url"], "http://127.0.0.1:19215/v1")
        self.assertEqual(hub["agent"]["model"], "qwen-chat")
        # 再切 CPU：agent 指向 llama 默认端口
        hub_setup.configure_config(cfg_path, runtime_backend="cpu")
        hub = json.loads(cfg_path.read_text(encoding="utf-8"))
        self.assertEqual(hub["runtime"]["backend"], "cpu")
        self.assertEqual(hub["llama"]["profile"], "cpu-only")
        self.assertTrue(hub["agent"]["backend_url"].endswith("/v1"))

    def test_doctor_reports_runtime_backend(self):
        import hub_setup

        hub_setup.init_install(self.app, self.data)
        cfg_path = self.app / "z_agenthub.json"
        hub = json.loads(cfg_path.read_text(encoding="utf-8"))
        hub["rag"]["enabled"] = False
        hub["llama"]["binary_candidates"] = [str(self.cpu_bin), str(self.cuda_bin)]
        hub["runtime"]["backend"] = "cpu"
        hub["runtime"]["cpu_binary"] = str(self.cpu_bin)
        cfg_path.write_text(json.dumps(hub, ensure_ascii=False, indent=2), encoding="utf-8")
        with mock.patch.object(hl, "probe_hardware", return_value={"gpus": [], "cpu_count": 4}), \
             mock.patch.object(hl, "probe_binary", side_effect=self._fake_probe_binary), \
             mock.patch.object(rb, "probe_vllm_runtime", return_value={"installed": False, "error": "未安装"}):
            report = hub_setup.build_doctor_report(cfg_path)
        checks = {c["id"]: c for c in report["checks"]}
        self.assertIn("runtime_backend", checks)
        self.assertEqual(checks["runtime_backend"]["status"], "ok")
        self.assertIn("cpu", checks["runtime_backend"]["detail"])


    def test_vulkan_backend_and_bundled_runtime(self):
        self.assertIn("vulkan", rb.BACKEND_IDS)
        self.assertIn("vulkan", rb.AUTO_ORDER)
        self.assertEqual(rb.RuntimeConfig.from_dict({"backend": "vulkan"}).backend, "vulkan")
        self.assertEqual(rb.RuntimeConfig.from_dict({"backend": "vulkan-llama"}).backend, "vulkan")
        exe_name = "llama-server.exe" if rb.os.name == "nt" else "llama-server"
        root = self.root / "bundled-app"
        vk = root / "runtime" / "llama" / "vulkan" / exe_name
        vk.parent.mkdir(parents=True, exist_ok=True)
        vk.write_bytes(b"MZ" if rb.os.name == "nt" else b"#!/bin/sh\n")
        found = rb.find_bundled_llama_binary("vulkan", base_dir=str(root))
        self.assertEqual(Path(found), vk.resolve())
        self.assertEqual(rb.find_bundled_llama_binary("cpu", base_dir=str(root)), "")
        with mock.patch.object(hl, "probe_hardware", return_value={"gpus": [], "cpu_count": 4}), \
             mock.patch.object(hl, "probe_binary", return_value={"version": "b13723", "build": "built with Vulkan", "devices": []}), \
             mock.patch.object(rb, "probe_vllm_runtime", return_value={"installed": False, "error": "未安装"}):
            report = rb.detect_backends({"runtime": {"backend": "auto"}}, probe=False, base_dir=str(root))
        self.assertEqual(report["selected"], "auto")
        self.assertEqual(report["effective"], "vulkan")
        self.assertTrue(report["usable"])
        entry = next(b for b in report["backends"] if b["id"] == "vulkan")
        self.assertTrue(entry["available"])
        self.assertEqual(entry["source"], "bundled:runtime/llama/vulkan")
        with mock.patch.object(hl, "probe_hardware", return_value={"gpus": [], "cpu_count": 4}), \
             mock.patch.object(hl, "probe_binary", return_value={"version": "b13723", "build": "built with Vulkan", "devices": []}), \
             mock.patch.object(rb, "probe_vllm_runtime", return_value={"installed": False, "error": "未安装"}):
            probed = rb.detect_backends({"runtime": {"backend": "vulkan", "vulkan_binary": str(vk)}}, probe=True, base_dir=str(root))
        vk_entry = next(b for b in probed["backends"] if b["id"] == "vulkan")
        self.assertEqual(vk_entry["status"], "no_gpu")
        self.assertFalse(vk_entry["available"])
        with mock.patch.object(hl, "probe_hardware", return_value={"gpus": [], "cpu_count": 4}), \
             mock.patch.object(hl, "probe_binary", return_value={"version": "b13723", "build": "built with Vulkan", "devices": ["Vulkan0: Test iGPU"]}), \
             mock.patch.object(rb, "probe_vllm_runtime", return_value={"installed": False, "error": "未安装"}):
            ok_report = rb.detect_backends({"runtime": {"backend": "vulkan", "vulkan_binary": str(vk)}}, probe=True, base_dir=str(root))
        vk_ok = next(b for b in ok_report["backends"] if b["id"] == "vulkan")
        self.assertTrue(vk_ok["available"])
        self.assertIn("1 GPU", vk_ok["detail"])


if __name__ == "__main__":
    unittest.main()