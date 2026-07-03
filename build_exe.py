#!/usr/bin/env python3
"""Build YT Media Ultra EXE — Design System Edition"""
import subprocess, os, shutil

src = os.path.expanduser("~/yt2mp3_pro.py")
dst_dir = os.path.expanduser("~/dist")
icon_path = None

# Clean previous
if os.path.exists(dst_dir):
    shutil.rmtree(dst_dir)

subprocess.run([
    "pyinstaller",
    "--noconfirm",
    "--onefile",
    "--windowed",
    "--name", "YT_Media_Ultra",
    "--collect-all", "customtkinter",
    "--collect-all", "tkinterdnd2",
    "--collect-all", "pystray",
    "--hidden-import", "PIL._tkinter_finder",
    "--add-data", f"{os.path.dirname(__file__) or '.'}{os.pathsep}.",
    src
], check=True)
