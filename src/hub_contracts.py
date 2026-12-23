#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stable contracts for the Z-AgentHub application hub.

The hub treats models, tools, language bridges and execution environments as
replaceable connectors.  Adding a new programming language must not require
changing the agent loop or the HTTP relay; it only adds connector metadata.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List

HUB_VERSION = "1.1.1"
RISK_LEVELS = ("read", "write", "execute")

MCP_PROVIDER_SOURCE = {
    "tool": "LingoFuse-Tools/src/pascal_c_to_mcp",
    "repository": "https://github.com/PassByYou888/LingoFuse-Tools",
    "branch": "main",
    "commit": "dbcf2a6a0373f00d1a138493e9bb9c3a6edcbbd3",
    "tree": "566443e684c2b759844e8f4c29eec61a4be9daa0",
    "verified_on": "2026-12-23",
}

MCP_PROVIDER_LANGUAGE_SPECS = (
    {"language": "Pascal", "extensions": [".pas", ".pp", ".p"], "generator_unit": "pas_mcp_generator_tool.pas"},
    {"language": "Python", "extensions": [".py"], "generator_unit": "py_mcp_generator_tool.pas"},
    {"language": "C++", "extensions": [".hpp", ".hh", ".h", ".cpp", ".cc", ".cxx", ".c"], "generator_unit": "cpp_mcp_generator_tool.pas"},
    {"language": "C#", "extensions": [".cs"], "generator_unit": "csharp_mcp_generator_tool.pas"},
    {"language": "Rust", "extensions": [".rs"], "generator_unit": "rust_mcp_generator_tool.pas"},
    {"language": "Node.js", "extensions": [".js", ".mjs"], "generator_unit": "js_mcp_generator_tool.pas"},
    {"language": "TypeScript", "extensions": [".ts"], "generator_unit": "js_mcp_generator_tool.pas"},
    {"language": "Go", "extensions": [".go"], "generator_unit": "go_mcp_generator_tool.pas"},
    {"language": "Java", "extensions": [".java"], "generator_unit": "jvm_mcp_generator_tool.pas"},
    {"language": "Kotlin", "extensions": [".kt"], "generator_unit": "jvm_mcp_generator_tool.pas"},
    {"language": "Ruby", "extensions": [".rb"], "generator_unit": "ruby_mcp_generator_tool.pas"},
    {"language": "Dart", "extensions": [".dart"], "generator_unit": "dart_mcp_generator_tool.pas"},
    {"language": "Swift", "extensions": [".swift"], "generator_unit": "swift_mcp_generator_tool.pas"},
    {"language": "Zig", "extensions": [".zig"], "generator_unit": "zig_mcp_generator_tool.pas"},
    {"language": "Nim", "extensions": [".nim"], "generator_unit": "nim_mcp_generator_tool.pas"},
    {"language": "VB.NET", "extensions": [".vb"], "generator_unit": "vb_mcp_generator_tool.pas"},
    {"language": "Elixir", "extensions": [".exs", ".ex"], "generator_unit": "elixir_mcp_generator_tool.pas"},
    {"language": "Erlang", "extensions": [".erl"], "generator_unit": "erlang_mcp_generator_tool.pas"},
    {"language": "Julia", "extensions": [".jl"], "generator_unit": "julia_mcp_generator_tool.pas"},
    {"language": "R", "extensions": [".r"], "generator_unit": "r_mcp_generator_tool.pas"},
    {"language": "Fortran", "extensions": [".f90"], "generator_unit": "fortran_mcp_generator_tool.pas"},
    {"language": "Lean 4", "extensions": [".lean"], "generator_unit": "lean4_mcp_generator_tool.pas"},
    {"language": "Gleam", "extensions": [".gleam"], "generator_unit": "gleam_mcp_generator_tool.pas"},
    {"language": "MoonBit", "extensions": [".mbt"], "generator_unit": "moonbit_mcp_generator_tool.pas"},
    {"language": "V", "extensions": [".v"], "generator_unit": "v_mcp_generator_tool.pas"},
    {"language": "Odin", "extensions": [".odin"], "generator_unit": "odin_mcp_generator_tool.pas"},
)
MCP_PROVIDER_LANGUAGE_NAMES = [spec["language"] for spec in MCP_PROVIDER_LANGUAGE_SPECS]
MCP_PROVIDER_TARGET_COUNT = len(MCP_PROVIDER_LANGUAGE_SPECS)


