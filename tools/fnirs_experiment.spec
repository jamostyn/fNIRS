# PyInstaller recipe for the self-contained Mac app. Run it through
# tools/build_app.sh, which also checks the result and makes the disk image.
import os
import sys

ROOT = os.path.dirname(SPECPATH)  # noqa: F821 -- SPECPATH is defined by PyInstaller
sys.path.insert(0, ROOT)
import app_main  # noqa: E402
import app_version  # noqa: E402

APP_NAME = "fNIRS Experiment"
# The licence texts (tools/collect_notices.py, run before this; it stops the build when one is missing), the
# notice file and the app's own licence go inside the app.
NOTICES = [(os.path.join(ROOT, name), "notices") for name in ("THIRD_PARTY_NOTICES.md", "LICENSE")
           if os.path.exists(os.path.join(ROOT, name))]
if os.path.isdir(os.path.join(ROOT, "notices", "libraries")):
    NOTICES.append((os.path.join(ROOT, "notices", "libraries"), os.path.join("notices", "libraries")))

a = Analysis(  # noqa: F821
    [os.path.join(ROOT, "app_main.py")],
    pathex=[ROOT],
    datas=NOTICES,
    # Programs are imported by name in app_main.run, invisible to the bundler.
    # The shared parts (workspace_shared/, a committed copy) are loaded by name in shared_parts.part.
    hiddenimports=sorted(set(app_main.PROGRAMS.values()) | {
        "workspace_shared", "workspace_shared.data_folders", "workspace_shared.hide_paths"}),
    # The app is released mode only: nothing from dev_only/ (dev_mode.py), and none of the analysis
    # libraries those parts use. Also present in this Python but never used by the app.
    excludes=["dev_only", "numpy", "scipy", "pandas", "matplotlib", "IPython", "jupyter", "notebook",
              "pytest", "matplotlib_inline"],
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz, a.scripts, [], exclude_binaries=True, name=APP_NAME,
    console=False, argv_emulation=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name=APP_NAME)  # noqa: F821
app = BUNDLE(  # noqa: F821
    coll,
    name=f"{APP_NAME}.app",
    bundle_identifier="local.fnirs-experiment",
    info_plist={
        "CFBundleDisplayName": APP_NAME,
        "CFBundleShortVersionString": app_version.__version__,
        "NSHighResolutionCapable": True,
    },
)
