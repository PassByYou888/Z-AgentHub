# -*- coding: utf-8 -*-
"""llama.cpp 运行时参数体系与兼容层单测（不依赖真实 llama-server / GPU）。"""
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import hub_llama as hl  # noqa: E402
import llama_options as lo  # noqa: E402
import llama_request_params as lrp  # noqa: E402
from local_agent import OpenAICompatibleClient  # noqa: E402
from relay_server import RelayService  # noqa: E402


# --------------------------------------------------------------------------
# 合成 GGUF：只写头部元数据，0 个张量，足以驱动 read_gguf_metadata
# --------------------------------------------------------------------------
def _gguf_str(text: str) -> bytes:
    raw = text.encode("utf-8")
    return struct.pack("<Q", len(raw)) + raw


def _write_gguf(path: Path, meta, *, version: int = 3) -> None:
    """meta: [(key, ('str'|'u32'|'f32'|'u64', value)), ...]"""
    chunks = [b"GGUF", struct.pack("<I", version), struct.pack("<Q", 0), struct.pack("<Q", len(meta))]
    for key, (typ, value) in meta:
        chunks.append(_gguf_str(key))
        if typ == "str":
            chunks.append(struct.pack("<I", 8) + _gguf_str(str(value)))
        elif typ == "u32":
            chunks.append(struct.pack("<I", 4) + struct.pack("<I", int(value)))
        elif typ == "f32":
            chunks.append(struct.pack("<I", 6) + struct.pack("<f", float(value)))
        elif typ == "u64":
            chunks.append(struct.pack("<I", 10) + struct.pack("<Q", int(value)))
        else:  # pragma: no cover
            raise ValueError(typ)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"".join(chunks))


def _llama_gguf_meta(**over):
    values = {
        "arch": "llama",
        "name": "Synthetic Llama",
        "ctx": 8192,
        "layers": 32,
        "embd": 4096,
        "head": 32,
        "head_kv": 8,
        "klen": 128,
        "vlen": 128,
    }
    values.update(over)
    a = values["arch"]
    return [
        ("general.architecture", ("str", a)),
        ("general.name", ("str", values["name"])),
        ("general.file_type", ("u32", 15)),
        (f"{a}.context_length", ("u32", values["ctx"])),
        (f"{a}.block_count", ("u32", values["layers"])),
        (f"{a}.embedding_length", ("u32", values["embd"])),
        (f"{a}.attention.head_count", ("u32", values["head"])),
        (f"{a}.attention.head_count_kv", ("u32", values["head_kv"])),
        (f"{a}.attention.key_length", ("u32", values["klen"])),
        (f"{a}.attention.value_length", ("u32", values["vlen"])),
    ]


class _Tmp(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name)
        self.addCleanup(self._td.cleanup)
        self.model = self.root / "models" / "demo-llama-8b-Q4_K_M.gguf"
        _write_gguf(self.model, _llama_gguf_meta())
        self.fake_binary = self.root / "llama-server.exe"
        self.fake_binary.write_bytes(b"not a real executable")

    def _config(self, **llama):
        raw = {
            "enabled": True,
            "binary": str(self.fake_binary),
            "model_dirs": [str(self.root / "models")],
            "host": "127.0.0.1",
            "port": 18080,
            "api_key": "sk-secret-test-key",
            "log_dir": str(self.root / "logs"),
            "startup_timeout_s": 5,
            "stop_timeout_s": 2,
        }
        raw.update(llama)
        return hl.LlamaRuntimeConfig.from_dict(raw, base_dir=str(self.root), workspace=str(self.root))


class OptionCatalogTests(unittest.TestCase):
    def test_catalog_coverage_and_indexes(self):
        self.assertGreaterEqual(len(lo.CATALOG), 282)
        self.assertGreaterEqual(len(lo.NAME_INDEX), 470)
        self.assertGreaterEqual(len(lo.ENV_INDEX), 170)
        for opt in lo.CATALOG.values():
            self.assertTrue(opt.summary or opt.summary_en, opt.name)
            self.assertIn(opt.kind, {"flag", "int", "str", "float", "enum", "csv", "list", "json"})

    def test_resolve_option_name_variants(self):
        def canon(text):
            found = lo.resolve_option_name(text)
            return found[0].name if found else None

        self.assertEqual(canon("ctx_size"), "--ctx-size")
        self.assertEqual(canon("--ctx-size"), "--ctx-size")
        self.assertEqual(canon("-c"), "--ctx-size")
        self.assertEqual(canon("n_gpu_layers"), "--gpu-layers")
        self.assertEqual(canon("--no-mmap"), "--mmap")
        self.assertIsNone(lo.resolve_option_name("--definitely-not-a-real-option"))

    def test_numeric_sampling_options_are_float(self):
        for name in ("--temp", "--top-p", "--min-p", "--repeat-penalty", "--presence-penalty"):
            opt = lo.get_option(name)
            self.assertIsNotNone(opt, name)
            self.assertEqual(opt.kind, "float", name)

    def test_catalog_public_groups(self):
        data = lo.catalog_public()
        self.assertEqual(data["total"], len(lo.CATALOG))
        self.assertEqual(len(data["categories"]), len(lo.CATEGORY_ORDER))
        gpu = lo.catalog_public(category="gpu")
        self.assertEqual(len(gpu["categories"]), 1)
        self.assertEqual(gpu["categories"][0]["category"], "gpu")

    def test_presets_reference_valid_options(self):
        for preset_name, options in hl.PRESETS.items():
            self.assertTrue(options, preset_name)
            for key in options:
                self.assertIsNotNone(lo.resolve_option_name(key), f"{preset_name}: {key}")
        for expected in ("balanced", "max-speed", "low-vram", "cpu-only", "long-context", "vision", "embedding", "rerank", "router", "hardened"):
            self.assertIn(expected, hl.PRESETS)


