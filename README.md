# Nirice

**把项目内的桌面设置同步到本机，并把同一组设置迁移到其他机器。** Niri 配置以项目内声明式资源为唯一事实源；桌面上的手动修改会在同步时被覆盖。Noctalia 配色、终端设置和跨机快照各有独立命令。

## 从现有桌面开始

在项目目录下使用 uv 和 Python 3.12+。预检需要安装 Niri，热重载需要运行中的会话。配置面向 Niri 26.12，启动项使用 Noctalia，Mod+T 调用 tern-guard。

```bash
uv sync --locked
uv run nirice niri diff --patch
uv run nirice niri sync --dry-run
uv run nirice niri sync
```

布局采用 12 像素间距，单列居中，多列在溢出时居中；高度档位也提供全高。默认 snappy 动效的开窗和关窗时长分别为 110 和 90 毫秒。

## 修改与同步

主入口在 `src/nirice/resources/niri/base/config.kdl`，输入、布局、规则、快捷键等片段在 `base/cfg/`。动效是 `animations/` 下的独立 KDL，`manifest.toml` 指定默认方案与说明。修改这些资源后运行 `nirice niri sync`；`--animation` 可为本次同步选择其他方案。

`sync` 覆盖主入口及全部受管片段，包括快捷键；它不保留桌面上的手动修改，也不创建版本历史。`display.kdl` 属于当前机器的显示器，只在缺失时创建。Noctalia 生成的配色通过可选 include 加载，不纳入同步文件集。

写入前会把项目文件叠加到临时配置副本，并用 `niri validate` 校验完整组合。提交时先在同目录暂存，再用原子替换更新文件；替换失败会恢复本次已经替换的文件并删除本次新建的文件。进程在执行中途被强制终止时仍可能留下跨文件混合状态，重新运行 `nirice niri sync` 可把桌面恢复到项目配置。

## 📖 常用命令

### 全局状态与诊断
```bash
uv run nirice status          # Niri / Noctalia / 终端状态看板
uv run nirice doctor          # 依赖、字体与 Shell 挂钩诊断
uv run nirice install --all   # 安装全部缺失依赖并配置 Shell 挂钩
uv run nirice install --hooks # 只注入 Starship 提示符挂钩
```

### Niri 合成器
```bash
uv run nirice niri diff                       # 对比项目配置与当前桌面
uv run nirice niri sync                       # 覆盖同步全部受管文件并热重载
uv run nirice niri sync --animation arctic   # 使用指定动效同步
uv run nirice niri animations                 # 列出可用动效方案
uv run nirice niri keybinds --dump ./my.kdl   # 导出项目快捷键配置
uv run nirice niri check                      # niri validate 语法校验
uv run nirice niri outputs                    # 显示器与分辨率
uv run nirice niri workspaces                 # 工作区状态
```

### Noctalia 外壳
```bash
uv run nirice shell status                    # 外壳状态
uv run nirice shell bar position left         # 把状态栏移到左侧（top/bottom/left/right）
uv run nirice shell theme Nord --mode light   # 切换配色与明暗模式
uv run nirice shell templates list            # 列出可用模板与启用状态
uv run nirice shell templates enable          # 自动检测已安装软件并启用模板
uv run nirice shell templates apply           # 按当前主题重新渲染全部模板
```

### 终端
```bash
uv run nirice terminal list                   # 列出内置回退调色板
uv run nirice terminal set-kitty              # 写入 Kitty 美学层（配色由 Noctalia 提供）
uv run nirice terminal set-kitty nord-light --no-noctalia   # 强制使用内置调色板
uv run nirice terminal apply nord-light       # 全终端同步
uv run nirice terminal export-palette dracula # 查看 16 色 ANSI 色卡
```

### 整合式 Rice 方案
```bash
uv run nirice theme list                      # 列出方案
uv run nirice theme apply nord-light          # 一键：外壳主题 + 模板渲染 + Niri 配置同步 + 终端
```

### 快照
```bash
uv run nirice snapshot save --name my-rice
uv run nirice snapshot info snapshots/my-rice.pmz
uv run nirice snapshot load snapshots/my-rice.pmz --install-deps
```

`.pmz` 是 gzip 压缩的 tar，只装受管配置的文本文件。它是会被拷到别的机器、也可能被分享的镜像，因此：

- **打包与还原两侧都过滤**凭据/密钥/历史类文件（`.ssh`、`.gnupg`、`id_*`、`*.pem`、`*.token`、`.netrc`、`.env`、`*history` 等）。
- **还原侧拒绝**绝对路径与含 `..` 的成员，符号链接只允许指向 XDG 根之内 —— 加载别人的快照不会写到 HOME 之外。
- **元数据不记录来源主机名**，只记生成工具与时间。

---

## ⌨️ 默认快捷键设计

以下绑定来自 `src/nirice/resources/niri/base/cfg/keybinds.kdl`，由 `nirice niri sync` 同步到桌面。

