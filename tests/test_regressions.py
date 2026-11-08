"""Regression tests for the seven post-milestone hardening fixes.

Each test pins behaviour that was previously missing/broken:

1. ``load_config`` sanitises user-supplied render parameters.
2. ``load_config`` emits ``transition_tau_s`` / ``transient_tau_s``.
3. Native core rejects filter orders it cannot represent (> 4 SOS sections).
4. ``make_renderer`` degrades to Python on *any* native failure.
5. Native render block keeps a live gain when only ``decorr`` is supplied.
6. GUI config lookup never consults the current working directory.
7. Harness verdict is a hard gate (and callers abort instead of warning).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

import concerto.native as native
from concerto.ai.harness import evaluate_stems
from concerto.ai.separation import Stems
from concerto.dsp.upmix import UpmixRenderer, load_config
from concerto.native import (
    NativeCoreUnavailable,
    NativeUpmixRenderer,
    library_available,
)

SR = 48000
_REPO = Path(__file__).resolve().parent.parent
_DEFAULT_CFG = _REPO / "configs" / "default.toml"


def _load_toml(tmp_path: Path, body: str) -> dict:
    p = tmp_path / "cfg.toml"
    p.write_text(body, encoding="utf-8")
    return load_config(p)


# ---------------------------------------------------------------------------
# 1. load_config sanitisation
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("raw,expected", [(99, 8), (0, 1), (-7, 1)])
def test_load_config_clamps_filter_order(tmp_path, raw, expected):
    cfg = _load_toml(tmp_path, f"[surround]\nfilter_order = {raw}\n")
    assert cfg["filter_order"] == expected


@pytest.mark.parametrize("raw,expected", [(-50.0, 20.0), (20.0, 20.0), (5000.0, 2000.0), (2000.0, 2000.0)])
def test_load_config_clamps_highpass(tmp_path, raw, expected):
    cfg = _load_toml(tmp_path, f"[surround]\nhighpass_hz = {raw}\n")
    assert cfg["highpass_hz"] == pytest.approx(expected)


@pytest.mark.parametrize("raw,expected", [(50.0, 200.0), (200.0, 200.0), (99999.0, 20000.0), (20000.0, 20000.0)])
def test_load_config_clamps_lowpass(tmp_path, raw, expected):
    cfg = _load_toml(tmp_path, f"[surround]\nlowpass_hz = {raw}\n")
    assert cfg["lowpass_hz"] == pytest.approx(expected)


@pytest.mark.parametrize("hp,lp,exp_hp,exp_lp", [
    (1500.0, 1000.0, 150.0, 8000.0),   # inverted pair -> documented safe band
    (8000.0, 8000.0, 2000.0, 8000.0),  # hp clamps to 2000, pair becomes valid
])
def test_load_config_resets_inverted_band_pair(tmp_path, hp, lp, exp_hp, exp_lp):
    cfg = _load_toml(
        tmp_path,
        f"[surround]\nhighpass_hz = {hp}\nlowpass_hz = {lp}\n",
    )
    assert (cfg["highpass_hz"], cfg["lowpass_hz"]) == (exp_hp, exp_lp)
    assert cfg["highpass_hz"] < cfg["lowpass_hz"]


def test_load_config_orders_gain_bounds(tmp_path):
    cfg = _load_toml(
        tmp_path,
        "[surround]\ngain_min = 3.0\ngain_max = 1.0\n",
    )
    assert cfg["gain_min"] <= cfg["gain_max"]
    assert (cfg["gain_min"], cfg["gain_max"]) == (1.0, 3.0)


def test_load_config_orders_adaptive_beta_bounds(tmp_path):
    cfg = _load_toml(
        tmp_path,
        "[adaptive]\nbeta_min = 0.90\nbeta_max = 0.10\n",
    )
    assert cfg["beta_min"] <= cfg["beta_max"]
    assert (cfg["beta_min"], cfg["beta_max"]) == (0.10, 0.90)


def test_load_config_rejects_nan_and_non_numeric(tmp_path):
    cfg = _load_toml(
        tmp_path,
        "[surround]\n"
        "highpass_hz = nan\n"
        "lowpass_hz = \"wide\"\n"
        "filter_order = \"loud\"\n"
        "gain_max = \"loud\"\n",
    )
    assert cfg["highpass_hz"] == 150.0
    assert cfg["lowpass_hz"] == 8000.0
    assert cfg["filter_order"] == 4
    assert cfg["gain_max"] == 2.0


# ---------------------------------------------------------------------------
# 2. transition/transient time constants are emitted
# ---------------------------------------------------------------------------

def test_default_config_emits_transition_and_transient_tau():
    cfg = load_config(_DEFAULT_CFG)
    # configs/default.toml sets transition_tau_s = 2.0; callers previously
    # fell back to a hard-coded 1.5 s because the key was never emitted.
    assert cfg["transition_tau_s"] == pytest.approx(2.0)
    assert cfg["transient_tau_s"] == pytest.approx(0.05)


def test_configured_tau_values_survive_load(tmp_path):
    cfg = _load_toml(
        tmp_path,
        "[adaptive]\ntransition_tau_s = 7.5\ntransient_tau_s = 0.25\n",
    )
    assert cfg["transition_tau_s"] == pytest.approx(7.5)
    assert cfg["transient_tau_s"] == pytest.approx(0.25)


def test_tau_defaults_when_absent(tmp_path):
    cfg = _load_toml(tmp_path, "[surround]\ngain = 0.2\n")
    assert cfg["transition_tau_s"] == pytest.approx(2.0)
    assert cfg["transient_tau_s"] == pytest.approx(0.05)


# ---------------------------------------------------------------------------
# 3 & 4. native bridge capacity guard and broad fallback
# ---------------------------------------------------------------------------

_needs_native = pytest.mark.skipif(
    not library_available(), reason="native core not built")


@_needs_native
def test_native_rejects_filter_order_above_sos_capacity():
    cfg = load_config(_DEFAULT_CFG)
    cfg["filter_order"] = 5  # 10 SOS sections > native struct's 4
    with pytest.raises(NativeCoreUnavailable):
        NativeUpmixRenderer(SR, dict(cfg))


@_needs_native
def test_make_renderer_falls_back_for_high_filter_order():
    cfg = load_config(_DEFAULT_CFG)
    cfg["filter_order"] = 5
    with pytest.warns(RuntimeWarning):
        renderer = native.make_renderer(SR, dict(cfg))
    assert type(renderer) is UpmixRenderer


def test_make_renderer_degrades_on_arbitrary_exception(monkeypatch):
    cfg = load_config(_DEFAULT_CFG)
    monkeypatch.setattr(native, "library_available", lambda: True)

    def explode(sample_rate, config):
        raise ValueError("simulated ABI mismatch")

    monkeypatch.setattr(native, "NativeUpmixRenderer", explode)
    with pytest.warns(RuntimeWarning, match="Python reference"):
        renderer = native.make_renderer(SR, dict(cfg))
    assert type(renderer) is UpmixRenderer


# ---------------------------------------------------------------------------
# 5. native live gain survives a decorr-only render block
# ---------------------------------------------------------------------------

@_needs_native
def test_native_gain_persists_when_only_decorr_is_supplied():
    cfg = load_config(_DEFAULT_CFG)
    rng = np.random.default_rng(7)
    left = (0.2 * rng.standard_normal(4096)).astype(np.float32)
    right = (0.2 * rng.standard_normal(4096)).astype(np.float32)

    # A: gain=2.0, then decorr-only.  B: resend gain=2.0 on the second block.
    a = NativeUpmixRenderer(SR, dict(cfg))
    b = NativeUpmixRenderer(SR, dict(cfg))

    a_first = a.render_block(left, right, gain=2.0)
    b_first = b.render_block(left, right, gain=2.0)
    for x, y in zip(a_first, b_first):
        np.testing.assert_array_equal(x, y)

    a_second = a.render_block(left, right, decorr=0.0)
    b_second = b.render_block(left, right, gain=2.0, decorr=0.0)

    # Surround channels (SL, SR, BL, BR) carry the live gain.
    for idx in range(4, 8):
        np.testing.assert_allclose(a_second[idx], b_second[idx], rtol=0, atol=1e-6)
    # Guard against a vacuous comparison on silent surround output.
    assert float(np.max(np.abs(b_second[4]))) > 1e-3


# ---------------------------------------------------------------------------
# 6. GUI config lookup ignores the CWD
# ---------------------------------------------------------------------------

def _workers_module():
    pytest.importorskip("PySide6")
    from concerto.gui import workers
    return workers


def _install_decoy_config(root: Path) -> Path:
    decoy = root / "configs"
    decoy.mkdir(parents=True, exist_ok=True)
    target = decoy / "default.toml"
    target.write_text("[surround]\ngain = 9.0\n", encoding="utf-8")
    return target


def test_gui_config_path_ignores_cwd(monkeypatch, tmp_path):
    workers = _workers_module()
    decoy = _install_decoy_config(tmp_path)
    monkeypatch.chdir(tmp_path)

    configs_dir = workers._configs_dir()
    default_path = workers._default_config_path()

    assert default_path == configs_dir / "default.toml"
    assert default_path.exists()
    assert default_path != decoy
    assert str(tmp_path) not in str(default_path)
    assert default_path.resolve().is_relative_to(_REPO)


def test_gui_config_path_prefers_frozen_bundle(monkeypatch, tmp_path):
    workers = _workers_module()
    bundle_configs = tmp_path / "bundle" / "configs"
    bundle_configs.mkdir(parents=True)
    (bundle_configs / "default.toml").write_text("[surround]\ngain = 0.25\n",
                                                 encoding="utf-8")
    exe_dir = tmp_path / "app"
    exe_dir.mkdir()
    decoy = _install_decoy_config(tmp_path)

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "bundle"), raising=False)
    monkeypatch.setattr(sys, "executable", str(exe_dir / "concerto.exe"))
    monkeypatch.chdir(tmp_path)

    assert workers._configs_dir() == bundle_configs
    assert workers._default_config_path() != decoy
    assert workers._default_config_path() == bundle_configs / "default.toml"


def test_gui_config_path_frozen_exe_dir_fallback(monkeypatch, tmp_path):
    workers = _workers_module()
    exe_dir = tmp_path / "app"
    exe_configs = exe_dir / "configs"
    exe_configs.mkdir(parents=True)
    (exe_configs / "default.toml").write_text("[surround]\ngain = 0.25\n",
                                              encoding="utf-8")
    decoy = _install_decoy_config(tmp_path)

    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe_dir / "concerto.exe"))
    monkeypatch.chdir(tmp_path)

    assert workers._configs_dir() == exe_configs
    assert workers._default_config_path() != decoy


# ---------------------------------------------------------------------------
# 7. Harness verdict itself (the gate callers must honour)
# ---------------------------------------------------------------------------

def _mix_and_stems(n: int = SR * 2):
    """Synthetic mix = vocals + drums; stems are the exact sources."""
    rng = np.random.default_rng(0)
    t = np.arange(n) / SR
    voc = 0.25 * (np.sin(2 * np.pi * 300 * t) + np.sin(2 * np.pi * 900 * t))
    drums_l = np.zeros(n)
    drums_r = np.zeros(n)
    for start in range(0, n, SR // 2):
        decay = np.exp(-0.002 * np.arange(3000))
        drums_l[start:start + 3000] += 0.4 * decay * rng.standard_normal(3000)
        drums_r[start:start + 3000] += 0.4 * decay * rng.standard_normal(3000)
    voc_l = voc.astype(np.float32)
    voc_r = voc.copy().astype(np.float32)
    mix_l = (voc_l + drums_l.astype(np.float32)).astype(np.float32)
    mix_r = (voc_r + drums_r.astype(np.float32)).astype(np.float32)
    stems = Stems(
        vocals=(voc_l, voc_r),
        drums=(drums_l.astype(np.float32), drums_r.astype(np.float32)),
        bass=(np.zeros(n, dtype=np.float32),) * 2,
        other=(np.zeros(n, dtype=np.float32),) * 2,
    )
    return mix_l, mix_r, stems


def _failed_checks(report) -> set[str]:
    return {c["check"] for c in report.checks if not c["passed"]}


def test_gate_rejects_misaligned_stems():
    mix_l, mix_r, stems = _mix_and_stems()
    shifted = Stems(*(tuple(ch[500:] for ch in s) for s in stems))
    rep = evaluate_stems(mix_l, mix_r, shifted, SR)
    assert rep.passed is False
    assert "alignment" in _failed_checks(rep)
    assert json.loads(rep.to_json())["passed"] is False


def test_gate_rejects_poor_recombination():
    mix_l, mix_r, stems = _mix_and_stems()
    bad = Stems((stems.vocals[0] * 0.5, stems.vocals[1] * 0.5),
                stems.drums, stems.bass, stems.other)
    rep = evaluate_stems(mix_l, mix_r, bad, SR)
    assert rep.passed is False
    assert "recombination" in _failed_checks(rep)


def test_gate_accepts_perfect_stems():
    # Control: the gate is not simply always-failing.
    mix_l, mix_r, stems = _mix_and_stems()
    rep = evaluate_stems(mix_l, mix_r, stems, SR)
    assert rep.passed is True
    assert not _failed_checks(rep)