class CompatTranslateTests(_Tmp):
    def test_ollama_translation(self):
        res = hl.translate_compat("ollama", {"num_ctx": 8192, "num_gpu": 99, "num_thread": 16, "temperature": 0.3, "num_predict": 512})
        self.assertEqual(res["ecosystem"], "ollama")
        self.assertEqual(res["translated"].get("--ctx-size"), 8192)
        self.assertEqual(res["translated"].get("--gpu-layers"), 99)
        self.assertEqual(res["translated"].get("--threads"), 16)
        self.assertEqual(res["translated"].get("--temp"), 0.3)
        self.assertEqual(res["translated"].get("--predict"), 512)

    def test_lmstudio_boolean_and_gpu_offload(self):
        res = hl.translate_compat("lmstudio", {"contextLength": 4096, "gpuOffload": "max", "flashAttention": True, "useMmap": False})
        self.assertEqual(res["translated"].get("--ctx-size"), 4096)
        self.assertEqual(res["translated"].get("--flash-attn"), "on")
        self.assertEqual(res["translated"].get("--gpu-layers"), "auto")
        # useMmap=False 折叠为 --load-mode none
        self.assertEqual(res["translated"].get("--load-mode"), "none")
        res2 = hl.translate_compat("lmstudio", {"useMmap": True, "useMLock": True})
        self.assertEqual(res2["translated"].get("--load-mode"), "mmap+mlock")

    def test_unknown_ecosystem_and_unmapped_field(self):
        with self.assertRaises(hl.LlamaConfigError):
            hl.translate_compat("no-such-eco", {})
        res = hl.translate_compat("vllm", {"tensor_parallel_size": 2, "max_model_len": 8192})
        self.assertEqual(res["translated"].get("--ctx-size"), 8192)
        self.assertTrue(any(u["key"] == "tensor_parallel_size" for u in res["unmapped"]))

    def test_detect_ecosystem(self):
        self.assertEqual(hl.detect_ecosystem({"num_ctx": 4096, "num_gpu": 10}), "ollama")
        self.assertEqual(hl.detect_ecosystem({"contextLength": 4096, "gpuOffload": "max"}), "lmstudio")
        self.assertEqual(hl.detect_ecosystem({"max_model_len": 4096}), "vllm")

    def test_plan_with_compat_mode(self):
        cfg = self._config()
        plan = hl.build_plan(cfg, model=str(self.model), overrides={"num_ctx": 4096, "num_gpu": 0}, compat="ollama")
        joined = " ".join(plan["argv"])
        self.assertIn("--ctx-size 4096", joined)
        self.assertIn("--gpu-layers 0", joined)
        self.assertEqual(plan["unsupported"], [])


