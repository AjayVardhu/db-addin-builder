# -*- coding: utf-8 -*-
"""Open the docked panel registered by the extension's startup.py (card 15)."""
# Button script. Use the same id as PANEL_ID in startup.py (assets/pyrevit/panel_startup.py).
# Revit creates a docked panel only while a model is open, so this button needs an open model.
from pyrevit import forms

PANEL_ID = "6f1c2a4e-3b7d-4c55-9a0e-2d8b7f41c9a3"

try:
    forms.open_dockable_panel(PANEL_ID)
except Exception:
    forms.alert("The Set Comments panel could not be opened. Open a project first. If the panel was "
                "added just now, reload pyRevit and try again.", title="Set Comments")
