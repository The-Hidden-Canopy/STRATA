# STRATA

[English](README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [Français](README.fr.md)

### English overview

STRATA reconstructs how a place changed over time using maps, photographs, terrain, and historical records. It keeps evidence, assertions, and their provenance separate and exports scenes without relying on a particular renderer.

### 简体中文

STRATA 利用地图、照片、地形和历史档案，重建同一地点在不同时期的面貌。它分别保存证据、陈述及其来源，并可导出不依赖特定渲染器的场景。

### 日本語

STRATA は、地図、写真、地形、歴史資料をもとに、同じ場所が時代とともにどう変化したかを再構成します。証拠、主張、出典を分けて管理し、特定のレンダラーに依存しない形式でシーンを書き出せます。

### Français

STRATA reconstitue l’évolution d’un lieu à partir de cartes, de photographies, de données de terrain et d’archives. Il conserve séparément les preuves, les affirmations et leur provenance, et exporte les scènes sans dépendre d’un moteur de rendu particulier.

STRATA is a local-first, renderer-independent spatial-temporal evidence and reconstruction engine for rebuilding the same physical place across time from maps, photographs, terrain, records, 3D geometry, and historical documents.

The project is designed for open-source, offline work:

- portable directory-form `strata` projects;
- human-readable `manifest.json` plus SQLite metadata;
- SHA-256 content-addressed source blobs;
- lossless historical dates and uncertain intervals;
- evidence, observations, assertions, branches, and provenance as separate records;
- deterministic scene compilation and renderer-neutral exports;
- a build-free local workbench served on loopback.

No account, hosted database, telemetry, or mandatory cloud service is required.

## Quick Start

```text
python -m venv .venv
.venv\Scripts\activate       # Windows
pip install -e .

strata init demo.strata --title "Historic Downtown"
strata import geojson map.geojson --project demo.strata
strata entity create building --name "Old Hotel" --project demo.strata
strata compile --project demo.strata --time 1920 --branch main --output build/1920
strata serve --project demo.strata
```

Open the printed loopback URL in a browser. The local workbench opens the project itself: it lists project entities and sources, lets you select a branch and historical time, and shows compiled state records and bounded historical assertion/support references for the selected branch and time. It is read-only and does not render geometry or export the live project; use the CLI for compilation and export. A separately labeled synthetic demo is available at /demo.

## Project Layout

A STRATA project is portable and self-contained:

```text
demo.strata/
  manifest.json
  project.db
  blobs/       # content-addressed source bytes
  previews/    # disposable previews
  exports/     # generated packages
  cache/       # disposable cache
  logs/        # local diagnostics
```

The authoritative SQLite schema is owned by STRATA and is migration-versioned. Existing v1 projects migrate to the native `strata_project` table when opened for writing. Read-only inspection refuses unsupported or unmigrated schemas instead of relabeling them.

## Core Model

```text
source bytes
    |
content-addressed blob
    |
source -> source region -> observation -> assertion
                                      |
                              branch decision
                                      |
                             temporal entity state
                                      |
                              compiled scene package
```

Evidence is not historical truth by itself. Assertions retain their support and uncertainty, and branches preserve competing interpretations without overwriting the base project.

## Development

```text
python -m unittest discover -s tests -v
python -m compileall -q strata
cmake -S . -B build/cmake
cmake --build build/cmake --config Release
ctest --test-dir build/cmake -C Release --output-on-failure
```

See [docs/architecture.md](docs/architecture.md) for the storage and reconstruction model. The repository-aligned engineering plan is the roadmap for migrations, native-core work, geometry, evidence registration, and renderer interoperability.

## Download availability

Official Hidden Canopy catalog: [Current download availability](https://thehiddencanopy.com/downloads.html#strata). Source/build instructions above remain the reference for this repository.
