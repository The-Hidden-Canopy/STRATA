from datetime import datetime, timedelta, timezone
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from importlib.metadata import PackageNotFoundError
import strata.release_status as release_status
from strata.release_status import (
    PRODUCT, CHANNEL, MANAGEMENT_URL, VerifiedPublishedRelease, VerifiedReleaseProvider,
    comparable_version, project_update_status,
)


class FixtureProvider(VerifiedReleaseProvider):
    def __init__(self, now):
        self.fields = dict(product="strata", channel="stable", platform="windows-x64",
            version="0.2.0", catalog_sha256="a"*64, artifact_sha256="b"*64, source_revision="c"*40,
            verified_at=now-timedelta(minutes=5), expires_at=now+timedelta(hours=10))
        self.unavailable = False
        self.throws = False
        self.calls = []

    def snapshot(self, *, product, channel, platform):
        self.calls.append((product, channel, platform))
        if self.throws:
            raise ValueError("fixture")
        if self.unavailable:
            return None
        return self._verified_published_release(**self.fields)


class ReleaseStatusTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 26, tzinfo=timezone.utc)
        self.provider = FixtureProvider(self.now)

    def project(self, current="0.1.0", platform="windows-x64"):
        return project_update_status(self.provider, current, platform, self.now)

    def hidden(self, **kwargs):
        self.assertNotEqual(self.project(**kwargs)["status"], "available")

    def test_verified_newer_only(self):
        result = self.project()
        self.assertEqual(result["status"], "available")
        self.assertEqual(result["available_version"], "0.2.0")
        self.assertEqual(self.provider.calls[-1], (PRODUCT, CHANNEL, "windows-x64"))
        self.hidden(current="0.2.0.0")
        self.hidden(current="0.3.0")
        self.provider.fields["version"] = "0.10.0"
        self.assertEqual(self.project(current="0.9.0")["status"], "available")

    def test_absent_or_untrusted_provider_and_versions_hide(self):
        self.assertEqual(project_update_status(None, "0.1.0", "windows-x64", self.now)["status"], "unknown")
        self.assertEqual(project_update_status({"verified": True}, "0.1.0", "windows-x64", self.now)["status"], "unknown")
        for v in ("0.1", "0.1.0-preview", "0.01.0", "4294967296.0.0", "1.2.3.", None):
            self.assertIsNone(comparable_version(v))
            self.hidden(current=v)
        self.provider.unavailable = True
        self.hidden()
        self.provider.unavailable = False
        self.provider.throws = True
        self.hidden()

    def test_exact_identity_and_bound_provenance(self):
        for key, bad in (("product", "cartographer"), ("channel", "preview"), ("platform", "linux-x64"),
                ("catalog_sha256", "unknown"), ("artifact_sha256", "0"*64), ("source_revision", "")):
            original = self.provider.fields[key]
            self.provider.fields[key] = bad
            self.hidden()
            self.provider.fields[key] = original
        self.hidden(platform="windows-arm64")
        self.hidden(platform=None)

    def test_runtime_version_binds_to_loaded_installed_package(self):
        dist = Mock()
        dist.version = "0.2.0"
        dist.locate_file.return_value = Path(release_status.__file__).with_name("__init__.py")
        with patch.object(release_status.metadata, "distribution", return_value=dist):
            self.assertEqual(release_status.runtime_version(), "0.2.0")
            dist.locate_file.return_value = Path("unrelated-strata/__init__.py")
            self.assertIsNone(release_status.runtime_version())
        with patch.object(release_status.metadata, "distribution", side_effect=PackageNotFoundError):
            self.assertIsNone(release_status.runtime_version())

    def test_real_frontend_entrypoint_uses_hidden_fixed_management_link(self):
        frontend = Path(release_status.__file__).with_name("frontend")
        html = (frontend / "project.html").read_text(encoding="utf-8")
        self.assertIn('id="update-pill" href="' + MANAGEMENT_URL + '"', html)
        self.assertIn('aria-label="Update availability" hidden>Update</a>', html)
        self.assertIn('/static/update-status.js', html)
        css = (frontend / "project.css").read_text(encoding="utf-8")
        self.assertIn("[hidden] { display: none !important; }", css)

    def test_freshness_and_expiry(self):
        self.provider.fields["verified_at"] = self.now-timedelta(hours=24)
        self.assertEqual(self.project()["status"], "available")
        self.provider.fields["verified_at"] = self.now-timedelta(hours=24, seconds=1)
        self.hidden()
        self.provider.fields["verified_at"] = self.now+timedelta(seconds=1)
        self.hidden()
        self.provider.fields["verified_at"] = self.now-timedelta(minutes=1)
        self.provider.fields["expires_at"] = self.now
        self.hidden()
        self.provider.fields["verified_at"] = self.now.replace(tzinfo=None)
        self.hidden()
        self.assertEqual(MANAGEMENT_URL, "https://thehiddencanopy.com/downloads.html#strata")


if __name__ == "__main__":
    unittest.main()