class RequestCompatTests(unittest.TestCase):
    def test_alias_rewrites_and_unknown_fields(self):
        payload = {"model": "m", "messages": [{"role": "user", "content": "hi"}]}
        lrp.apply_request_compat(payload, {
            "repetition_penalty": 1.1,
            "max_completion_tokens": 256,
            "id_slot": 2,
            "top_k": 40,
            "min_p": 0.05,
            "seed": 7,
            "stop": ["END"],
            "reasoning_effort": "none",
            "bogus_param": "x",
        })
        self.assertEqual(payload["repeat_penalty"], 1.1)
        self.assertEqual(payload["max_tokens"], 256)
        self.assertEqual(payload["slot_id"], 2)
        self.assertEqual(payload["top_k"], 40)
        self.assertEqual(payload["min_p"], 0.05)
        self.assertEqual(payload["seed"], 7)
        self.assertEqual(payload["stop"], ["END"])
        self.assertFalse(payload["chat_template_kwargs"]["enable_thinking"])
        self.assertNotIn("bogus_param", payload)
        self.assertIn("bogus_param", payload["_ignored_extra"])
        clean = lrp.strip_internal_fields(payload)
        self.assertFalse(any(k.startswith("_") for k in clean))

    def test_enable_thinking_and_thinking_budget(self):
        payload = {"model": "m", "messages": []}
        lrp.apply_request_compat(payload, {"enable_thinking": True, "thinking_budget": 1024})
        kk = payload["chat_template_kwargs"]
        self.assertTrue(kk["enable_thinking"])
        self.assertEqual(kk["thinking_budget"], 1024)

    def test_normalize_reasoning_effort(self):
        self.assertEqual(lrp.normalize_reasoning_effort("off"), "none")
        self.assertEqual(lrp.normalize_reasoning_effort("HIGH"), "high")
        self.assertEqual(lrp.normalize_reasoning_effort("none"), "none")
        self.assertIsNone(lrp.normalize_reasoning_effort("weird-value"))

    def test_extract_extra_params_and_compat_table(self):
        extra = lrp.extract_extra_params({
            "model": "m",
            "messages": [],
            "repeat_penalty": 1.05,
            "reasoning_effort": "low",
            "logprobs": True,
            "top_logprobs": 5,
            "json_schema": {"type": "object"},
            "unknown_field": 1,
        })
        self.assertEqual(extra.get("repeat_penalty"), 1.05)
        self.assertEqual(extra.get("reasoning_effort"), "low")
        self.assertTrue(extra.get("logprobs"))
        self.assertEqual(extra.get("top_logprobs"), 5)
        self.assertIn("json_schema", extra)
        self.assertNotIn("unknown_field", extra)
        self.assertNotIn("model", extra)
        table = lrp.compat_table()
        self.assertTrue(table["fields"])
        self.assertIn("messages", table["reserved"])

    def test_local_agent_build_payload_uses_compat_layer(self):
        client = OpenAICompatibleClient(base_url="http://127.0.0.1:18080/v1", api_key="x")
        payload = client._build_payload(
            "demo",
            [{"role": "user", "content": "hi"}],
            stream=False,
            max_tokens=64,
            extra={"repetition_penalty": 1.2, "reasoning_effort": "none", "made_up": 1},
        )
        self.assertEqual(payload["max_tokens"], 64)
        self.assertEqual(payload["repeat_penalty"], 1.2)
        self.assertFalse(payload["chat_template_kwargs"]["enable_thinking"])
        self.assertNotIn("made_up", payload)
        self.assertNotIn("_ignored_extra", payload)

    def test_relay_call_kwargs_forwards_extra(self):
        kwargs = RelayService._call_kwargs(object(), {
            "temperature": 0.2,
            "top_p": 0.9,
            "top_k": 32,
            "repeat_penalty": 1.1,
            "max_completion_tokens": 128,
            "reasoning_effort": "low",
            "stop": ["\n"],
        })
        self.assertEqual(kwargs["max_tokens"], 128)
        self.assertEqual(kwargs["temperature"], 0.2)
        extra = kwargs.get("extra") or {}
        self.assertEqual(extra.get("top_k"), 32)
        self.assertEqual(extra.get("repeat_penalty"), 1.1)
        self.assertEqual(extra.get("reasoning_effort"), "low")
        self.assertNotIn("temperature", extra)
        self.assertNotIn("top_p", extra)


