from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from strata.project import StrataProject
from strata.temporal import interval
from strata.web import SUMMARY_LIMIT, _rows, _text, serve


class ProjectWorkbenchTests(unittest.TestCase):
    def test_summary_limits_preserve_total(self):
        records = [{"title": "x" * 1000} for _ in range(SUMMARY_LIMIT + 1)]
        result = _rows(records, lambda row: {"title": _text(row["title"])})
        self.assertEqual(result["total"], SUMMARY_LIMIT + 1)
        self.assertEqual(len(result["records"]), SUMMARY_LIMIT)
        self.assertEqual(len(result["records"][0]["title"]), 256)

    def test_read_only_project_routes_and_distinct_demo(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "sample.strata"
            with StrataProject.create(root, "Synthetic Library") as project:
                entity = project.db.create_entity(project.project_id, "building", "Library")
                project.db.add_state(entity["entity_id"], interval("circa 1900", "1950"), geometry_class="documented")
                project.db.add_source(project.project_id, "Archive catalog", "document", uri="synthetic-private-path", metadata={"raw": "synthetic-material"})
                project.db.create_branch(project.project_id, "alternate")
            with StrataProject.open(root) as project:
                with self.assertRaises(ValueError):
                    serve(project, "0.0.0.0", 0)
                server = serve(project, "127.0.0.1", 0)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                base = f"http://127.0.0.1:{server.server_port}"
                def get(path):
                    with urllib.request.urlopen(base + path, timeout=3) as response:
                        return response.read().decode("utf-8")
                try:
                    self.assertIn("/static/project.js", get("/"))
                    self.assertNotIn("Old Town", get("/"))
                    self.assertIn("/static/app.js", get("/demo"))
                    self.assertEqual(json.loads(get("/api/v1/project"))["project"]["title"], "Synthetic Library")
                    self.assertEqual(len(json.loads(get("/api/v1/entities"))["entities"]), 1)
                    self.assertEqual(len(json.loads(get("/api/v1/sources"))["sources"]), 1)
                    self.assertEqual(len(json.loads(get("/api/v1/branches"))["branches"]), 2)
                    query = urllib.parse.urlencode({"time": "1920", "branch": "alternate"})
                    scene = json.loads(get("/api/v1/scene?" + query))
                    self.assertEqual(scene["entities"][0]["state"]["valid_time"]["start"]["raw"], "circa 1900")
                    self.assertEqual(scene["branch"], "alternate")
                    self.assertEqual(json.loads(get("/api/v1/scene?time=1970"))["entities"], [])
                    summary = json.loads(get("/api/v1/sources?view=summary"))
                    self.assertEqual(set(summary["records"][0]), {"title", "source_kind", "source_id"})
                    self.assertEqual(summary["total"], 1)
                    summary_scene = json.loads(get("/api/v1/scene?" + query + "&view=summary"))
                    self.assertEqual(set(summary_scene["records"][0]), {"entity", "state"})
                    self.assertEqual(set(summary_scene["records"][0]["state"]), {"geometry_class", "state_id", "valid_time"})
                    self.assertEqual(summary_scene["records"][0]["state"]["valid_time"]["start"]["raw"], "circa 1900")
                    for bad in ("time=invalid", "time=1920&branch=missing", "time=", "time=1920&time=1970"):
                        with self.assertRaises(urllib.error.HTTPError) as error:
                            get("/api/v1/scene?" + bad)
                        self.assertEqual(error.exception.code, 400)
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)
