#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令行工具：查看 llama.cpp 参数目录、生成启动规划、管理 llama-server 进程。

用法示例：
    python src/llama_cli.py options --category gpu
    python src/llama_cli.py plan --model Qwen3-VL-4B-Instruct-Q4_K_M --profile vision
    python src/llama_cli.py plan --model model.gguf --set ctx_size=8192 --set flash_attn=on
    python src/llama_cli.py translate --ecosystem ollama --set num_ctx=8192 --set num_gpu=99
    python src/llama_cli.py start --model model.gguf --profile balanced
    python src/llama_cli.py status
    python src/llama_cli.py logs --lines 100
    python src/llama_cli.py stop

默认读取当前目录的 z_agenthub.json 的 ``llama`` 段（可用 --config 指定路径）。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


def _load_runtime_config(config_path: str, *, binary: Optional[str], model_dirs: Optional[List[str]], port: Optional[int]):
    here = Path(__file__).resolve().parent
    if str(here) not in sys.path:
        sys.path.insert(0, str(here))
    import hub_llama  # noqa: WPS433

    path = Path(config_path).expanduser()
    raw_llama: Dict[str, Any] = {}
    base_dir = path.parent if path.is_file() else Path.cwd()
    workspace = ""
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("llama"), dict):
                raw_llama = dict(data["llama"])
            if isinstance(data, dict) and data.get("workspace"):
                ws = Path(str(data["workspace"])).expanduser()
                workspace = str(ws if ws.is_absolute() else (base_dir / ws).resolve())
        except (OSError, json.JSONDecodeError) as exc:
            raise SystemExit(f"读取配置失败：{config_path}: {exc}")
    if binary:
        raw_llama["binary"] = binary
    if model_dirs:
        raw_llama["model_dirs"] = list(model_dirs)
    if port:
        raw_llama["port"] = port
    cfg = hub_llama.LlamaRuntimeConfig.from_dict(raw_llama, base_dir=str(base_dir), workspace=workspace or None)
    return hub_llama, hub_llama.LlamaServerManager(cfg)


