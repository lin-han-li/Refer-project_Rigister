# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path


project_dir = Path(globals().get("SPECPATH", ".")).resolve().parent
root_spec_path = project_dir / "ncs_register.spec"
exec(root_spec_path.read_text(encoding="utf-8"))
