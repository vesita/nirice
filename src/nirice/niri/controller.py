"""Niri 声明式配置同步：完整集合预检、覆盖式写入与实时查询。"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from nirice.core import XDGPaths, run_capture, which
from nirice.niri.assets import NiriAssets, load_assets


@dataclass
class FragmentResult:
    """单个配置文件的同步状态。"""

    name: str
    path: Path
    changed: bool
    created: bool

    def describe(self) -> str:
        if self.created:
            return "已创建"
        if self.changed:
            return "已更新"
        return "已是最新"


class NiriController:
    """把项目内完整配置同步到 `~/.config/niri`，显示器配置独立保留。"""

    def __init__(
        self,
        dry_run: bool = False,
        home_dir: Path | None = None,
        config_dir: Path | None = None,
        binary: str | None = None,
        assets: NiriAssets | None = None,
    ) -> None:
        self.dry_run = dry_run
        self.paths = XDGPaths.resolve(home_dir)
        override = config_dir or self.paths.config
        self.niri_dir = override / "niri"
        self.cfg_dir = self.niri_dir / "cfg"
        self.niri_bin = binary if binary is not None else which("niri")
        self.assets = assets or load_assets()

    # ==================== 运行状态与实时查询 ====================

    def is_installed(self) -> bool:
        return bool(self.niri_bin)

    def is_running(self) -> bool:
        ok, _ = self._niri(["msg", "version"])
        return ok

    def get_version(self) -> str:
        ok, out = self._niri(["msg", "version"])
        if ok:
            for line in out.splitlines():
                if line.lower().startswith("compositor version"):
                    return line.split(":", 1)[1].strip()
        return "已安装（未运行）" if self.niri_bin else "未安装"

    def get_outputs(self) -> dict[str, Any]:
        return self._json(["--json", "outputs"], default={})

    def get_workspaces(self) -> list[dict[str, Any]]:
        return self._json(["--json", "workspaces"], default=[])

    def _niri(self, args: list[str], timeout: int = 5) -> tuple[bool, str]:
        if not self.niri_bin:
            return False, "未找到 niri 可执行文件"
        return run_capture([self.niri_bin, *args], timeout=timeout)

    def _json(self, args: list[str], default: Any) -> Any:
        ok, out = self._niri(["msg", *args])
        if not ok:
            return default
        try:
            value = json.loads(out)
            return value if isinstance(value, type(default)) else default
        except json.JSONDecodeError:
            return default

    # ==================== 校验与重载 ====================

    def validate(self, config_path: Path | None = None) -> tuple[bool, str]:
        target = config_path or (self.niri_dir / "config.kdl")
        if not self.niri_bin:
            return False, "未找到 niri，无法校验配置"
        if not target.exists():
            return False, f"配置文件不存在: {target}"
        ok, out = self._niri(["validate", "-c", str(target)], timeout=15)
        return (True, "配置语法校验通过") if ok else (False, out)

    def reload(self) -> tuple[bool, str]:
        if self.dry_run:
            return True, "[演练模拟] 已请求 niri 热重载"
        ok, out = self._niri(["msg", "action", "load-config-file"])
        return (True, "niri 配置已热重载") if ok else (False, f"niri 热重载失败: {out or '未检测到运行中的 niri'}")

    # ==================== 声明式配置与差异 ====================

    def fragment_path(self, name: str) -> Path:
        if name == "config.kdl":
            return self.niri_dir / "config.kdl"
        if not name.endswith(".kdl") or "/" in name or name.startswith("."):
            raise ValueError(f"无效配置片段名: {name}")
        return self.cfg_dir / name

    def read_fragment(self, name: str) -> str | None:
        path = self.fragment_path(name)
        return path.read_text(encoding="utf-8", errors="ignore") if path.exists() else None

    def desired(self, animation: str | None = None) -> dict[str, str]:
        return self.assets.fragments(animation)

    def diff_fragments(self, animation: str | None = None) -> dict[str, str]:
        """比较项目配置与磁盘，返回 {文件名: missing|changed|same}。"""
        status: dict[str, str] = {}
        for name, content in self.desired(animation).items():
            current = self.read_fragment(name)
            if current is None:
                status[name] = "missing"
            elif current.rstrip("\n") != content.rstrip("\n"):
                status[name] = "changed"
            else:
                status[name] = "same"
        return status

    def _fragment_name(self, path: Path) -> str:
        return "config.kdl" if path == self.niri_dir / "config.kdl" else path.name

    def _validate_stage(self, desired: dict[str, str]) -> None:
        """在当前桌面副本上替换全部目标文件，用 Niri 验证最终组合。"""
        if self.niri_dir.is_symlink() or self.cfg_dir.is_symlink():
            raise ValueError("配置预检拒绝符号链接目录")
        with tempfile.TemporaryDirectory(prefix="nirice-sync-") as temp:
            stage = NiriController(dry_run=False, config_dir=Path(temp), binary=self.niri_bin, assets=self.assets)
            if self.niri_dir.exists():
                shutil.copytree(self.niri_dir, stage.niri_dir, symlinks=True)
            for name, content in desired.items():
                target = stage.fragment_path(name)
                if target.is_symlink() or target.parent.is_symlink():
                    raise ValueError(f"配置预检拒绝符号链接: {target.name}")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content.rstrip() + "\n", encoding="utf-8")
            display = stage.cfg_dir / "display.kdl"
            if not display.exists():
                display.parent.mkdir(parents=True, exist_ok=True)
                display.write_text(self.assets.display_kdl, encoding="utf-8")
            ok, message = stage.validate(stage.niri_dir / "config.kdl")
            if not ok:
                raise ValueError(message)

    def _plan(self, desired: dict[str, str]) -> tuple[list[FragmentResult], dict[Path, str]]:
        results: list[FragmentResult] = []
        changes: dict[Path, str] = {}
        for name, content in desired.items():
            path = self.fragment_path(name)
            current = self.read_fragment(name)
            changed = current is None or current.rstrip("\n") != content.rstrip("\n")
            results.append(FragmentResult(name, path, changed, current is None))
            if changed:
                changes[path] = content.rstrip() + "\n"
        display = self.cfg_dir / "display.kdl"
        if not display.exists():
            results.append(FragmentResult("display.kdl", display, True, True))
            changes[display] = self.assets.display_kdl
        return results, changes

    def _commit(self, changes: dict[Path, str]) -> None:
        """同目录暂存后替换；任一文件失败则恢复已替换文件与新建文件。"""
        staged: list[tuple[Path, Path, bytes | None, int]] = []
        committed: list[tuple[Path, Path, bytes | None, int]] = []
        try:
            for target, content in changes.items():
                if target.is_symlink() or target.parent.is_symlink():
                    raise OSError(f"拒绝写入符号链接: {target}")
                target.parent.mkdir(parents=True, exist_ok=True)
                original = target.read_bytes() if target.exists() else None
                mode = target.stat().st_mode & 0o777 if original is not None else 0o644
                handle, temp_name = tempfile.mkstemp(prefix=".nirice-", dir=target.parent)
                temp = Path(temp_name)
                with os.fdopen(handle, "w", encoding="utf-8") as stream:
                    stream.write(content)
                os.chmod(temp, mode)
                staged.append((target, temp, original, mode))
            for item in staged:
                target, temp, _, _ = item
                os.replace(temp, target)
                committed.append(item)
        except OSError as exc:
            failures: list[str] = []
            for target, _, original, mode in reversed(committed):
                try:
                    if original is None:
                        target.unlink(missing_ok=True)
                    else:
                        handle, restore_name = tempfile.mkstemp(prefix=".nirice-restore-", dir=target.parent)
                        restore = Path(restore_name)
                        with os.fdopen(handle, "wb") as stream:
                            stream.write(original)
                        os.chmod(restore, mode)
                        os.replace(restore, target)
                except OSError as restore_error:
                    failures.append(f"{target.name}: {restore_error}")
            detail = f"；恢复失败: {', '.join(failures)}" if failures else "，已恢复原配置"
            raise OSError(f"同步写入失败{detail}: {exc}") from exc
        finally:
            for _, temp, _, _ in staged:
                temp.unlink(missing_ok=True)

    def sync(self, animation: str | None = None) -> list[FragmentResult]:
        """预检完整配置后覆盖同步；显示器配置只补缺，不覆盖。"""
        desired = self.desired(animation)
        self._validate_stage(desired)
        results, changes = self._plan(desired)
        if self.dry_run:
            return results
        if changes:
            self._commit(changes)
        return results

    def dump_keybinds(self, destination: Path) -> Path:
        """导出完整快捷键片段；目标必须由调用方明确指定。"""
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(self.desired()["keybinds.kdl"], encoding="utf-8")
        return destination
