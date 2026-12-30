"""Niri 声明式配置资源、同步事务与实时查询测试。"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from nirice.niri import NiriController, load_assets

ASSETS = load_assets()
FRAGMENTS = ASSETS.fragments()
CONFIG_KDL = FRAGMENTS["config.kdl"]


def _binding_combos(text: str) -> list[str]:
    body = text.split("binds {", 1)[1].rsplit("}", 1)[0]
    combos: list[str] = []
    for raw in body.splitlines():
        line = raw.strip()
        if not line or line.startswith("//") or "{" not in line:
            continue
        keys = line.split("{", 1)[0].strip().split()
        if keys:
            combos.append("+".join(sorted(part.upper() for part in keys[0].split("+"))))
    return combos


_MODIFIERS = {"MOD", "SUPER", "CTRL", "ALT", "SHIFT"}


def _binding_actions(text: str) -> dict[str, str]:
    body = text.split("binds {", 1)[1].rsplit("}", 1)[0]
    actions: dict[str, str] = {}
    for raw in body.splitlines():
        line = raw.strip()
        if not line or line.startswith("//") or "{" not in line:
            continue
        head, _, tail = line.partition("{")
        actions[head.strip().split()[0]] = tail.split(";", 1)[0].strip()
    return actions


def _binding_titles(text: str) -> dict[str, str]:
    body = text.split("binds {", 1)[1].rsplit("}", 1)[0]
    titles: dict[str, str] = {}
    marker = re.compile(r'hotkey-overlay-title="([^"]*)"')
    for raw in body.splitlines():
        line = raw.strip()
        if not line or line.startswith("//") or "{" not in line:
            continue
        head = line.split("{", 1)[0]
        match = marker.search(head)
        if match:
            titles[head.split()[0]] = match.group(1)
    return titles


def _fake_niri(home: Path, valid: bool = True) -> Path:
    binary = home / "fake-niri"
    binary.write_text(
        f'#!/bin/sh\ncase "$1" in\n  validate) exit {0 if valid else 1};;\n  msg) exit 0;;\nesac\nexit 1\n',
        encoding="utf-8",
    )
    binary.chmod(0o755)
    return binary


def _controller(xdg: dict[str, Path], *, valid: bool = True, dry_run: bool = False) -> NiriController:
    binary = _fake_niri(xdg["home"], valid)
    return NiriController(dry_run=dry_run, home_dir=xdg["home"], config_dir=xdg["config"], binary=str(binary))


def test_fragment_source_is_declarative_resources() -> None:
    assert set(FRAGMENTS) == {
        "config.kdl",
        "animation.kdl",
        "autostart.kdl",
        "input.kdl",
        "keybinds.kdl",
        "layout.kdl",
        "rules.kdl",
        "misc.kdl",
    }
    includes = set(re.findall(r'include "\./cfg/([^"]+)"', CONFIG_KDL))
    assert includes == set(FRAGMENTS) - {"config.kdl"} | {"display.kdl"}
    assert ASSETS.manifest["default_animation"] in ASSETS.animations


def test_keybinds_meet_requirements() -> None:
    binds = FRAGMENTS["keybinds.kdl"]
    actions = _binding_actions(binds)
    assert "Mod+T" in binds and 'spawn "tern-guard"' in binds
    assert "Mod+Q" in binds and "close-window" in binds
    assert actions["Mod+R"] == "switch-preset-column-width"
    assert "Mod+D" in binds and "panel-toggle launcher" in binds
    assert "Mod+V" in binds and "panel-toggle clipboard" in binds
    assert "focus-workspace-up" in binds and "focus-workspace-down" in binds
    assert "fullscreen-window" not in binds


def test_navigation_layers_remain_distinct() -> None:
    actions = _binding_actions(FRAGMENTS["keybinds.kdl"])
    assert actions["Mod+K"] == "focus-window-up"
    assert actions["Mod+J"] == "focus-window-down"
    assert actions["Mod+Up"] == "focus-workspace-up"
    assert actions["Mod+Down"] == "focus-workspace-down"
    assert actions["Mod+C"] == "center-column"
    assert actions["Mod+Z"] == "move-column-to-first"
    assert actions["Mod+X"] == "move-column-to-last"


def test_keybinds_combinations_and_overlay_titles() -> None:
    text = FRAGMENTS["keybinds.kdl"]
    combos = _binding_combos(text)
    assert len(combos) > 30
    assert not {c for c in combos if combos.count(c) > 1}
    multi = [combo for combo in combos if sum(part in _MODIFIERS for part in combo.split("+")) > 1]
    assert multi == ["MOD+S+SHIFT"]
    assert "satty" in next(line for line in text.splitlines() if line.strip().startswith("Mod+Shift+S"))
    missing: list[str] = []
    for raw in text.split("binds {", 1)[1].rsplit("}", 1)[0].splitlines():
        line = raw.strip()
        if not line or line.startswith("//") or "{" not in line or "hotkey-overlay-title=null" in line:
            continue
        if not re.search(r'hotkey-overlay-title="[^"]*[\u4e00-\u9fff]', line):
            missing.append(line.split("{", 1)[0].strip())
    assert not missing


def test_readme_keybind_table_matches_source() -> None:
    readme = Path(__file__).resolve().parents[1] / "README.md"
    section = readme.read_text(encoding="utf-8").split("## ⌨️ 默认快捷键设计", 1)[1].split("##", 1)[0]
    rows = [line for line in section.splitlines() if line.startswith("|")][2:]
    titles = _binding_titles(FRAGMENTS["keybinds.kdl"])
    cells = [line.split("|") for line in rows]
    assert [cell[2].strip() for cell in cells] == [f"`{combo}`" for combo in titles]
    assert [cell[3].strip() for cell in cells] == list(titles.values())


def test_animations_are_complete_resources() -> None:
    assert {"arctic", "snappy", "silky", "instant"} <= set(ASSETS.animations)
    for preset in ASSETS.animations.values():
        assert preset.content.strip().startswith("animations {")
        assert preset.content.strip().endswith("}")
    with pytest.raises(ValueError, match="未知动效"):
        ASSETS.fragments("unknown")


def test_layout_centering_and_width_presets() -> None:
    layout = FRAGMENTS["layout.kdl"]
    assert "gaps 12" in layout and "always-center-single-column" in layout
    block = layout.split("preset-column-widths {", 1)[1].split("}", 1)[0]
    proportions = [float(line.split()[1]) for line in block.splitlines() if line.strip().startswith("proportion")]
    assert len(proportions) >= 3 and proportions == sorted(proportions) and proportions[-1] == 1.0
    heights = layout.split("preset-window-heights {", 1)[1].split("}", 1)[0]
    height_proportions = [
        float(line.split()[1]) for line in heights.splitlines() if line.strip().startswith("proportion")
    ]
    assert height_proportions[-1] == 1.0
    active = [line for line in layout.splitlines() if line.strip().startswith("default-column-width")]
    assert not active


def test_visual_rules_use_efficient_effects_and_safe_sizes() -> None:
    rules = FRAGMENTS["rules.kdl"]
    assert "geometry-corner-radius 16" in rules
    assert "xray false" not in rules
    assert "match is-floating=true" in rules and "shadow {" in rules
    assert 'match app-id=r#"^(so\\.stencil\\.tern|kitty|Alacritty|foot|org\\.wezfurlong\\.wezterm)$"#' in rules
    assert "fixed 1080" not in rules and "fixed 920" not in rules
    assert "default-column-width { proportion 0.44; }" in rules
    assert "default-window-height { proportion 0.82; }" in rules
    assert "open-floating true" in rules.split('match app-id="de.feschber.LanMouse"', 1)[1]


def test_environment_contract() -> None:
    block = FRAGMENTS["misc.kdl"].split("environment {", 1)[1].split("}", 1)[0]
    pairs = dict(re.findall(r'^\s*(\w+)\s+"([^"]*)"', block, re.MULTILINE))
    assert pairs.get("XMODIFIERS") == "@im=fcitx"
    assert pairs.get("TERMINAL") == "tern"
    assert pairs.get("XMODIFIERS") == "@im=fcitx"
    assert "GTK_IM_MODULE" not in pairs
    assert "STENCIL_DISPLAY_SERVER" not in pairs


@pytest.mark.skipif(shutil.which("niri") is None, reason="需要 Niri 校验器")
def test_all_source_resources_pass_real_validate(xdg: dict[str, Path]) -> None:
    ctl = NiriController(config_dir=xdg["config"])
    ctl.sync()
    ok, message = ctl.validate()
    assert ok, message
    assert 'include "noctalia.kdl" optional=true' in (ctl.niri_dir / "config.kdl").read_text(encoding="utf-8")


def test_sync_writes_full_set_and_is_idempotent(xdg: dict[str, Path]) -> None:
    ctl = _controller(xdg)
    results = ctl.sync()
    assert all(result.changed and result.created for result in results)
    for name, content in ctl.desired().items():
        assert ctl.read_fragment(name) == content.rstrip() + "\n"
    assert (ctl.cfg_dir / "display.kdl").read_text(encoding="utf-8") == ASSETS.display_kdl
    again = ctl.sync()
    assert all(not result.changed for result in again)


def test_sync_overwrites_managed_and_keeps_machine_files(xdg: dict[str, Path]) -> None:
    ctl = _controller(xdg)
    ctl.sync()
    display = ctl.cfg_dir / "display.kdl"
    generated = ctl.niri_dir / "noctalia.kdl"
    display.write_text("output custom\n", encoding="utf-8")
    generated.write_text("// generated\n", encoding="utf-8")
    layout = ctl.fragment_path("layout.kdl")
    layout.write_text("// local drift\n", encoding="utf-8")
    (ctl.niri_dir / "config.kdl").write_text("// old root\n", encoding="utf-8")
    ctl.sync()
    assert layout.read_text(encoding="utf-8") == FRAGMENTS["layout.kdl"].rstrip() + "\n"
    assert (ctl.niri_dir / "config.kdl").read_text(encoding="utf-8") == CONFIG_KDL.rstrip() + "\n"
    assert display.read_text(encoding="utf-8") == "output custom\n"
    assert generated.read_text(encoding="utf-8") == "// generated\n"


def test_dry_run_validates_without_writing(xdg: dict[str, Path]) -> None:
    ctl = _controller(xdg, dry_run=True)
    results = ctl.sync()
    assert results and all(result.changed for result in results)
    assert not ctl.niri_dir.exists()


def test_preflight_failure_writes_nothing(xdg: dict[str, Path]) -> None:
    ctl = _controller(xdg, valid=False)
    with pytest.raises(ValueError):
        ctl.sync()
    assert not ctl.niri_dir.exists()


def test_preflight_rejects_symlinked_fragment(xdg: dict[str, Path]) -> None:
    ctl = _controller(xdg)
    ctl.cfg_dir.mkdir(parents=True)
    outside = xdg["home"] / "outside.kdl"
    outside.write_text("untouchable\n", encoding="utf-8")
    ctl.fragment_path("layout.kdl").symlink_to(outside)
    with pytest.raises(ValueError, match="符号链接"):
        ctl.sync()
    assert outside.read_text(encoding="utf-8") == "untouchable\n"
    assert not (ctl.niri_dir / "config.kdl").exists()


def test_commit_failure_restores_previous_files(xdg: dict[str, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    ctl = _controller(xdg)
    ctl.niri_dir.mkdir()
    root = ctl.niri_dir / "config.kdl"
    root.write_text("old root\n", encoding="utf-8")
    layout = ctl.fragment_path("layout.kdl")
    layout.parent.mkdir()
    layout.write_text("old layout\n", encoding="utf-8")
    real_replace = os.replace

    def fail_layout(source: str | Path, target: str | Path) -> None:
        if Path(target) == layout:
            raise OSError("disk full")
        real_replace(source, target)

    monkeypatch.setattr("nirice.niri.controller.os.replace", fail_layout)
    with pytest.raises(OSError, match="已恢复原配置"):
        ctl.sync()
    assert root.read_text(encoding="utf-8") == "old root\n"
    assert layout.read_text(encoding="utf-8") == "old layout\n"
    assert not list(layout.parent.glob(".nirice-*"))


def test_queries_use_msg(xdg: dict[str, Path]) -> None:
    binary = xdg["home"] / "niri"
    binary.write_text(
        '#!/bin/sh\ncase "$*" in\n'
        "  'msg --json outputs') echo '{\"DP-2\":{}}';;\n"
        "  'msg --json workspaces') echo '[{\"id\":1}]';;\nesac\n",
        encoding="utf-8",
    )
    binary.chmod(0o700)
    ctl = NiriController(binary=str(binary))
    assert ctl.get_outputs() == {"DP-2": {}}
    assert ctl.get_workspaces() == [{"id": 1}]


def test_validate_without_binary_reports_error(xdg: dict[str, Path]) -> None:
    ctl = NiriController(home_dir=xdg["home"], config_dir=xdg["config"], binary="")
    ok, message = ctl.validate()
    assert not ok and "niri" in message


def test_config_cli_validate_subprocess_keeps_stdout_clean(xdg: dict[str, Path]) -> None:
    import sys

    ctl = _controller(xdg)
    ctl.sync()
    result = subprocess.run([sys.executable, "-m", "nirice", "niri", "check"], capture_output=True, text=True)
    assert result.returncode == 0
    assert "配置语法校验通过" in result.stdout
