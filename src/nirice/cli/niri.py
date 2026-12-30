"""Niri 合成器配置同步命令。"""

from __future__ import annotations

from difflib import unified_diff
from pathlib import Path

import typer
from rich.table import Table

from nirice.cli.common import console
from nirice.niri import NiriController

app = typer.Typer(help="把项目内 Niri 配置同步到桌面：校验、覆盖、热重载和实时查询。")


def _keybind_rows(text: str) -> list[tuple[str, str]]:
    body = text.split("binds {", 1)[1].rsplit("}", 1)[0]
    rows: list[tuple[str, str]] = []
    for raw in body.splitlines():
        line = raw.strip()
        if not line or line.startswith("//") or "{" not in line:
            continue
        head = line.split("{", 1)[0]
        if "hotkey-overlay-title=null" in head:
            continue
        combo = head.split()[0]
        marker = 'hotkey-overlay-title="'
        title = head.split(marker, 1)[1].split('"', 1)[0] if marker in head else ""
        rows.append((" + ".join(combo.split("+")), title))
    return rows


def _validate_and_reload(ctl: NiriController) -> None:
    ok, message = ctl.validate()
    if not ok:
        console.print(f"配置校验失败，未热重载：{message}", markup=False)
        raise typer.Exit(code=1)
    console.print(message)
    reload_ok, reload_msg = ctl.reload()
    console.print(reload_msg)
    if not reload_ok:
        raise typer.Exit(1)


@app.command("sync")
def niri_sync(
    animation: str | None = typer.Option(None, "--animation", "-a", help="选择动效方案，缺省使用项目默认方案"),
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="完成预检但不写文件"),
) -> None:
    """用项目内完整配置覆盖桌面，保留显示器和 Noctalia 生成文件。"""
    ctl = NiriController(dry_run=dry_run)
    try:
        results = ctl.sync(animation)
    except (ValueError, OSError) as exc:
        typer.echo(f"同步失败: {exc}", err=True)
        raise typer.Exit(1) from exc
    for result in results:
        state = result.describe()
        if dry_run and result.changed:
            state = "将创建" if result.created else "将更新"
        typer.echo(f"{result.name}  {state}")
    if dry_run:
        typer.echo("演练模拟校验通过，未写入目标目录。")
        return
    if any(r.changed for r in results):
        _validate_and_reload(ctl)
    else:
        typer.echo("桌面配置已与项目一致，无需热重载。")


@app.command("check")
def niri_check() -> None:
    """校验当前 Niri 配置。"""
    ok, message = NiriController().validate()
    console.print(message, markup=False)
    if not ok:
        raise typer.Exit(code=1)


@app.command("reload")
def niri_reload() -> None:
    """热重载当前 Niri 配置。"""
    ok, message = NiriController().reload()
    console.print(message, markup=False)
    if not ok:
        raise typer.Exit(code=1)


@app.command("diff")
def niri_diff(
    patch: bool = typer.Option(False, "--patch", help="输出本地配置到项目配置的逐行差异"),
    animation: str | None = typer.Option(None, "--animation", "-a"),
) -> None:
    """查看项目和当前桌面的配置差异。"""
    ctl = NiriController()
    try:
        desired = ctl.desired(animation)
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    if patch:
        for name, target in desired.items():
            current = ctl.read_fragment(name) or ""
            for line in unified_diff(
                current.splitlines(), target.splitlines(), f"local/{name}", f"project/{name}", lineterm=""
            ):
                typer.echo(line)
        return
    labels = {"same": "一致", "changed": "桌面已修改", "missing": "缺失"}
    table = Table(title="Niri 配置同步差异", header_style="bold blue")
    table.add_column("片段", style="bold white", width=20)
    table.add_column("状态", width=20)
    table.add_column("路径", style="dim")
    for name, state in ctl.diff_fragments(animation).items():
        table.add_row(name, labels[state], str(ctl.fragment_path(name)))
    console.print(table)


@app.command("keybinds")
def niri_keybinds(
    dump: Path | None = typer.Option(None, "--dump", "-o", help="把项目快捷键配置导出到指定路径"),
) -> None:
    """查看项目内的 Niri 快捷键配置。"""
    ctl = NiriController()
    content = ctl.desired()["keybinds.kdl"]
    if dump:
        dest = ctl.dump_keybinds(dump)
        console.print(f"已导出到 {dest}", markup=False)
        return
    table = Table(title="Niri 快捷键", header_style="bold blue")
    table.add_column("快捷键", style="bold yellow", width=26)
    table.add_column("动作", style="white")
    for key, action in _keybind_rows(content):
        table.add_row(key, action)
    console.print(table)


@app.command("animations")
def niri_animations() -> None:
    """列出项目内可同步的动效方案。"""
    ctl = NiriController()
    table = Table(title="Niri 动效方案", header_style="bold blue")
    table.add_column("名称", style="bold yellow", width=12)
    table.add_column("说明", style="white")
    for key, preset in ctl.assets.animations.items():
        table.add_row(key, preset.description)
    console.print(table)


@app.command("outputs")
def niri_outputs() -> None:
    """列出当前显示器与分辨率。"""
    ctl = NiriController()
    outputs = ctl.get_outputs()
    if not outputs:
        console.print("未检测到运行中的 Niri 实例。")
        return
    table = Table(title="Niri 显示器输出", header_style="bold blue")
    table.add_column("名称", style="bold yellow")
    table.add_column("型号", style="dim")
    table.add_column("当前分辨率")
    table.add_column("缩放 / 变换")
    for name, info in outputs.items():
        logical = info.get("logical") or {}
        modes = info.get("modes") or []
        index = info.get("current_mode")
        mode = ""
        if modes and isinstance(index, int) and 0 <= index < len(modes):
            entry = modes[index]
            mode = f"{entry.get('width')}x{entry.get('height')}@{entry.get('refresh_rate', 0) / 1000:.3f}"
        table.add_row(
            name,
            f"{info.get('make', '')} {info.get('model', '')}".strip() or "-",
            mode or "-",
            f"{logical.get('scale', '-')} / {logical.get('transform', '-')}",
        )
    console.print(table)


@app.command("workspaces")
def niri_workspaces() -> None:
    """列出当前工作区状态。"""
    workspaces = NiriController().get_workspaces()
    if not workspaces:
        console.print("未检测到运行中的 Niri 实例。")
        return
    table = Table(title="Niri 工作区", header_style="bold blue")
    table.add_column("ID", style="dim", width=6)
    table.add_column("序号", width=6)
    table.add_column("名称", style="bold white")
    table.add_column("显示器", style="dim")
    table.add_column("聚焦", width=6)
    for ws in workspaces:
        table.add_row(
            str(ws.get("id", "-")),
            str(ws.get("idx", "-")),
            ws.get("name") or f"#{ws.get('idx', '-')}",
            ws.get("output", "-"),
            "●" if ws.get("is_focused") else "",
        )
    console.print(table)
