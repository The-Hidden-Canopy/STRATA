"""Small standalone read-only web surface for local STRATA projects."""

from __future__ import annotations

import ipaddress
import json
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote
from urllib.parse import parse_qs, urlparse

from .compiler import SceneCompiler
from .project import StrataProject
from .release_status import VerifiedReleaseProvider, project_update_status, runtime_platform, runtime_version
from .storage.sqlite import NotFoundError
from .temporal import HistoricalDate, contains

FRONTEND_ROOT = Path(__file__).with_name("frontend")
SUMMARY_LIMIT = 500
EVIDENCE_LIMIT = 100
SUPPORT_LIMIT = 5


def _text(value: object, limit: int = 256) -> str:
    return str(value or "")[:limit]


def _rows(records: list, project_row) -> dict:
    return {"records": [project_row(record) for record in records[:SUMMARY_LIMIT]], "total": len(records)}


def _evidence_summary(project: StrataProject, when: str, branch: str) -> dict:
    """Read the branch's explicit assertion decisions; do not imply state resolution."""
    db = project.db
    branch_row = db.branch_by_name(project.project_id, branch)
    decisions = {row["assertion_id"]: row["decision"] for row in db.list_branch_assertions(branch_row["branch_id"])}
    assertions = [
        row for row in db.list_assertions(project.project_id)
        if row["assertion_id"] in decisions and contains(row["valid_time"], when)
    ]
    records = []
    for assertion in assertions[:EVIDENCE_LIMIT]:
        support = db.assertion_support_summary(project.project_id, assertion["assertion_id"], SUPPORT_LIMIT)
        uncertainty = assertion.get("uncertainty") or {}
        confidence = uncertainty.get("confidence") if isinstance(uncertainty, dict) else None
        if type(confidence) not in (int, float) or not 0 <= confidence <= 1:
            confidence = None
        validity = assertion.get("valid_time") or {}
        records.append({
            "assertion_id": _text(assertion["assertion_id"]),
            "entity_id": _text(assertion["entity_id"]),
            "decision": _text(decisions[assertion["assertion_id"]]),
            "valid_time": {edge: {"raw": _text((validity.get(edge) or {}).get("raw", "unknown"), 64)}
                           for edge in ("start", "end")},
            "uncertainty_recorded": bool(uncertainty),
            "confidence": confidence,
            "support_total": support["total"],
            "support": [{key: _text(row.get(key)) for key in ("observation_id", "review_state", "source_id", "title")}
                        for row in support["records"]],
        })
    return {"records": records, "total": len(assertions)}