class GgufAndModelTests(_Tmp):
    def test_read_gguf_metadata(self):
        info = hl.read_gguf_metadata(str(self.model))
        self.assertEqual(info.architecture, "llama")
        self.assertEqual(info.name, "Synthetic Llama")
        self.assertEqual(info.block_count, 32)
        self.assertEqual(info.context_length, 8192)
        self.assertEqual(info.head_count, 32)
        self.assertEqual(info.head_count_kv, 8)
        self.assertEqual(info.key_length, 128)
        self.assertEqual(info.value_length, 128)
        self.assertFalse(info.is_moe)
        self.assertEqual(info.file_size, self.model.stat().st_size)
        pub = info.to_public()
        self.assertEqual(pub["architecture"], "llama")
        self.assertIn("quant", pub)

    def test_read_gguf_metadata_errors(self):
        bad = self.root / "bad.gguf"
        bad.write_bytes(b"NOPE" + b"\x00" * 32)
        with self.assertRaises(hl.GgufError):
            hl.read_gguf_metadata(str(bad))
        with self.assertRaises(hl.GgufError):
            hl.read_gguf_metadata(str(self.root / "missing.gguf"))

    def test_resolve_model_by_name_and_fetch_mmproj(self):
        mmproj = self.model.parent / "mmproj-demo-F16.gguf"
        mmproj.write_bytes(b"mm")
        target = hl.resolve_model_target("demo-llama-8b", model_dirs=[str(self.root / "models")])
        self.assertEqual(Path(target["model"]), self.model.resolve()) if target["model"] != str(self.model) else None
        self.assertEqual(Path(target["model"]).name, self.model.name)
        self.assertTrue(target["mmproj"].endswith("mmproj-demo-F16.gguf"))

    def test_resolve_sharded_model(self):
        shard_dir = self.root / "models" / "big"
        shard_dir.mkdir(parents=True, exist_ok=True)
        a = shard_dir / "big-00001-of-00002.gguf"
        b = shard_dir / "big-00002-of-00002.gguf"
        _write_gguf(a, _llama_gguf_meta(layers=40))
        b.write_bytes(b"shard2")
        target = hl.resolve_model_target(str(a))
        self.assertEqual(len(target["shards"]), 2)
        self.assertTrue(target["shards"][0].endswith("big-00001-of-00002.gguf"))
        self.assertTrue(target["shards"][1].endswith("big-00002-of-00002.gguf"))

    def test_resolve_model_missing_raises(self):
        with self.assertRaises(hl.LlamaConfigError):
            hl.resolve_model_target("definitely-not-a-model-xyz", model_dirs=[str(self.root / "models")])
        with self.assertRaises(hl.LlamaConfigError):
            hl.resolve_model_target("")

    def test_scan_models(self):
        data = hl.scan_models([str(self.root / "models")], include_metadata=True)
        names = [m["name"] for m in data["models"]]
        self.assertTrue(any(n.startswith("demo-llama-8b-Q4_K_M") for n in names), names)
        self.assertTrue(data["dirs"][0]["exists"])


class MemoryAndArgvTests(_Tmp):
    def test_estimate_memory_kv_quant_and_cpu_mode(self):
        info = hl.read_gguf_metadata(str(self.model))
        hw = {"cpu_count": 16, "ram_total_mib": 65536, "ram_free_mib": 40000, "gpus": []}
        base = {"--ctx-size": 8192, "--gpu-layers": 0, "--device": "none"}
        f16 = hl.estimate_memory(info, dict(base), hw, total_weight_bytes=info.file_size)
        q8 = hl.estimate_memory(info, dict(base, **{"--cache-type-k": "q8_0", "--cache-type-v": "q8_0"}), hw, total_weight_bytes=info.file_size)
        self.assertLess(q8["cpu_total_mib"], f16["cpu_total_mib"])
        self.assertTrue(f16.get("summary"))
        self.assertTrue(q8.get("cpu_only"))
        self.assertFalse(q8.get("gpu_required_mib"))

    def test_estimate_memory_gpu_mode(self):
        info = hl.read_gguf_metadata(str(self.model))
        hw = {"cpu_count": 16, "ram_total_mib": 65536, "ram_free_mib": 40000,
              "gpus": [{"index": 0, "name": "Fake GPU", "vram_total_mib": 24576, "vram_free_mib": 22000}]}
        gpu = hl.estimate_memory(info, {"--ctx-size": 8192, "--gpu-layers": 99, "--flash-attn": "on"}, hw, total_weight_bytes=info.file_size)
        self.assertIn("gpu_required_mib", gpu)
        self.assertEqual(gpu["gpu_name"], "Fake GPU")
        self.assertTrue(gpu["fits_full_gpu"])
        self.assertGreater(gpu["gpu_required_mib"], 0)

    def test_build_argv_and_redaction(self):
        values = hl._PlanState()
        values.set("--model", str(self.model), "test")
        values.set("--ctx-size", 4096, "test")
        values.set("--temp", 0.7, "test")
        values.set("--flash-attn", "on", "test")
        values.set("--verbose", True, "test")
        values.set("--api-key", "sk-top-secret", "test")
        argv = hl.build_argv(values.values(), binary="llama-server")
        self.assertEqual(argv[0], "llama-server")
        joined = " ".join(argv)
        self.assertIn("--ctx-size 4096", joined)
        self.assertIn("--temp 0.7", joined)
        self.assertIn("--flash-attn on", joined)
        self.assertIn("--verbose", joined)
        redacted = hl.redact_argv(argv)
        self.assertNotIn("sk-top-secret", " ".join(redacted))
        self.assertIn("--api-key", redacted)
        self.assertNotIn("sk-top-secret", hl.render_command(argv))


