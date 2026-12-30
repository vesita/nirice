"""Niri 声明式配置资源：加载包内 KDL 与动效清单。"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from functools import cached_property
from importlib.resources import files
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class AnimationPreset:
    """一个独立的动效配置片段。"""

    description: str
    content: str


class NiriAssets:
    """从只读资源目录读取完整配置与可选动效，缺失或损坏时直接报错。"""

    def __init__(self, root: Path | None = None) -> None:
        self.root = root or files("nirice").joinpath("resources").joinpath("niri")

    def _text(self, relative: str) -> str:
        return self.root.joinpath(*relative.split("/")).read_text(encoding="utf-8")

    @cached_property
    def manifest(self) -> dict[str, Any]:
        try:
            data = tomllib.loads(self._text("manifest.toml"))
        except (OSError, tomllib.TOMLDecodeError) as exc:
            raise ValueError(f"Niri 配置清单无效: {exc}") from exc
        if not isinstance(data, dict) or not isinstance(data.get("default_animation"), str):
            raise ValueError("Niri 配置清单缺少默认动效")
        animations = data.get("animations")
        if not isinstance(animations, dict) or data["default_animation"] not in animations:
            raise ValueError("Niri 默认动效不在可用方案中")
        return data

    @cached_property
    def animations(self) -> dict[str, AnimationPreset]:
        result: dict[str, AnimationPreset] = {}
        for key, entry in self.manifest["animations"].items():
            if not re.fullmatch(r"[a-z0-9-]+", key) or not isinstance(entry, dict):
                raise ValueError(f"无效动效方案: {key}")
            description = entry.get("description")
            if not isinstance(description, str):
                raise ValueError(f"动效方案缺少说明: {key}")
            content = self._text(f"animations/{key}.kdl").rstrip() + "\n"
            result[key] = AnimationPreset(description, content)
        return result

    def fragments(self, animation: str | None = None) -> dict[str, str]:
        """返回待同步的完整文件集：主入口、全部受管片段和选定动效。"""
        selected = animation or str(self.manifest["default_animation"])
        if selected not in self.animations:
            raise ValueError(f"未知动效方案 {selected}；可用: {', '.join(self.animations)}")
        base = self.root.joinpath("base")
        names = sorted(path.name for path in base.joinpath("cfg").iterdir() if path.name.endswith(".kdl"))
        if not names:
            raise ValueError("Niri 配置资源缺少基础片段")
        result = {"config.kdl": self._text("base/config.kdl")}
        result.update({name: self._text(f"base/cfg/{name}") for name in names})
        result["animation.kdl"] = self.animations[selected].content
        return result

    @property
    def display_kdl(self) -> str:
        return self._text("templates/display.kdl")


def load_assets() -> NiriAssets:
    """创建资源读取器；每次调用都从当前包读取。"""
    return NiriAssets()
