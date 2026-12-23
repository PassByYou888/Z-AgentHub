#!/usr/bin/env python3
"""LingoFuse native service adapter for Z-AgentHub.

The adapter exposes the same authenticated JSON API used by the HTTP console
through LingoFuse Engine IPC, so Pascal, C++, C# and other LingoFuse clients can
use Z-AgentHub as a native service endpoint without embedding Python.

All responses use a stable envelope::

    {"ok": true, "status": 200, "data": {...}}
    {"ok": false, "status": 400, "error": "...", "data": {...}}

Authentication tokens are passed in each call payload as ``token``; when the
deployment config disables authentication the field may be omitted.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from hub_contracts import HUB_VERSION, MCP_PROVIDER_LANGUAGE_NAMES, MCP_PROVIDER_TARGET_COUNT
    from hub_server import HubServerApp
except ImportError:  # pragma: no cover - imported as package module
    from .hub_contracts import HUB_VERSION, MCP_PROVIDER_LANGUAGE_NAMES, MCP_PROVIDER_TARGET_COUNT
    from .hub_server import HubServerApp


DEFAULT_ENDPOINT = "ipc:z_agenthub"
DEFAULT_APP_NAME = "ZAgentHub"
DEFAULT_CONFIG = "z_agenthub.json"


class HubLFServerError(RuntimeError):
    """Raised when the LingoFuse adapter cannot start or dispatch a request."""


class HubLFServer:
    """Expose Z-AgentHub APIs over a LingoFuse Server endpoint."""

    API_NAMES = (
        "service_info",
        "call",
        "health",
        "manifest",
        "tools",
        "chat",
        "submit_task",
        "get_task",
        "wait_task",
        "list_tasks",
        "cancel_task",
        "resume_task",
        "task_events",
        "list_sessions",
        "create_session",
        "get_session",
        "delete_session",
        "session_messages",
        "run_workflow",
        "metrics",
        "compat_matrix",
        "reload",
    )

    def __init__(
        self,
        config_path: str | Path = DEFAULT_CONFIG,
        *,
        endpoint: str = DEFAULT_ENDPOINT,
        app_name: str = DEFAULT_APP_NAME,
        description: str = "Z-AgentHub native LingoFuse service endpoint",
        no_auth: bool = False,
        debug: bool = False,
    ) -> None:
        self.config_path = Path(config_path).expanduser().resolve()
        self.endpoint = str(endpoint).strip() or DEFAULT_ENDPOINT
        self.app_name = str(app_name).strip() or DEFAULT_APP_NAME
        self.description = description
        self.debug = bool(debug)
        self.app = HubServerApp(self.config_path, no_auth=no_auth)
        self._server: Any = None
        self._running = False
        self._register_apis()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _payload(value: Any) -> Dict[str, Any]:
        if value is None:
            return {}
        if isinstance(value, dict):
            return dict(value)
        if isinstance(value, list) and len(value) == 1 and isinstance(value[0], dict):
            return dict(value[0])
        raise HubLFServerError("请求参数必须是 JSON 对象")

    @staticmethod
    def _token(payload: Dict[str, Any]) -> Optional[str]:
        token = payload.get("token")
        if token is None:
            token = payload.get("auth_token")
        if token is None:
            return None
        token = str(token).strip()
        return token or None

    @staticmethod
    def _body(payload: Dict[str, Any]) -> Dict[str, Any]:
        return {
            key: value
            for key, value in payload.items()
            if key not in ("token", "auth_token")
        }

    @staticmethod
    def _envelope(status: int, body: Any) -> Dict[str, Any]:
        if isinstance(body, dict):
            ok = bool(body.get("ok", True)) and status < 400
            result: Dict[str, Any] = {
                "ok": ok,
                "status": int(status),
                "data": body,
            }
            if not ok:
                result["error"] = str(body.get("error") or "request failed")
            return result
        return {
            "ok": status < 400,
            "status": int(status),
            "data": body,
            "error": "" if status < 400 else "request failed",
        }

    def dispatch(
        self,
        method: str,
        path: str,
        payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Dispatch one authenticated API request through the HTTP-independent core."""

        data = self._payload(payload)
        token = self._token(data)
        body = self._body(data) if data else None
        if body == {}:
            body = None
        status, response = self.app.dispatch_api(method, path, body, token=token)
        return self._envelope(status, response)

    def _runtime_for(self, payload: Dict[str, Any]) -> Any:
        token = self._token(payload)
        try:
            principal = self.app.auth.authenticate(token)
        except Exception as exc:
            raise HubLFServerError(str(exc)) from exc
        runtime = self.app._runtime_for(principal)  # noqa: SLF001 - shared core
        if runtime is None or runtime.orchestrator is None:
            raise HubLFServerError("编排功能未启用")
        return runtime

    @staticmethod
    def _required_text(payload: Dict[str, Any], *names: str) -> str:
        for name in names:
            value = payload.get(name)
            if value is not None and str(value).strip():
                return str(value).strip()
        raise HubLFServerError(f"缺少必填参数：{' / '.join(names)}")

    # ------------------------------------------------------------------
    # Exposed LingoFuse APIs
    # ------------------------------------------------------------------

    def _register_apis(self) -> None:
        try:
            from lingofuse import Server
        except Exception as exc:  # pragma: no cover - environment dependent
            raise HubLFServerError(f"无法加载 LingoFuse Python 绑定：{exc}") from exc

        self._server = Server(self.app_name, self.description, debug=self.debug)
        expose = self._server.expose
        for name in self.API_NAMES:
            expose(name)(getattr(self, f"api_{name}"))

    def api_service_info(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return {
            "ok": True,
            "name": "Z-AgentHub",
            "version": HUB_VERSION,
            "app_name": self.app_name,
            "endpoint": self.endpoint,
            "apis": list(self.API_NAMES),
            "mcp_provider_language_count": MCP_PROVIDER_TARGET_COUNT,
            "mcp_provider_languages": list(MCP_PROVIDER_LANGUAGE_NAMES),
            "auth_enabled": bool(self.app.auth_enabled),
        }

    def api_call(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        data = self._payload(payload)
        method = str(data.get("method") or "GET").upper()
        path = str(data.get("path") or "/api/health")
        inner = data.get("body")
        if inner is None:
            inner = {}
        if not isinstance(inner, dict):
            return {"ok": False, "status": 400, "error": "body 必须是 JSON 对象"}
        request = self._body(data)
        request["body"] = inner
        return self.dispatch(method, path, request)

    def api_health(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.dispatch("GET", "/api/health", self._payload(payload))

    def api_manifest(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.dispatch("GET", "/api/manifest", self._payload(payload))

    def api_tools(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.dispatch("GET", "/api/tools", self._payload(payload))

    def api_chat(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.dispatch("POST", "/api/chat", self._payload(payload))

    def api_submit_task(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.dispatch("POST", "/api/tasks", self._payload(payload))

    def api_get_task(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        data = self._payload(payload)
        task_id = self._required_text(data, "task_id", "id")
        return self.dispatch("GET", f"/api/tasks/{task_id}", data)

    def api_wait_task(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        data = self._payload(payload)
        task_id = self._required_text(data, "task_id", "id")
        runtime = self._runtime_for(data)
        timeout_raw = data.get("timeout_s", 30)
        try:
            timeout = max(0.0, min(3600.0, float(timeout_raw)))
        except (TypeError, ValueError):
            timeout = 30.0
        task = runtime.orchestrator.wait_task(task_id, timeout=timeout)
        return {"ok": True, "status": 200, "data": {"ok": True, "task": task}}

    def api_list_tasks(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        data = self._payload(payload)
        params: List[str] = []
        if data.get("limit") is not None:
            params.append(f"limit={int(data['limit'])}")
        status_filter = str(data.get("status") or "").strip()
        if status_filter:
            params.append("status=" + status_filter)
        path = "/api/tasks" + ("?" + "&".join(params) if params else "")
        return self.dispatch("GET", path, data)

    def api_cancel_task(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        data = self._payload(payload)
        task_id = self._required_text(data, "task_id", "id")
        return self.dispatch("POST", f"/api/tasks/{task_id}/cancel", data)

    def api_resume_task(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        data = self._payload(payload)
        task_id = self._required_text(data, "task_id", "id")
        return self.dispatch("POST", f"/api/tasks/{task_id}/resume", data)

    def api_task_events(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        data = self._payload(payload)
        task_id = self._required_text(data, "task_id", "id")
        runtime = self._runtime_for(data)
        try:
            after = max(0, int(data.get("after", 0) or 0))
        except (TypeError, ValueError):
            after = 0
        events, closed = runtime.orchestrator.events.snapshot(task_id, after=after)
        return {
            "ok": True,
            "status": 200,
            "data": {
                "ok": True,
                "task_id": task_id,
                "after": after,
                "events": events,
                "closed": bool(closed),
            },
        }

    def api_list_sessions(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        data = self._payload(payload)
        path = "/api/sessions"
        if data.get("limit") is not None:
            path += f"?limit={int(data['limit'])}"
        return self.dispatch("GET", path, data)

    def api_create_session(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.dispatch("POST", "/api/sessions", self._payload(payload))

    def api_get_session(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        data = self._payload(payload)
        session_id = self._required_text(data, "session_id", "id")
        return self.dispatch("GET", f"/api/sessions/{session_id}", data)

    def api_delete_session(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        data = self._payload(payload)
        session_id = self._required_text(data, "session_id", "id")
        return self.dispatch("DELETE", f"/api/sessions/{session_id}", data)

    def api_session_messages(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        data = self._payload(payload)
        session_id = self._required_text(data, "session_id", "id")
        return self.dispatch("POST", f"/api/sessions/{session_id}/messages", data)

    def api_run_workflow(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        data = self._payload(payload)
        name = self._required_text(data, "workflow", "name")
        return self.dispatch("POST", f"/api/workflows/{name}/run", data)

    def api_metrics(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.dispatch("GET", "/api/metrics", self._payload(payload))

    def api_compat_matrix(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.dispatch("GET", "/api/compat-matrix", self._payload(payload))

    def api_reload(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self.dispatch("POST", "/api/reload", self._payload(payload))

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        if self._running:
            raise HubLFServerError("LingoFuse 服务已经启动")
        try:
            self._server.start(self.endpoint)
        except Exception as exc:
            raise HubLFServerError(f"LingoFuse 服务启动失败：{exc}") from exc
        self._running = True

    def stop(self, full_cleanup: bool = True) -> None:
        try:
            if self._server is not None:
                self._server.stop(full_cleanup=full_cleanup)
        finally:
            self._running = False
            self.app.close()

    def serve_forever(self, poll_interval: float = 0.5) -> None:
        self.start()
        try:
            while True:
                time.sleep(max(0.1, float(poll_interval)))
        except KeyboardInterrupt:
            pass
        finally:
            self.stop(full_cleanup=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hub_lf_server",
        description="以 LingoFuse 原生服务端运行 Z-AgentHub。",
    )
    parser.add_argument("--config", default=DEFAULT_CONFIG, help="Hub JSON 配置路径")
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT, help="LingoFuse 服务地址，默认 ipc:z_agenthub")
    parser.add_argument("--app-name", default=DEFAULT_APP_NAME, help="LingoFuse App 名称，默认 ZAgentHub")
    parser.add_argument("--no-auth", action="store_true", help="关闭 Bearer 鉴权（仅本机调试）")
    parser.add_argument("--debug", action="store_true", help="启用 LingoFuse 调试日志")
    parser.add_argument("--once", action="store_true", help="启动、打印服务信息后立即退出（自检）")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        service = HubLFServer(
            args.config,
            endpoint=args.endpoint,
            app_name=args.app_name,
            no_auth=bool(args.no_auth),
            debug=bool(args.debug),
        )
        if args.once:
            info = service.api_service_info()
            print(json.dumps(info, ensure_ascii=False, indent=2))
            service.stop(full_cleanup=True)
            return 0
        if args.debug:
            print(
                f"[Z-AgentHub] LingoFuse 服务启动 endpoint={service.endpoint} app={service.app_name}",
                file=sys.stderr,
            )
        service.serve_forever()
        return 0
    except Exception as exc:
        print(f"Z-AgentHub LingoFuse 服务端错误：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())