class PlanTests(_Tmp):
    def _plan_cfg(self):
        return self._config(
            profile="balanced",
            profiles={"tiny": {"ctx_size": 2048, "flash_attn": "off"}},
            models={"demo-alias": {"path": str(self.model), "args": {"ctx_size": 1024, "threads": 8}}},
        )

    def test_priority_profile_then_model_args_then_overrides(self):
        cfg = self._plan_cfg()
        plan = hl.build_plan(cfg, model="demo-alias", profile="tiny", overrides={"ctx_size": 512})
        argv = plan["argv"]
        joined = " ".join(argv)
        self.assertIn("--ctx-size 512", joined)
        self.assertNotIn("--ctx-size 1024", joined)
        self.assertIn("--threads 8", joined)
        self.assertIn("--flash-attn off", joined)
        self.assertEqual(plan["alias"], "demo-alias")
        self.assertIn("--host 127.0.0.1", joined)
        self.assertIn("--port 18080", joined)
        self.assertIn("--api-key ***", plan["command"])
        self.assertNotIn("sk-secret-test-key", plan["command"])
        self.assertEqual(plan["unsupported"], [])

    def test_default_alias_is_model_stem(self):
        plan = hl.build_plan(self._plan_cfg(), model=str(self.model))
        self.assertEqual(plan["alias"], self.model.stem)

    def test_explicit_exclusions(self):
        cfg = self._plan_cfg()
        plan = hl.build_plan(cfg, model=str(self.model), overrides={"mmap": False, "log_disable": True})
        joined = " ".join(plan["argv"])
        self.assertIn("--no-mmap", joined)
        self.assertIn("--log-disable", joined)

    def test_list_and_csv_and_json_options(self):
        cfg = self._plan_cfg()
        plan = hl.build_plan(cfg, model=str(self.model), overrides={
            "lora": ["a.gguf", "b.gguf"],
            "chat_template": "hello world",
            "slot_save_path": str(self.root / "slots"),
        })
        joined = " ".join(plan["argv"])
        self.assertIn("--lora a.gguf", joined)
        self.assertIn("--lora b.gguf", joined)
        self.assertIn("--chat-template hello world", joined)

    def test_unknown_and_removed_and_deprecated(self):
        cfg = self._plan_cfg()
        with self.assertRaises(hl.LlamaConfigError):
            hl.build_plan(cfg, model=str(self.model), overrides={"totally_unknown_xyz": 1})
        removed = [o.name for o in lo.CATALOG.values() if o.removed]
        if removed:
            with self.assertRaises(hl.LlamaConfigError):
                hl.build_plan(cfg, model=str(self.model), overrides={removed[0]: True})
        deprecated = [o for o in lo.CATALOG.values() if o.deprecated and not o.removed]
        self.assertTrue(deprecated)
        dep = next((o for o in deprecated if o.kind == "flag"), deprecated[0])
        dep_value = True if dep.kind == "flag" else 1
        plan = hl.build_plan(cfg, model=str(self.model), overrides={dep.name: dep_value})
        self.assertTrue(plan["notes"] or plan["warnings"])

    def test_mutual_exclusion_chat_template(self):
        cfg = self._plan_cfg()
        with self.assertRaises(hl.LlamaConfigError):
            hl.build_plan(cfg, model=str(self.model), overrides={
                "chat_template": "chatml",
                "chat_template_file": str(self.root / "template.jinja"),
            })

    def test_warnings(self):
        cfg = self._plan_cfg()
        # 非回环监听且无 api key
        cfg_open = self._config(api_key="")
        plan = hl.build_plan(cfg_open, model=str(self.model), host="0.0.0.0")
        self.assertTrue(any("0.0.0.0" in w or "api-key" in w.lower() or "密钥" in w for w in plan["warnings"]))
        # ubatch > batch
        plan = hl.build_plan(cfg, model=str(self.model), overrides={"batch_size": 256, "ubatch_size": 512})
        self.assertTrue(any("ubatch" in w.lower() for w in plan["warnings"]))
        # json_schema + grammar 同时给出
        plan = hl.build_plan(cfg, model=str(self.model), overrides={
            "grammar": "root ::= \"a\"", "json_schema": json.dumps({"type": "object"})})
        self.assertTrue(any("grammar" in w.lower() or "json" in w.lower() for w in plan["warnings"]))
        # embedding + rerank
        plan = hl.build_plan(cfg, model=str(self.model), overrides={"embedding": True, "reranking": True})
        self.assertTrue(any("rerank" in w.lower() or "embedding" in w.lower() for w in plan["warnings"]))
        # flash-attn off + 量化 KV
        plan = hl.build_plan(cfg, model=str(self.model), overrides={"flash_attn": "off", "cache_type_k": "q8_0"})
        self.assertTrue(any("flash" in w.lower() for w in plan["warnings"]))
        # device none 与 gpu-layers > 0
        plan = hl.build_plan(cfg, model=str(self.model), overrides={"device": "none", "gpu_layers": 10})
        self.assertTrue(any("device" in w.lower() or "gpu" in w.lower() for w in plan["warnings"]))
        # 端口非法
        with self.assertRaises(hl.LlamaConfigError):
            hl.build_plan(cfg, model=str(self.model), port=70000)

    def test_ctx_beyond_training_length_warns(self):
        cfg = self._plan_cfg()
        plan = hl.build_plan(cfg, model=str(self.model), overrides={"ctx_size": 65536})
        self.assertTrue(any("上下文" in w or "ctx" in w.lower() for w in plan["warnings"]))

    def test_vision_preset_pairs_mmproj(self):
        mmproj = self.model.parent / "mmproj-demo-F16.gguf"
        mmproj.write_bytes(b"mm")
        cfg = self._plan_cfg()
        plan = hl.build_plan(cfg, model=str(self.model), profile="vision", overrides={"ctx_size": 2048})
        joined = " ".join(plan["argv"])
        self.assertIn("--mmproj", joined)
        self.assertTrue(plan["alias"])

    def test_estimate_and_warnings_present_in_plan(self):
        cfg = self._plan_cfg()
        plan = hl.build_plan(cfg, model=str(self.model))
        self.assertIn("estimate", plan)
        self.assertTrue(plan["estimate"].get("summary"))
        self.assertEqual(plan["model"], str(self.model))
        self.assertIn("warnings", plan)


