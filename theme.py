"""Colours and fonts shared by the app and its dialogs."""
import sys

import customtkinter as ctk

# ---- look
BG = "#0B0D0F"
CARD = "#121518"
CARD2 = "#191D21"
LINE = "#2B3136"
TEXT = "#E8EAED"
MUTED = "#8A93A3"
TEAL = "#00DCD2"
TEAL_D = "#00A89F"
PINK = "#DC1E78"
PINK_D = "#B0175F"
RED = "#FF5C6C"
GREEN = "#3DDC84"
FONT_NAME = "Leelawadee UI" if sys.platform == "win32" else "Tahoma"
MONO = "Consolas" if sys.platform == "win32" else "DejaVu Sans Mono"


def M(size=13, weight="bold"):
    return ctk.CTkFont(family=MONO, size=size, weight=weight)


def F(size=13, weight="normal"):
    return ctk.CTkFont(family=FONT_NAME, size=size, weight=weight)
