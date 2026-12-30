"""Niri 合成器支持：配置片段、快捷键、动效方案与控制器。"""

from nirice.niri.assets import AnimationPreset, NiriAssets, load_assets
from nirice.niri.controller import FragmentResult, NiriController

__all__ = [
    "NiriController",
    "FragmentResult",
    "AnimationPreset",
    "NiriAssets",
    "load_assets",
]