| 用途 | 快捷键 | 动作 |
| --- | --- | --- |
| 总览与应急 | `Mod+Slash` | 查看全部快捷键 |
| 总览与应急 | `Mod+Escape` | 应急：恢复快捷键响应 |
| 窗口 | `Mod+Q` | 关闭窗口 |
| 窗口 | `Mod+P` | 浮动 / 平铺切换 |
| 应用 | `Mod+T` | 打开终端 |
| 应用 | `Mod+D` | 打开应用启动器 |
| 应用 | `Mod+B` | 打开浏览器 |
| 应用 | `Mod+E` | 打开文件管理器 |
| 外壳 | `Mod+V` | 剪贴板历史 |
| 外壳 | `Mod+S` | 控制中心 |
| 外壳 | `Mod+I` | 系统设置 |
| 外壳 | `Mod+O` | 电源与会话 |
| 导航 | `Mod+Left` | 聚焦左列 |
| 导航 | `Mod+Right` | 聚焦右列 |
| 导航 | `Mod+Up` | 上一个工作区 |
| 导航 | `Mod+Down` | 下一个工作区 |
| 导航 | `Mod+G` | 聚焦上一个窗口 |
| 导航 | `Mod+K` | 同列上一个窗口 |
| 导航 | `Mod+J` | 同列下一个窗口 |
| 布局 | `Mod+R` | 循环列宽 1/3 → 1/2 → 2/3 → 全宽 |
| 布局 | `Mod+C` | 当前列居中 |
| 布局 | `Mod+Z` | 当前列靠左 |
| 布局 | `Mod+X` | 当前列靠右 |
| 布局 | `Mod+W` | 标签式分组 |
| 总览 | `Mod+Tab` | 工作区总览 |
| 截图 | `Print` | 区域截图 |
| 截图 | `Mod+Shift+S` | 截图并标注 |

键盘上的音量 / 亮度 / 媒体键照常生效，但用 `hotkey-overlay-title=null` 从 `Mod+/` 总览里隐去，因此不出现在上表 —— 硬件功能键不需要提示。

`Mod+Shift+S` 是全表唯一的三键组合：`Mod+S` 已被控制中心占用，截图标注只能靠 Shift 区隔。其余绑定一律 Mod+单键。

### Kitty 快捷键
`Ctrl+Shift+T` 新建 Tab、`Ctrl+Shift+W` 关闭、`Ctrl+Shift+←/→` 切换 Tab、`Ctrl+Shift+Enter` 分屏、`Ctrl+Shift+H/J/K/L` 分屏导航、`Ctrl+Shift+U/O` 实时调透明度、`Ctrl+Shift+Delete` 恢复默认。

---

## 📁 目录结构

```
src/nirice/
├── __main__.py             # python -m nirice 入口
├── cli/                    # 命令行界面（按领域拆分）
│   ├── app.py              #   根 Typer 应用
│   ├── common.py           #   控制台输出与公共选项
│   ├── env.py              #   status / doctor / install
│   ├── niri.py             #   niri 子命令
│   ├── shell.py            #   shell / bar / templates 子命令
│   ├── terminal.py         #   terminal 子命令
│   ├── theme.py            #   theme 子命令
│   ├── snapshot.py         #   snapshot 子命令
├── core/                   # 基础设施
│   ├── paths.py            #   XDG 目录统一解析
│   ├── process.py          #   子进程封装
│   └── toml_edit.py        #   TOML 外科手术式编辑
├── niri/                   # Niri 合成器
│   ├── animations.py       #   动效方案
│   ├── keybinds.py         #   快捷键预设
│   ├── fragments.py        #   其余受管片段
│   ├── catalog.py          #   受管片段聚合清单
│   └── controller.py       #   写入 / 校验 / 热重载 / 实时查询
├── noctalia/               # Noctalia 外壳
│   ├── templates.py        #   面板 ID、模板映射与官方清单路径
│   └── controller.py       #   settings.toml 编辑与模板编排
├── terminal/               # 终端与 Shell
│   ├── palettes.py         #   TerminalPalette 数据结构与色彩工具
│   ├── palettes_light.py   #   浅色调色板
│   ├── palettes_dark.py    #   暗色调色板
│   ├── palettes_extra.py   #   追加调色板
│   ├── catalog.py          #   调色板注册表
│   ├── kitty.py            #   Kitty 美学层与回退配色渲染
│   ├── backends.py         #   Alacritty / Ghostty / Foot / WezTerm / Zellij
│   ├── prompt.py           #   Starship 提示符与 Fastfetch 生成
│   └── controller.py       #   编排与模板委派
├── system/                 # 系统层
│   ├── packages.py         #   声明式依赖清单与探针
│   └── installer.py        #   依赖审计与包安装
├── theme/rice.py           # 整合式 Rice 方案
├── inspector.py            # 桌面状态诊断
├── models.py               # 跨领域数据模型
└── snapshot.py             # 快照打包与还原
```

---

## 🧪 开发

```bash
uv sync                  # 安装依赖（含 dev）
uv run pytest            # 运行测试
uv run ruff check .      # 静态检查
uv run ruff format .     # 代码格式化
```

测试通过 `tests/conftest.py` 的 `xdg` 夹具把 `HOME` 与全部 `XDG_*` 目录重定向到临时路径，
并通过 `binary=""` 注入「未安装 niri/noctalia」的控制器，因此**不会触碰真实桌面配置**。
