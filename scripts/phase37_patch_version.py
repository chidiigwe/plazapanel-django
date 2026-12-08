from pathlib import Path

p = Path("core/version.py")
if not p.exists():
    raise SystemExit("core/version.py not found")

text = p.read_text()
lines = []
for line in text.splitlines():
    if line.startswith("PLAZAPANEL_VERSION"):
        line = 'PLAZAPANEL_VERSION = "0.1.0-mvp-rc21"'
    elif line.startswith("PLAZAPANEL_RELEASE_STAGE"):
        line = 'PLAZAPANEL_RELEASE_STAGE = "Website Provisioning Finalization"'
    elif line.startswith("PLAZAPANEL_PHASE"):
        line = 'PLAZAPANEL_PHASE = "Phase 37"'
    elif line.startswith("PLAZAPANEL_BUILD"):
        line = 'PLAZAPANEL_BUILD = "Phase 37 · Website Provisioning Finalization"'
    lines.append(line)

p.write_text("\n".join(lines) + "\n")
print("Updated core/version.py to Phase 37.")
