"""Update-status projection for a trusted, in-process verified provider only.

No live signed transport exists yet. No network, untrusted file ingestion,
verification-by-boolean, updater, or installer is implemented here.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from importlib import metadata
from pathlib import Path
import platform
import re


PRODUCT = "strata"
CHANNEL = "stable"
SCHEMA = "strata-update-status.v1"
MANAGEMENT_URL = "https://thehiddencanopy.com/downloads.html#strata"
MAX_AGE = timedelta(hours=24)
_SEAL = object()
_PLATFORM = frozenset({"windows-x64", "windows-arm64", "linux-x64", "linux-arm64", "macos-x64", "macos-arm64"})


def comparable_version(value):
    if not isinstance(value, str) or len(value) > 43:
        return None
    parts = value.split(".")
    if len(parts) not in (3, 4):
        return None
    if any(not re.fullmatch(r"(?:0|[1-9][0-9]{0,9})", p) for p in parts):
        return None
    numbers = tuple(int(p) for p in parts)
    if any(n > 0xFFFFFFFF for n in numbers):
        return None
    return numbers + (0,) * (4 - len(numbers))


def _bound_hex(value, length):
    return (isinstance(value, str) and len(value) == length
            and re.fullmatch(r"[0-9a-f]+", value) is not None
            and any(ch != "0" for ch in value))


@dataclass(frozen=True, slots=True, init=False)
class VerifiedPublishedRelease:
    """Issued by trusted verifier code after authenticating the approved release.

    This is a typed application boundary, not cryptographic verification in
    itself. External JSON, caller flags and arbitrary strings cannot be parsed
    into this object. Only reviewed in-process providers may issue it.
    """
    product: str
    channel: str
    platform: str
    version: str
    catalog_sha256: str
    artifact_sha256: str
    source_revision: str
    verified_at: datetime
    expires_at: datetime

    def __init__(self, *, _seal, product, channel, platform, version, catalog_sha256,
                 artifact_sha256, source_revision, verified_at, expires_at):
        if _seal is not _SEAL:
            raise TypeError("verified provider issuance required")
        for name, value in (
            ("product", product), ("channel", channel), ("platform", platform),
            ("version", version), ("catalog_sha256", catalog_sha256),
            ("artifact_sha256", artifact_sha256), ("source_revision", source_revision),
            ("verified_at", verified_at), ("expires_at", expires_at),
        ):
            object.__setattr__(self, name, value)


class VerifiedReleaseProvider(ABC):
    """Explicit trusted composition-root interface; returns cached snapshots."""

    @abstractmethod
    def snapshot(self, *, product: str, channel: str, platform: str) -> VerifiedPublishedRelease | None:
        """Return an authenticated publisher-approved published release, or None."""

    @staticmethod
    def _verified_published_release(**fields) -> VerifiedPublishedRelease:
        # A reviewed provider must verify the source and approval before calling.
        return VerifiedPublishedRelease(_seal=_SEAL, **fields)


def runtime_version() -> str | None:
    """Use metadata belonging to the running installed STRATA package.

    Source-only runs or a different installed distribution do not establish
    an installed app version. Never use the project format or UI footer.
    """
    try:
        dist = metadata.distribution("strata")
        actual = Path(__file__).resolve().with_name("__init__.py")
        installed = Path(dist.locate_file("strata/__init__.py")).resolve()
        version = dist.version
        if actual != installed or comparable_version(version) is None:
            return None
        return version
    except (metadata.PackageNotFoundError, OSError, ValueError, TypeError):
        return None


def runtime_platform() -> str | None:
    names = {"Windows": "windows", "Linux": "linux", "Darwin": "macos"}
    systems = names.get(platform.system())
    machine = platform.machine().lower()
    arch = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(machine)
    candidate = f"{systems}-{arch}" if systems and arch else None
    return candidate if candidate in _PLATFORM else None


def _utc(value):
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("verification time must be timezone aware")
    return value.astimezone(timezone.utc)


def project_update_status(provider, installed_version, installed_platform, now) -> dict:
    """Fail closed if anything is unknown, stale, unapproved, or not newer."""
    hidden = {"schema": SCHEMA, "status": "unknown"}
    current = comparable_version(installed_version)
    if (not isinstance(provider, VerifiedReleaseProvider) or current is None
            or not isinstance(installed_platform, str) or installed_platform not in _PLATFORM):
        return hidden
    try:
        now = _utc(now)
        release = provider.snapshot(product=PRODUCT, channel=CHANNEL, platform=installed_platform)
        if (not isinstance(release, VerifiedPublishedRelease)
                or release.product != PRODUCT or release.channel != CHANNEL
                or release.platform != installed_platform
                or not _bound_hex(release.catalog_sha256, 64)
                or not _bound_hex(release.artifact_sha256, 64)
                or not _bound_hex(release.source_revision, 40)):
            return hidden
        verified, expires = _utc(release.verified_at), _utc(release.expires_at)
        if verified > now or now - verified > MAX_AGE or expires <= now or expires <= verified:
            return hidden
        latest = comparable_version(release.version)
        if latest is None:
            return hidden
        if latest <= current:
            return {"schema": SCHEMA, "status": "no_update"}
        valid_until = min(expires, verified + MAX_AGE)
        return {"schema": SCHEMA, "status": "available", "product": PRODUCT,
                "channel": CHANNEL, "platform": installed_platform,
                "installed_version": installed_version, "available_version": release.version,
                "verified_at": verified.isoformat(), "valid_until": valid_until.isoformat()}
    except Exception:
        # Malformed or failed provider calls cannot appear as an update.
        return hidden
