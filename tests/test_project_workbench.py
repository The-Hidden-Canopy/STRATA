from __future__ import annotations

import hashlib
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

    def test_support_summary_is_bounded_and_project_scoped(self):
        with tempfile.TemporaryDirectory() as temp:
            with StrataProject.create(Path(temp) / "sample.strata", "Synthetic Catalog") as project:
                db = project.db
                entity = db.create_entity(project.project_id, "building", "Library")
                source = db.add_source(project.project_id, "Catalog", "document")
                observations = [db.add_observation(project.project_id, source["source_id"], {})["observation_id"] for _ in range(6)]
                assertion = db.add_assertion(project.project_id, entity["entity_id"], "catalog.date", 1900, interval("1900", "1950"), observation_ids=observations)
                result = db.assertion_support_summary(project.project_id, assertion["assertion_id"])
                self.assertEqual(result["total"], 6)
                self.assertEqual(len(result["records"]), 5)
                self.assertEqual(db.assertion_support_summary("unrelated-project", assertion["assertion_id"]), {"records": [], "total": 0})

    def test_read_only_project_routes_and_distinct_demo(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "sample.strata"
            with StrataProject.create(root, "Synthetic Library") as project:
                entity = project.db.create_entity(project.project_id, "building", "Library")
                project.db.add_state(entity["entity_id"], interval("circa 1900", "1950"), geometry_class="documented")
                source = project.db.add_source(project.project_id, "Archive catalog", "document", uri="synthetic-private-path", metadata={"raw": "synthetic-material"})
                branch = project.db.create_branch(project.project_id, "alternate")
                observation = project.db.add_observation(project.project_id, source["source_id"], {"raw": "not-for-summary"}, entity["entity_id"], review_state="reviewed")
                assertion = project.db.add_assertion(project.project_id, entity["entity_id"], "catalog.date", "not-for-summary", interval("circa 1900", "1950"), uncertainty={"confidence": 0.8, "raw": "not-for-summary"}, observation_ids=[observation["observation_id"]])
                project.db.set_branch_assertion(branch["branch_id"], assertion["assertion_id"], "accepted")
                other = project.db.add_assertion(project.project_id, entity["entity_id"], "catalog.date", "not-for-summary", interval("1970", "2000"))
                project.db.set_branch_assertion(branch["branch_id"], other["assertion_id"], "rejected")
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
                    self.assertIn('src="/static/strata-icon.png"', get("/"))
                    self.assertIn('src="/static/strata-icon.png"', get("/demo"))
                    self.assertIn('rel="icon" type="image/png" href="/static/strata-icon.png"', get("/"))
                    with urllib.request.urlopen(base + "/static/strata-icon.png", timeout=3) as response:
                        self.assertEqual(response.headers["Content-Type"], "image/png")
                        self.assertEqual(hashlib.sha256(response.read()).hexdigest(), "b7f2499dbbb9690cadf5d0bfb76be11a2b9d65cb3dc6f18512d75bf9cce6f25b")
                    with urllib.request.urlopen(base + "/api/v1/update-status", timeout=3) as response:
                        self.assertEqual(response.headers["Cache-Control"], "no-store")
                        self.assertEqual(json.loads(response.read())["status"], "unknown")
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
                    evidence = summary_scene["evidence"]
                    self.assertEqual(evidence["total"], 1)
                    record = evidence["records"][0]
                    self.assertEqual(record["assertion_id"], assertion["assertion_id"])
                    self.assertEqual(record["decision"], "accepted")
                    self.assertTrue(record["uncertainty_recorded"])
                    self.assertEqual(record["confidence"], 0.8)
                    self.assertEqual(record["support_total"], 1)
                    self.assertEqual(record["support"][0], {"observation_id": observation["observation_id"], "source_id": source["source_id"], "review_state": "reviewed", "title": "Archive catalog"})
                    self.assertNotIn("not-for-summary", json.dumps(evidence))
                    self.assertNotIn("synthetic-private-path", json.dumps(evidence))
                    self.assertNotIn("evidence", scene)
                    no_match = json.loads(get("/api/v1/scene?time=1920&branch=main&view=summary"))["evidence"]
                    self.assertEqual(no_match, {"records": [], "total": 0})
                    later = json.loads(get("/api/v1/scene?time=1970&branch=alternate&view=summary"))["evidence"]["records"][0]
                    self.assertEqual(later["decision"], "rejected")
                    self.assertEqual(later["support"], [])
                    self.assertFalse(later["uncertainty_recorded"])
                    for bad in ("time=invalid", "time=1920&branch=missing", "time=", "time=1920&time=1970"):
                        with self.assertRaises(urllib.error.HTTPError) as error:
                            get("/api/v1/scene?" + bad)
                        self.assertEqual(error.exception.code, 400)
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)