class ManagerLifecycleTests(_Tmp):
    _FAKE_HW = {"cpu_count": 8, "ram_total_mib": 32768, "ram_free_mib": 16384, "gpus": []}
    _FAKE_PROBE = {"ok": False, "binary": "", "version": "", "build": "", "help_options": [], "flags": [], "devices": []}

    def _manager(self, **llama):
        llama.setdefault("models", {"demo-alias": {"path": str(self.model)}})
        llama.setdefault("profiles", {"tiny": {"ctx_size": 2048}})
        return hl.LlamaServerManager(self._config(**llama))

    def _patches(self):
        return [
            mock.patch.object(hl, "probe_hardware", return_value=dict(self._FAKE_HW)),
            mock.patch.object(hl, "probe_binary", return_value=dict(self._FAKE_PROBE)),
        ]

    def test_start_wait_false_status_stop(self):
        mgr = self._manager()

        class FakeProc:
            pid = 4321

            def poll(self):
                return None

            def wait(self, timeout=None):
                return 0

        fake_popen = mock.MagicMock()
        fake_popen.return_value = FakeProc()
        with mock.patch.object(hl.subprocess, "Popen", fake_popen), \
                self._patches()[0], self._patches()[1], \
                mock.patch.object(hl, "_pid_alive", side_effect=lambda pid: pid == 4321), \
                mock.patch.object(mgr, "_health", return_value={"reachable": True, "http_status": 200, "status": "ok"}), \
                mock.patch.object(mgr, "_models_probe", return_value=["demo-alias"]):
            started = mgr.start(model="demo-alias", wait=False)
            self.assertEqual(started["phase"], "running")
            self.assertTrue(started["running"])
            self.assertEqual(started["pid"], 4321)
            state_file = Path(mgr.state_file)
            state = json.loads(state_file.read_text(encoding="utf-8"))
            self.assertEqual(state["pid"], 4321)
            self.assertEqual(state["alias"], "demo-alias")
            self.assertNotIn("sk-secret-test-key", json.dumps(state, ensure_ascii=False))
            self.assertEqual(state["status"], "starting")

            # 第二次 start 检测到已在运行，不再拉起
            again = mgr.start(model="demo-alias", wait=False)
            self.assertTrue(again.get("already_running"))
            self.assertEqual(fake_popen.call_count, 1)

            st = mgr.status(probe=True)
            self.assertEqual(st["phase"], "running")
            self.assertEqual(st["served_models"], ["demo-alias"])
            self.assertIn("http://127.0.0.1:18080/v1", st["base_url"])

            logs = mgr.logs(50)
            self.assertTrue(Path(logs["log_file"]).is_file())
            self.assertTrue(any("llama-server" in line for line in logs["lines"]))

            terminated = []
            with mock.patch.object(hl, "_terminate_pid", side_effect=lambda pid, t=8.0: (terminated.append(pid) or True)):
                stopped = mgr.stop()
            self.assertTrue(stopped["ok"])
            self.assertEqual(terminated, [4321])
            self.assertEqual(mgr.status(probe=False)["phase"], "stopped")

    def test_start_wait_true_becomes_running(self):
        mgr = self._manager()

        class FakeProc:
            pid = 555

            def poll(self):
                return None

            def wait(self, timeout=None):
                return 0

        fake_popen = mock.MagicMock(return_value=FakeProc())
        with mock.patch.object(hl.subprocess, "Popen", fake_popen), \
                self._patches()[0], self._patches()[1], \
                mock.patch.object(hl, "_pid_alive", side_effect=lambda pid: pid == 555), \
                mock.patch.object(mgr, "_health", return_value={"reachable": True, "http_status": 200, "status": "ok"}), \
                mock.patch.object(mgr, "_models_probe", return_value=["demo-alias"]), \
                mock.patch.object(mgr, "_ensure_watchdog"):
            started = mgr.start(model="demo-alias", profile="tiny", wait=True, timeout=3)
            self.assertTrue(started["running"])
            self.assertFalse(started.get("already_running", False))
            state = json.loads(Path(mgr.state_file).read_text(encoding="utf-8"))
            self.assertEqual(state["status"], "running")
            self.assertEqual(state["profile"], "tiny")

    def test_start_failure_records_error(self):
        mgr = self._manager(startup_timeout_s=1)

        class DeadProc:
            pid = 777

            def poll(self):
                return 1

            def wait(self, timeout=None):
                return 1

        with mock.patch.object(hl.subprocess, "Popen", mock.MagicMock(return_value=DeadProc())), \
                self._patches()[0], self._patches()[1], \
                mock.patch.object(hl, "_pid_alive", return_value=False), \
                mock.patch.object(mgr, "_health", return_value={"reachable": False, "http_status": 0}), \
                mock.patch.object(hl, "_terminate_pid", return_value=True):
            failed = mgr.start(model="demo-alias", wait=True, timeout=1)
        self.assertFalse(failed["ok"])
        self.assertEqual(failed["phase"], "failed")
        state = json.loads(Path(mgr.state_file).read_text(encoding="utf-8"))
        self.assertEqual(state["status"], "failed")
        self.assertTrue(state["last_error"])
        self.assertEqual(mgr.status(probe=False)["phase"], "failed")

    def test_start_missing_model_raises(self):
        mgr = self._manager()
        with self.assertRaises(hl.LlamaConfigError):
            mgr.start(model="no-such-model", wait=False)

    def test_manager_from_hub_config_and_public_config(self):
        hub_cfg = {"llama": {"enabled": True, "port": 18081, "model_dirs": [str(self.root / "models")],
                             "api_key": "sk-secret-test-key", "binary": str(self.fake_binary)}}
        mgr = hl.manager_from_hub_config(hub_cfg, workspace=str(self.root))
        self.assertEqual(mgr.config.port, 18081)
        pub = mgr.config.to_public()
        self.assertNotIn("sk-secret-test-key", json.dumps(pub, ensure_ascii=False))


