# LotionWenKai

一款开源中英文编程字体，将 **Lotion** 的西文、**霞鹜文楷（LXGW WenKai）** 的中文与 **Nerd Fonts** 图标合并为单个 TrueType（`.ttf`）文件，开箱即用，无需额外配置字体回退。

![Lotion WenKai Mono Regular 在 Ghostty 中的预览，展示字母、数字、符号、编程连字、Unicode 框线、Nerd Fonts 图标与中英文混排对齐](assets/terminal-preview.png)

## 核心特性

- 保留 Lotion 的西文字形、TrueType hinting 与编程连字，新增宽度为 3 格的 `==>` 连字。
- 补齐 Unicode 框线和方块字符，按终端行高缩放 Powerline 分隔符。
- `Mono` 版中西文、图标与框线占 1 格，汉字与全角中文标点占 2 格，保证终端表格与 TUI 边框严格对齐。

## 下载与版本选择

前往本仓库的 **Releases** 页面下载字体包（含全部 6 个 `.ttf` 文件及许可证），安装后在终端或编辑器中将字体设置为 `Lotion WenKai Mono` 或 `Lotion WenKai` 即可。

- **终端、代码编辑器与 TUI**：推荐 `Lotion WenKai Mono`（汉字与西文严格 2:1 等宽对齐）。
- **文档阅读与非等宽排版**：可选 `Lotion WenKai`（保留文楷原始字宽）。

所有版本均共用 Lotion Regular 的西文字形（仅正体，不含斜体），`Light`、`Regular`、`Medium` 仅区分中文字重：

| 系列 | 字体家族名 | 中文字宽 | 包含文件（Light / Regular / Medium） |
| --- | --- | --- | --- |
| **Mono 等宽版** | `Lotion WenKai Mono` | 严格 2 格宽 | `LotionWenKaiMono-Light.ttf`<br>`LotionWenKaiMono-Regular.ttf`<br>`LotionWenKaiMono-Medium.ttf` |
| **标准原宽版** | `Lotion WenKai` | 保留文楷原宽 | `LotionWenKai-Light.ttf`<br>`LotionWenKai-Regular.ttf`<br>`LotionWenKai-Medium.ttf` |

## 从源码构建

构建脚本 [scripts/merge_fonts.py](scripts/merge_fonts.py) 依赖 Python 3.11+ 和 `fonttools==4.39.3`（已内嵌依赖声明，推荐使用 [uv](https://docs.astral.sh/uv/) 运行）：

```bash
# 1. 下载并校验上游源文件到 cache/
uv run scripts/merge_fonts.py update

# 2. 离线合成单个或全部变体到 dist/（默认生成 Mono Regular）
uv run scripts/merge_fonts.py build --variant all --weight all

# 3. 离线合成并打包全部 6 个字体与完整许可证到 dist/
uv run scripts/merge_fonts.py package
```

## 许可证

| 内容 | 许可证 |
| --- | --- |
| 本仓库原创构建脚本与文档 | [MIT](LICENSE) |
| LotionWenKai 合成字体 | [SIL Open Font License 1.1](licenses/OFL.txt) |
| Nerd Fonts 图标 | [各图标集的上游许可与署名](licenses/THIRD-PARTY-NOTICES.txt) |

## 致谢

感谢以下上游项目的作者与贡献者：

- [Lotion](https://gitlab.com/nefertiti/lotion-dist)
- [霞鹜文楷（LXGW WenKai）](https://github.com/lxgw/LxgwWenKai)
- [Nerd Fonts](https://github.com/ryanoasis/nerd-fonts)
