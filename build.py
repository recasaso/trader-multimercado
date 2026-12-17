#!/usr/bin/env python3
"""Copia core/tm_core.py a cada carpeta trader-* para que cada skill funcione sola.
Correlo después de editar core/tm_core.py."""
import glob
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
src = os.path.join(HERE, "core", "tm_core.py")
for d in sorted(glob.glob(os.path.join(HERE, "trader-*"))):
    if os.path.basename(d) != "trader-pelosi" and os.path.exists(os.path.join(d, "SKILL.md")):
        shutil.copy2(src, os.path.join(d, "tm_core.py"))
        print("tm_core.py ->", os.path.basename(d))
