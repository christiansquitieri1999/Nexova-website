"""Business-performance reporting module for Nexova.

This module is kept separate from ``services/telemetry/`` and the
``GET /telemetry/report`` endpoint. It exposes three endpoints:

- ``GET /reporting/weekly-office-program-performance`` — KPI query
- ``GET /reporting/pipeline-runs/latest`` — last-run status
- ``POST /reporting/pipeline-runs`` — manual trigger

No ETL logic lives here — all data access goes through the query functions
in ``data/pipelines/pipeline.py``.
"""

from __future__ import annotations
