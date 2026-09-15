"""Regression tests for importing the plugin without the local SWMM BMI.

The plugin is registered as an ``ewatercycle.models`` entry point, so
``ewatercycle_swmm.model`` is imported whenever *any* eWaterCycle model is
looked up. If that import raises because the optional ``swmm_bmi`` package is
absent, ``import ewatercycle.models`` breaks for every model -- which is
exactly what happened in 0.1.0 and 0.1.1.
"""
import subprocess
import sys
import textwrap
from importlib.metadata import entry_points
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Blocks ``import swmm_bmi`` so the subprocess behaves like a machine where the
# local BMI package was never installed, even if it happens to be present.
_BLOCK_SWMM_BMI = """
import sys


class _Blocker:
    def find_module(self, name, path=None):
        return None

    def find_spec(self, name, path=None, target=None):
        if name == "swmm_bmi" or name.startswith("swmm_bmi."):
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)
        return None


for _mod in [m for m in sys.modules if m == "swmm_bmi" or m.startswith("swmm_bmi.")]:
    del sys.modules[_mod]
sys.meta_path.insert(0, _Blocker())
"""


def _run_without_swmm_bmi(body: str) -> subprocess.CompletedProcess:
    script = _BLOCK_SWMM_BMI + textwrap.dedent(body)
    return subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )


def _plugin_is_installed() -> bool:
    return any(
        ep.name == "SWMM"
        for ep in entry_points(group="ewatercycle.models")
    )


pytest.importorskip("ewatercycle", reason="ewatercycle not installed")


@pytest.mark.skipif(
    not _plugin_is_installed(),
    reason="ewatercycle-swmm is not installed, so its entry point is not registered",
)
def test_ewatercycle_models_imports_without_local_bmi():
    """``import ewatercycle.models`` must survive a missing ``swmm_bmi``."""
    result = _run_without_swmm_bmi(
        """
        import ewatercycle.models

        assert hasattr(ewatercycle.models, "SWMM"), dir(ewatercycle.models)
        print("OK")
        """
    )
    assert result.returncode == 0, result.stderr
    assert "OK" in result.stdout


def test_import_bmi_returns_placeholder_that_raises_only_on_instantiation():
    """Without ``swmm_bmi`` the plugin module imports; using SWMMLocal fails."""
    result = _run_without_swmm_bmi(
        """
        import sys

        sys.path.insert(0, ".")
        from src.ewatercycle_swmm.model import SWMMLocal, import_bmi

        bmi_class = import_bmi()  # must not raise
        assert SWMMLocal.model_fields["bmi_class"].default is not None

        try:
            bmi_class()
        except ModuleNotFoundError as exc:
            assert "swmm-bmi" in str(exc), str(exc)
            assert "ewatercycle-swmm" not in str(exc), str(exc)
        else:
            raise AssertionError("placeholder BMI should raise when instantiated")
        print("OK")
        """
    )
    assert result.returncode == 0, result.stderr
    assert "OK" in result.stdout


def test_import_bmi_uses_the_real_bmi_when_available():
    """When ``swmm_bmi`` is importable, the real class is returned."""
    pytest.importorskip("swmm_bmi", reason="swmm-bmi not installed")

    from swmm_bmi import SwmmBmi

    from src.ewatercycle_swmm.model import import_bmi

    assert import_bmi() is SwmmBmi
