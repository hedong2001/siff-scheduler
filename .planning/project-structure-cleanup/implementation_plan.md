# Project Structure Cleanup Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Separate source data, generated data, local runtime state, documentation, package code, and tests.

**Architecture:** Keep the existing Python package layout stable. Move data and documentation files into clearer folders, update path references, and keep SQLite as local runtime state under `data/local`.

**Tech Stack:** Python CLI, SQLite, pytest, git.

---

### Task 1: Move Files Into Clear Top-Level Areas

**Files:**
- Move source data to `data/source/`
- Move generated CSV files to `data/generated/`
- Move local SQLite data to `data/local/`
- Move project logs to `.planning/project-structure-cleanup/`
- Move design specs to `docs/specs/`

- [x] Create target folders.
- [x] Move tracked source data and docs with `git mv`.
- [x] Move local SQLite database with `mv` because it is ignored runtime state.

### Task 2: Update Path References

**Files:**
- Modify: `README.md`
- Modify: `siff_scheduler/db.py`
- Modify: `tests/test_importers.py`
- Modify: `tests/test_transfers_solver.py`
- Modify: `.planning/project-structure-cleanup/*.md`

- [x] Set the default database path to `data/local/siff.sqlite`.
- [x] Update examples to use `data/source/2025`, `data/source/theatre-list.md`, and `data/generated`.
- [x] Update tests to read source fixtures from `data/source`.

### Task 3: Keep Runtime Artifacts Out Of Git

**Files:**
- Modify: `.gitignore`

- [x] Ignore SQLite files recursively under `data/`.
- [x] Ignore generated route audits and itinerary markdown reports.
- [x] Keep the tracked transfer-pair seed CSV in `data/generated`.

### Task 4: Verify And Commit

- [x] Remove Python and pytest caches outside `.venv`.
- [x] Run `.venv/bin/python -m pytest`.
- [x] Review `git status --short`.
- [x] Commit the project structure cleanup.