class HttpApiTests(_Tmp):
    def _manager(self):
        return hl.LlamaServerManager(self._config(
            profiles={"tiny": {"ctx_size": 2048}},
            models={"demo-alias": {"path": str(self.model), "args": {"ctx_size": 1024}}},
        ))

    def test_get_endpoints(self):
        mgr = self._manager()
        code, data = hl.handle_llama_api(mgr, "GET", ["options"], {}, None)
        self.assertEqual(code, 200)
        self.assertEqual(data["total"], len(lo.CATALOG))
        code, grouped = hl.handle_llama_api(mgr, "GET", ["options"], {"category": ["gpu"]}, None)
        self.assertEqual(code, 200)
        self.assertEqual(len(grouped["categories"]), 1)

        code, compat = hl.handle_llama_api(mgr, "GET", ["compat"], {}, None)
        self.assertEqual(code, 200)
        self.assertTrue(compat.get("request") or compat.get("fields") or compat.get("fields") is not None)

        code, presets = hl.handle_llama_api(mgr, "GET", ["presets"], {}, None)
        self.assertEqual(code, 200)
        names = [p["name"] for p in presets["presets"]]
        self.assertIn("balanced", names)
        self.assertIn("tiny", presets.get("custom_profiles", {}))

        code, status = hl.handle_llama_api(mgr, "GET", ["status"], {}, None)
        self.assertEqual(code, 200)
        self.assertEqual(status["phase"], "stopped")

        code, models = hl.handle_llama_api(mgr, "GET", ["models"], {}, None)
        self.assertEqual(code, 200)
        self.assertTrue(models["models"])

        code, logs = hl.handle_llama_api(mgr, "GET", ["logs"], {"lines": ["10"]}, None)
        self.assertEqual(code, 200)
        self.assertIn("lines", logs)

    def test_post_plan_translate_inspect_and_errors(self):
        mgr = self._manager()
        code, plan = hl.handle_llama_api(mgr, "POST", ["plan"], {}, {"model": str(self.model), "profile": "tiny"})
        self.assertEqual(code, 200)
        self.assertIn("--ctx-size 2048", plan["command"])
        self.assertNotIn("sk-secret-test-key", plan["command"])

        code, tr = hl.handle_llama_api(mgr, "POST", ["translate"], {}, {"ecosystem": "ollama", "params": {"num_ctx": 4096}})
        self.assertEqual(code, 200)
        self.assertEqual(tr["translated"].get("--ctx-size"), 4096)

        code, bad_tr = hl.handle_llama_api(mgr, "POST", ["translate"], {}, {"ecosystem": "nope", "params": {}})
        self.assertEqual(code, 400)

        code, bad = hl.handle_llama_api(mgr, "POST", ["plan"], {}, {"model": "no-such-model"})
        self.assertEqual(code, 400)
        self.assertFalse(bad.get("ok", True))

        code, inspect = hl.handle_llama_api(mgr, "POST", ["inspect"], {}, {"model": str(self.model)})
        self.assertEqual(code, 200)
        self.assertEqual(inspect["gguf"]["architecture"], "llama")

        code, missing = hl.handle_llama_api(mgr, "POST", ["start"], {}, {"model": "no-such-model"})
        self.assertEqual(code, 400)

        code, unknown = hl.handle_llama_api(mgr, "GET", ["definitely-not-real"], {}, None)
        self.assertEqual(code, 404)

        code, bad_method = hl.handle_llama_api(mgr, "POST", ["options"], {}, {})
        self.assertEqual(code, 404)

    def test_stop_when_not_running_is_ok(self):
        mgr = self._manager()
        with mock.patch.object(hl, "_pid_alive", return_value=False):
            code, data = hl.handle_llama_api(mgr, "POST", ["stop"], {}, {})
        self.assertEqual(code, 200)
        self.assertTrue(data.get("ok"))

    def test_hub_server_route_integration(self):
        import z_agenthub  # noqa: F401
        import hub_server
        from hub_config import HubConfig

        cfg_path = self.root / "z_agenthub.json"
        cfg_path.write_text(json.dumps({
            "version": 1,
            "workspace": str(self.root),
            "agent": {"provider": "local", "model": "fake-model", "max_steps": 3},
            "security": {"allow_outside_workspace": False, "checkpoints": {"enabled": False}},
            "llama": {
                "enabled": True,
                "binary": str(self.fake_binary),
                "model_dirs": [str(self.root / "models")],
                "port": 18082,
                "api_key": "sk-secret-test-key",
            },
        }, ensure_ascii=False), encoding="utf-8")
        app = hub_server.HubServerApp(cfg_path, no_auth=True, host="127.0.0.1", port=19355)
        self.addCleanup(app.close)
        code, data = app.dispatch_api("GET", "/api/llama/presets", token="")
        self.assertEqual(code, 200)
        self.assertIn("presets", data)
        code, data = app.dispatch_api("GET", "/api/llama/status", token="")
        self.assertEqual(code, 200)
        self.assertIn("phase", data)
        code, data = app.dispatch_api("POST", "/api/llama/translate", {"ecosystem": "ollama", "params": {"num_ctx": 2048}}, token="")
        self.assertEqual(code, 200)
        self.assertEqual(data["translated"]["--ctx-size"], 2048)
        code, data = app.dispatch_api("POST", "/api/llama/plan", {"model": str(self.model), "overrides": {"ctx_size": 2048}}, token="")
        self.assertEqual(code, 200)
        self.assertIn("--ctx-size 2048", data["command"])


