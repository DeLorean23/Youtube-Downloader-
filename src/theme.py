# -*- coding: utf-8 -*-
"""Farben (wie in DeLorean Tube) und Dateipfade. Created by DeLorean23"""
import os
import sys

BG = "#0f0f0f"
CARD = "#1e1e1e"
CARD2 = "#272727"
TEXT = "#f1f1f1"
DIM = "#aaaaaa"
ACCENT = "#ff3b30"
ACCENT_DARK = "#c62a21"
GREEN = "#3ddc84"


def resource(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)