def serve(project: StrataProject, host: str = "127.0.0.1", port: int = 8766, *, release_status_provider: VerifiedReleaseProvider | None = None) -> ThreadingHTTPServer:
    if host == "localhost":
        host = "127.0.0.1"
    if not ipaddress.IPv4Address(host).is_loopback:
        raise ValueError("STRATA workbench requires a loopback listener")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

        def reply(self, status: int, value: object, content_type: str = "application/json", *, no_store: bool = False) -> None:
            body = value if isinstance(value, bytes) else json.dumps(value, indent=2, sort_keys=True).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            if no_store:
                self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def static_file(self, relative_path: str) -> None:
            requested = (FRONTEND_ROOT / unquote(relative_path)).resolve()
            if FRONTEND_ROOT.resolve() not in requested.parents and requested != FRONTEND_ROOT.resolve():
                return self.reply(403, {"error": "forbidden"})
            if not requested.is_file():
                return self.reply(404, {"error": "not_found"})
            content_type = {
                ".html": "text/html; charset=utf-8",
                ".css": "text/css; charset=utf-8",
                ".js": "text/javascript; charset=utf-8",
                ".json": "application/json",
                ".png": "image/png",
            }.get(requested.suffix.lower(), "application/octet-stream")
            return self.reply(200, requested.read_bytes(), content_type)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path == "/":
                return self.static_file("project.html")
            if parsed.path == "/demo":
                return self.static_file("index.html")
            if parsed.path.startswith("/static/"):
                return self.static_file(parsed.path.removeprefix("/static/"))
            if parsed.path == "/api/v1/update-status":
                return self.reply(200, project_update_status(release_status_provider, runtime_version(),
                    runtime_platform(), datetime.now(timezone.utc)), no_store=True)
            query = parse_qs(parsed.query, keep_blank_values=True)
            summary = query.get("view") == ["summary"]
            if parsed.path == "/api/v1/project":
                if summary:
                    return self.reply(200, {"project": {
                        "title": _text(project.manifest.get("title")),
                        "description": _text(project.manifest.get("description"), 512),
                        "default_time": _text(project.manifest.get("default_time"), 64),
                    }, "default_branch": project.default_branch if len(project.default_branch) <= 256 else ""})
                return self.reply(200, {
                    "project": project.manifest,
                    "counts": project.db.counts(project.project_id),
                    "default_branch": project.default_branch,
                })
            if parsed.path == "/api/v1/entities":
                records = project.db.list_entities(project.project_id)
                if summary:
                    return self.reply(200, _rows(records, lambda row: {
                        key: _text(row.get(key)) for key in ("canonical_name", "entity_type", "entity_id")
                    }))
                return self.reply(200, {"entities": records})
            if parsed.path == "/api/v1/sources":
                records = project.db.list_sources(project.project_id)
                if summary:
                    return self.reply(200, _rows(records, lambda row: {
                        key: _text(row.get(key)) for key in ("title", "source_kind", "source_id")
                    }))
                return self.reply(200, {"sources": records})
            if parsed.path == "/api/v1/branches":
                records = project.db.list_branches(project.project_id)
                if summary:
                    # Keep names exact for selection; do not replace a long name with another branch.
                    eligible = [row for row in records if len(row["name"]) <= 256]
                    eligible.sort(key=lambda row: row["name"] != project.default_branch)
                    result = _rows(eligible, lambda row: {"name": row["name"]})
                    result["total"] = len(records)
                    return self.reply(200, result)
                return self.reply(200, {"branches": records})
            if parsed.path == "/api/v1/scene":
                times = query.get("time", [project.manifest.get("default_time", "unknown")])
                branches = query.get("branch", [project.default_branch])
                if len(times) != 1 or len(branches) != 1 or not times[0].strip() or not branches[0].strip() or len(times[0]) > 64 or len(branches[0]) > 256:
                    return self.reply(400, {"error": "invalid_time_or_branch"})
                when, branch = times[0], branches[0]
                try:
                    HistoricalDate.parse(when)
                    scene = SceneCompiler(project).build_scene(when, branch)
                except (ValueError, OverflowError, NotFoundError):
                    return self.reply(400, {"error": "invalid_time_or_branch"})
                if summary:
                    def state_summary(item):
                        entity, state = item["entity"], item["state"]
                        validity = state.get("valid_time") or {}
                        return {
                            "entity": {key: _text(entity.get(key)) for key in ("canonical_name", "entity_type")},
                            "state": {
                                "geometry_class": _text(state.get("geometry_class")),
                                "state_id": _text(state.get("state_id")),
                                "valid_time": {edge: {"raw": _text((validity.get(edge) or {}).get("raw", "unknown"), 64)}
                                               for edge in ("start", "end")},
                            },
                        }
                    result = _rows(scene["entities"], state_summary)
                    result.update({"time": when, "branch": branch})
                    try:
                        result["evidence"] = _evidence_summary(project, when, branch)
                    except (ValueError, OverflowError, NotFoundError):
                        result["evidence"] = None
                    return self.reply(200, result)
                return self.reply(200, scene)
            return self.reply(404, {"error": "not_found"})

    return ThreadingHTTPServer((host, port), Handler)
