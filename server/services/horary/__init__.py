"""Deterministic Horar integration using the application's pinned engine."""

# Workers, CLI consumers and tests also enter here without importing app.py.
# Apply the same fail-closed identity check before any service imports native
# classes; otherwise an editable installation can silently select an old engine.
from horar_runtime_pin_v1 import pin_engine

pin_engine()