class CliTests(_Tmp):
    def test_cli_plan_and_options(self):
        import contextlib
        import io
        import llama_cli

        cfg_path = self.root / "z_agenthub.json"
        cfg_path.write_text(json.dumps({
            "version": 1,
            "workspace": str(self.root),
            "llama": {
                "enabled": True,
                "binary": str(self.fake_binary),
                "model_dirs": [str(self.root / "models")],
                "port": 18083,
                "api_key": "sk-secret-test-key",
                "profiles": {"tiny": {"ctx_size": 2048}},
                "models": {"demo-alias": {"path": str(self.model)}},
            },
        }), encoding="utf-8")

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = llama_cli.main(["--config", str(cfg_path), "--json", "options", "--category", "gpu"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(len(data["categories"]), 1)

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = llama_cli.main(["--config", str(cfg_path), "plan", "--model", "demo-alias", "--profile", "tiny", "--set", "ctx_size=1024"])
        self.assertEqual(rc, 0)
        text = buf.getvalue()
        self.assertIn("--ctx-size 1024", text)
        self.assertNotIn("sk-secret-test-key", text)

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = llama_cli.main(["--config", str(cfg_path), "status", "--no-probe"])
        self.assertEqual(rc, 0)
        self.assertIn("stopped", buf.getvalue())


if __name__ == "__main__":
    unittest.main()