def default_mcp_provider_generators() -> Dict[str, Any]:
    """Return the 26-language MCP provider generator snapshot declared to clients."""
    return {
        "tool": "pascal_c_to_mcp",
        "source": dict(MCP_PROVIDER_SOURCE),
        "target_count": MCP_PROVIDER_TARGET_COUNT,
        "languages": list(MCP_PROVIDER_LANGUAGE_NAMES),
        "specs": [dict(spec, extensions=list(spec["extensions"])) for spec in MCP_PROVIDER_LANGUAGE_SPECS],
        "verification_scope": {
            "generated": "26/26 target languages",
            "new_language_checks": "22/22 passed syntax or compile checks",
            "runtime_end_to_end": ["Node.js"],
            "syntax_only": ["TypeScript", "Julia", "R"],
        },
    }


@dataclass
class ConnectorDescriptor:
    """Machine-readable description of one hub connector."""

    id: str
    kind: str
    language: str = "agnostic"
    transport: str = ""
    enabled: bool = True
    risk: str = "read"
    capabilities: List[str] = field(default_factory=lambda: ["tools"])
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class CapabilityManifest:
    """Hub capability manifest exposed to CLIs, relays and future UIs."""

    schema_version: int = 1
    kind: str = "z-agenthub-capability-manifest"
    hub_version: str = HUB_VERSION
    workspace: str = "."
    connectors: List[ConnectorDescriptor] = field(default_factory=list)
    permission: Dict[str, Any] = field(default_factory=dict)
    model: Dict[str, Any] = field(default_factory=dict)
    context: Dict[str, Any] = field(default_factory=dict)
    orchestration: Dict[str, Any] = field(default_factory=dict)
    deployment: Dict[str, Any] = field(default_factory=dict)
    evaluation: Dict[str, Any] = field(default_factory=dict)
    chat_sessions: Dict[str, Any] = field(
        default_factory=lambda: {
            "enabled": True,
            "persistent": True,
            "api_prefix": "/api/sessions",
            "storage": "json",
            "streaming": "sse",
            "events_path": "/api/tasks/{task_id}/events",
        }
    )
    mcp_server: Dict[str, Any] = field(
        default_factory=lambda: {
            "enabled": True,
            "transports": ["stdio", "http"],
            "http_path": "/mcp",
            "protocol_version": "2025-06-18",
            "supported_protocol_versions": [
                "2025-06-18",
                "2025-03-26",
                "2024-11-05",
            ],
            "policy_enforced": True,
            "tool_source": "HubRuntime.registry",
            "resources": True,
            "resource_templates": True,
            "prompts": True,
        }
    )
    lingofuse_server: Dict[str, Any] = field(
        default_factory=lambda: {
            "enabled": True,
            "transport": "lingofuse-ipc",
            "endpoint": "ipc:z_agenthub",
            "app_name": "ZAgentHub",
            "protocol": "lf-json-call",
            "streaming_events": "task_events_poll",
        }
    )
    mcp_provider_generators: Dict[str, Any] = field(
        default_factory=default_mcp_provider_generators
    )
    interfaces: List[str] = field(
        default_factory=lambda: [
            "cli",
            "http-relay",
            "openai-compatible",
            "mcp-server",
            "http-api",
            "sse-events",
            "lingofuse-server",
            "tui",
        ]
    )
    extensibility: Dict[str, Any] = field(
        default_factory=lambda: {
            "language_connectors": "unbounded",
            "connector_contract": "ConnectorDescriptor",
            "tool_contract": "ToolSpec",
            "new_language_requires_core_change": False,
        }
    )

    def languages(self) -> List[str]:
        values = {
            c.language
            for c in self.connectors
            if c.enabled and c.language and c.language != "agnostic"
        }
        return sorted(values)

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["languages"] = self.languages()
        return data