def _parse_sets(items: Optional[List[str]]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for item in items or []:
        if "=" not in item:
            raise SystemExit(f"--set 需要 key=value 形式：{item}")
        key, raw = item.split("=", 1)
        key = key.strip()
        raw = raw.strip()
        try:
            value: Any = json.loads(raw)
        except json.JSONDecodeError:
            low = raw.lower()
            if low == "true":
                value = True
            elif low == "false":
                value = False
            else:
                value = raw
        out[key] = value
    return out


def _print_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _print_plan(plan: Dict[str, Any]) -> None:
    print("命令：")
    print("  " + str(plan.get("command") or ""))
    est = plan.get("estimate") or {}
    if est:
        print("\n估算：")
        print("  " + str(est.get("summary") or ""))
        for s in est.get("suggestions") or []:
            print("  - " + s)
    if plan.get("warnings"):
        print("\n警告：")
        for w in plan["warnings"]:
            print("  ! " + w)
    if plan.get("notes"):
        print("\n说明：")
        for n in plan["notes"]:
            print("  - " + n)
    if plan.get("unsupported"):
        print("\n当前二进制不支持：")
        for u in plan["unsupported"]:
            print("  ! " + u["option"] + "：" + u["reason"])


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Z-AgentHub llama.cpp 参数与进程管理 CLI")
    p.add_argument("--config", default="z_agenthub.json", help="Hub 配置文件路径（默认 ./z_agenthub.json）")
    p.add_argument("--binary", default=None, help="覆盖 llama-server 可执行文件路径")
    p.add_argument("--model-dir", action="append", default=None, help="覆盖模型目录（可重复）")
    p.add_argument("--port", type=int, default=None, help="覆盖端口")
    p.add_argument("--json", action="store_true", help="输出原始 JSON")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("options", help="查看 llama.cpp 参数全量目录")
    sp.add_argument("--category", default=None)
    sp.add_argument("--include-deprecated", action="store_true", default=True)

    sub.add_parser("compat", help="查看生态参数兼容映射与请求兼容表")
    sub.add_parser("presets", help="查看预设档位")
    sub.add_parser("devices", help="探测本机设备与 llama-server 版本")
    sub.add_parser("models", help="扫描模型目录")

    sp = sub.add_parser("inspect", help="解析 GGUF 元数据")
    sp.add_argument("model")

    sp = sub.add_parser("plan", help="生成启动规划（不启动）")
    sp.add_argument("--model", default=None)
    sp.add_argument("--profile", default=None)
    sp.add_argument("--compat", default=None, help="overrides 使用的生态：lmstudio/ollama/llama_cpp_python/vllm")
    sp.add_argument("--host", default=None)
    sp.add_argument("--port-override", type=int, default=None)
    sp.add_argument("--set", dest="sets", action="append", default=None, metavar="KEY=VALUE")

    sp = sub.add_parser("translate", help="翻译其它生态的参数名")
    sp.add_argument("--ecosystem", default="")
    sp.add_argument("--set", dest="sets", action="append", default=None, metavar="KEY=VALUE")

    sp = sub.add_parser("start", help="启动 llama-server")
    sp.add_argument("--model", default=None)
    sp.add_argument("--profile", default=None)
    sp.add_argument("--compat", default=None)
    sp.add_argument("--host", default=None)
    sp.add_argument("--port-override", type=int, default=None)
    sp.add_argument("--set", dest="sets", action="append", default=None, metavar="KEY=VALUE")
    sp.add_argument("--no-wait", action="store_true")
    sp.add_argument("--timeout", type=float, default=None)

    sp = sub.add_parser("stop", help="停止 llama-server")
    sp.add_argument("--timeout", type=float, default=None)

    sp = sub.add_parser("restart", help="重启 llama-server")
    sp.add_argument("--model", default=None)
    sp.add_argument("--profile", default=None)
    sp.add_argument("--no-wait", action="store_true")

    sp = sub.add_parser("status", help="查看 llama-server 状态")
    sp.add_argument("--no-probe", action="store_true")

    sp = sub.add_parser("logs", help="查看 llama-server 日志尾部")
    sp.add_argument("--lines", type=int, default=100)

    sub.add_parser("doctor", help="体检：二进制、硬件、模型目录")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    hub_llama, manager = _load_runtime_config(
        args.config, binary=args.binary, model_dirs=args.model_dir, port=args.port
    )
    cmd = args.command
    if cmd == "options":
        data = hub_llama.catalog_public(category=args.category)
        if args.json:
            _print_json(data)
        else:
            print(f"基线：{data['baseline']}  （共 {data['total']} 个选项）")
            for group in data["categories"]:
                print(f"\n## {group['label']}（{group['category']}，{len(group['options'])} 项）")
                for o in group["options"]:
                    flags = ""
                    if o["deprecated"]:
                        flags += " [已弃用]"
                    if o["removed"]:
                        flags += " [已移除]"
                    choices = f" 可选: {'/'.join(o['choices'])}" if o["choices"] else ""
                    env = f"  环境变量: {o['env']}" if o["env"] else ""
                    default = f"  默认: {o['default']}" if o["default"] else ""
                    print(f"  {o['name']:<34} {o['summary']}{choices}{default}{env}{flags}")
        return 0

    if cmd == "compat":
        data = {
            "request": hub_llama.compat_table(),
            "ecosystems": {
                eco: {"params": sorted(table), "notes": {k: hub_llama.COMPAT_NOTES[k] for k in table if k in hub_llama.COMPAT_NOTES}}
                for eco, table in hub_llama.COMPAT_ALIASES.items()
            },
            "server_option_notes": hub_llama.COMPAT_NOTES,
        }
        if args.json:
            _print_json(data)
        else:
            print("## 请求侧兼容字段（chat/completions body）")
            for row in data["request"]["fields"]:
                print(f"  {row['field']:<24} {row['type']:<10} {row['summary']}  —— {row['notes']}")
            for eco, info in data["ecosystems"].items():
                print(f"\n## {eco} → llama.cpp 启动参数")
                for name in info["params"]:
                    spec = hub_llama.COMPAT_ALIASES[eco][name]
                    if spec is None:
                        target = "（无对应项）"
                    elif isinstance(spec, tuple):
                        target = spec[0]
                    else:
                        target = spec
                    note = info["notes"].get(name, "")
                    print(f"  {name:<24} → {target:<24} {note}")
        return 0

    if cmd == "presets":
        data = {
            "presets": [{"name": n, "label": hub_llama.PRESET_LABELS.get(n, ""), "options": hub_llama.PRESETS[n]} for n in hub_llama.PRESETS],
            "custom_profiles": manager.config.profiles,
        }
        if args.json:
            _print_json(data)
        else:
            for item in data["presets"]:
                print(f"- {item['name']}：{item['label']}")
                print("    " + json.dumps(item["options"], ensure_ascii=False))
            if data["custom_profiles"]:
                print("\n自定义档位：" + ", ".join(sorted(data["custom_profiles"])))
        return 0

    if cmd == "devices":
        data = manager.devices()
        if args.json:
            _print_json(data)
        else:
            print(f"llama-server: {data['binary'] or '（未找到）'}")
            if data.get("version") or data.get("build"):
                print(f"版本: {data.get('version')}  {data.get('build')}")
            hw = data["hardware"]
            print(f"CPU 逻辑核: {hw['cpu_count']}  内存: {hw['ram_free_mib']} / {hw['ram_total_mib']} MiB 可用")
            for g in hw["gpus"]:
                print(f"GPU{g['index']}: {g['name']}  {g['vram_free_mib']} / {g['vram_total_mib']} MiB 空闲")
            for d in data.get("devices") or []:
                print("设备: " + d)
            if data.get("error"):
                print("错误: " + data["error"])
        return 0

    if cmd == "models":
        data = manager.models()
        if args.json:
            _print_json(data)
        else:
            for d in data["dirs"]:
                print(f"目录 {d['dir']}: {'存在' if d['exists'] else '不存在'}，{d['models']} 个 GGUF")
            for m in data["models"]:
                gg = m.get("gguf") or {}
                extra = []
                if gg:
                    extra.append(f"{gg.get('architecture')} {gg.get('params_label')} {gg.get('quant')} ctx={gg.get('context_length')} layers={gg.get('block_count')}")
                if m.get("mmproj"):
                    extra.append("配 mmproj")
                print(f"- {m['name']}  {m['size_gib']} GiB  {' | '.join(extra)}")
                print(f"    {m['path']}")
        return 0

    if cmd == "inspect":
        return _run_json(manager.inspect(args.model), args.json)

    if cmd == "translate":
        params = _parse_sets(args.sets)
        eco = args.ecosystem or hub_llama.detect_ecosystem(params)
        if not eco:
            raise SystemExit("未能识别生态，请用 --ecosystem 指定 lmstudio/ollama/llama_cpp_python/vllm")
        result = hub_llama.translate_compat(eco, params)
        if args.json:
            _print_json(result)
        else:
            print(f"生态：{result['ecosystem']}")
            for k, v in result["translated"].items():
                print(f"  {k} = {v!r}")
            for n in result["notes"]:
                print("  说明: " + n)
            for u in result["unmapped"]:
                print(f"  未映射: {u['key']}={u['value']} —— {u['note']}")
        return 0

    if cmd == "plan":
        plan = manager.plan(
            model=args.model,
            profile=args.profile,
            overrides=_parse_sets(args.sets),
            compat=args.compat,
            host=args.host,
            port=args.port_override,
        )
        if args.json:
            _print_json(plan)
        else:
            _print_plan(plan)
        return 0

    if cmd == "start":
        result = manager.start(
            model=args.model,
            profile=args.profile,
            overrides=_parse_sets(args.sets),
            compat=args.compat,
            host=args.host,
            port=args.port_override,
            wait=not args.no_wait,
            timeout=args.timeout,
        )
        if args.json:
            _print_json(result)
        else:
            print(f"阶段: {result.get('phase')}  运行: {result.get('running')}  pid: {result.get('pid')}")
            if result.get("base_url"):
                print(f"接口: {result['base_url']}")
            if result.get("command"):
                print("命令: " + str(result["command"]))
            if result.get("error"):
                print("错误: " + str(result["error"]))
                for line in result.get("log_tail") or []:
                    print("  | " + line)
            for w in result.get("warnings") or []:
                print("  ! " + w)
            for n in result.get("notes") or []:
                print("  - " + n)
        return 0 if result.get("ok", True) and result.get("running") else 1

    if cmd == "stop":
        result = manager.stop(timeout=args.timeout)
        if args.json:
            _print_json(result)
        else:
            print(result.get("message") or ("已停止" if result.get("ok") else "停止失败"))
        return 0 if result.get("ok") else 1

    if cmd == "restart":
        result = manager.restart(model=args.model, profile=args.profile, wait=not args.no_wait)
        if args.json:
            _print_json(result)
        else:
            print(f"阶段: {result.get('phase')}  运行: {result.get('running')}  pid: {result.get('pid')}")
            if result.get("error"):
                print("错误: " + str(result["error"]))
        return 0 if result.get("ok", True) and result.get("running") else 1

    if cmd == "status":
        result = manager.status(probe=not args.no_probe)
        if args.json:
            _print_json(result)
        else:
            print(f"阶段: {result['phase']}  运行: {result['running']}  pid: {result['pid']}")
            print(f"地址: {result['base_url']}  模型: {result['model'] or '-'}  别名: {result['alias'] or '-'}")
            if result.get("served_models"):
                print("对外模型: " + ", ".join(result["served_models"]))
            if result.get("health"):
                print("健康检查: " + json.dumps(result["health"], ensure_ascii=False))
            if result.get("command"):
                print("命令: " + result["command"])
            if result.get("last_error"):
                print("上次错误: " + result["last_error"])
        return 0

    if cmd == "logs":
        result = manager.logs(args.lines)
        if args.json:
            _print_json(result)
        else:
            print(f"日志文件: {result['log_file']}（{result['bytes']} 字节）")
            for line in result["lines"]:
                print(line)
        return 0

    if cmd == "doctor":
        data = {
            "config": manager.config.to_public(),
            "binary": hub_llama.probe_binary(hub_llama.resolve_binary(manager.config), config=manager.config),
            "hardware": hub_llama.probe_hardware(),
            "models": hub_llama.scan_models(manager.config.model_dirs, include_metadata=False, max_files=50),
        }
        data["binary"].pop("help_options", None)
        if args.json:
            _print_json(data)
        else:
            cfg = data["config"]
            print(f"配置：enabled={cfg['enabled']}  端口={cfg['port']}  预设={cfg['profile']}  默认模型={cfg['default_model'] or '-'}")
            print(f"可执行文件：{data['binary'].get('binary') or '（未找到）'}  ok={data['binary'].get('ok')} 版本={data['binary'].get('version')}")
            if data["binary"].get("error"):
                print("  错误：" + data["binary"]["error"])
            hw = data["hardware"]
            print(f"CPU 核数={hw['cpu_count']}  GPU={[(g['name'], g['vram_free_mib']) for g in hw['gpus']]}")
            print(f"模型目录：{[(d['dir'], d['models']) for d in data['models']['dirs']]}")
        return 0

    return 2


def _run_json(data: Dict[str, Any], as_json: bool) -> int:
    if as_json:
        _print_json(data)
    else:
        gg = data.get("gguf") or {}
        print(f"模型：{data['model']}")
        if data.get("mmproj"):
            print(f"mmproj：{data['mmproj']}")
        print(f"架构：{gg.get('architecture')}  名称：{gg.get('name')}  量化：{gg.get('quant')}")
        print(f"参数量：{gg.get('params_label')}  层数：{gg.get('block_count')}  头数：{gg.get('head_count')}  KV头：{gg.get('head_count_kv')}")
        print(f"训练上下文：{gg.get('context_length')}  嵌入维度：{gg.get('embedding_length')}  K/V 头维度：{gg.get('key_length')}/{gg.get('value_length')}")
        print(f"MoE 专家：{gg.get('expert_count')}（每次用 {gg.get('expert_used_count')}）  视觉张量：{gg.get('has_vision_tensors')}  聊天模板：{gg.get('has_chat_template')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())