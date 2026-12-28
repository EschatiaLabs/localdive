<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../brand/svg/localdive-logo-on-dark.svg">
    <img src="../brand/svg/localdive-logo-on-light.svg" alt="localdive" width="260">
  </picture>
</p>

<h1 align="center">和电脑说话，它来完成任务。</h1>

<p align="center">
  <b>排名第一的完全本地、免费开源 OpenAI Skydive 替代方案。</b><br>
  localdive 借助运行在你自己 Mac、Windows 或 Linux 电脑上的本地模型，为你倾听、回复、指向并点击操作。
</p>

<!-- mcp-name: io.github.EschatiaLabs/localdive -->
<p align="center">
  <a href="https://www.npmjs.com/package/localdive"><img alt="npm 版本" src="https://img.shields.io/npm/v/localdive?style=flat-square&logo=npm&label=npm&color=176B58"></a>
  <a href="../../LICENSE"><img alt="许可证：Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-14231E?style=flat-square"></a>
  <a href="https://github.com/EschatiaLabs/localdive/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/EschatiaLabs/localdive/ci.yml?branch=main&style=flat-square&label=CI"></a>
  <img alt="macOS、Windows 和 Linux" src="https://img.shields.io/badge/macOS%20%7C%20Windows%20%7C%20Linux-14231E?style=flat-square">
  <img alt="Python 3.11、3.12 和 3.13" src="https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-14231E?style=flat-square">
  <a href="https://github.com/EschatiaLabs/localdive"><img alt="GitHub Star 数" src="https://img.shields.io/github/stars/EschatiaLabs/localdive?style=flat-square&logo=github&color=8A6D3B"></a>
  <a href="https://github.com/EschatiaLabs/localdive/discussions"><img alt="社区讨论" src="https://img.shields.io/badge/Discussions-14231E?style=flat-square"></a>
  <a href="https://github.com/EschatiaLabs/localdive/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22good%20first%20issue%22"><img alt="新手友好 Issue" src="https://img.shields.io/github/issues/EschatiaLabs/localdive/good%20first%20issue?style=flat-square&label=good%20first%20issues&color=176B58"></a>
  <a href="https://github.com/EschatiaLabs/localdive/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22help%20wanted%22"><img alt="征集协助 Issue" src="https://img.shields.io/github/issues/EschatiaLabs/localdive/help%20wanted?style=flat-square&label=help%20wanted&color=14231E"></a>
</p>

<p align="center">
  <a href="https://www.tensorblock.co/mcp/servers/github-eschatialabs-localdive-bbfd2cfd"><img src="https://mcp-index.tensorblock.co/v1/servers/github-eschatialabs-localdive-bbfd2cfd/badge.svg" alt="Indexed on TensorBlock MCP Index" height="32"></a>
  <a href="https://origintech.live/products/localdive"><img src="https://origintech.live/badge.svg" alt="Featured on Origin Tech" height="32"></a>
  <a href="https://hol.org/registry/plugins/EschatiaLabs%2Flocaldive"><img src="https://img.shields.io/endpoint?url=https%3A%2F%2Fhol.org%2Fapi%2Fregistry%2Fbadges%2Fplugin%3Fslug%3DEschatiaLabs%252Flocaldive%26metric%3Dlisted&style=flat-square" alt="Listed on HOL Registry" height="32"></a>
</p>

<p align="center">
  <a href="#安装"><img alt="Install" src="https://img.shields.io/badge/Install-176B58?style=for-the-badge&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgd2lkdGg9IjI0IiBoZWlnaHQ9IjI0Ij48ZyBmaWxsPSJub25lIiBzdHJva2U9IiNmZmZmZmYiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIgc3Ryb2tlLXdpZHRoPSIyIj48cGF0aCBkPSJNMTIgMjJWMTIiLz48cGF0aCBkPSJtMTYgMTcgMiAyIDQtNCIvPjxwYXRoIGQ9Ik0yMSAxMS4xMjdWOGEyIDIgMCAwIDAtMS0xLjczbC03LTRhMiAyIDAgMCAwLTIgMGwtNyA0QTIgMiAwIDAgMCAzIDh2OGEyIDIgMCAwIDAgMSAxLjcyOWw3IDRhMiAyIDAgMCAwIDIgLjAwMWwxLjMyLS43NTMiLz48cGF0aCBkPSJNMy4yOSA3IDEyIDEybDguNzEtNSIvPjxwYXRoIGQ9Im03LjUgNC4yNyA4Ljk5NyA1LjE0OCIvPjwvZz48L3N2Zz4%3D&logoColor=white"></a>
  <a href="https://localdive.info/?utm_source=github&utm_medium=readme&utm_campaign=localdive-repo&utm_content=demo-badge-zh-CN#demo-title"><img alt="Demo" src="https://img.shields.io/badge/Demo-176B58?style=for-the-badge&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgd2lkdGg9IjI0IiBoZWlnaHQ9IjI0Ij48cGF0aCBmaWxsPSJub25lIiBzdHJva2U9IiNmZmZmZmYiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIgc3Ryb2tlLXdpZHRoPSIyIiBkPSJNNSA1YTIgMiAwIDAgMSAzLjAwOC0xLjcyOGwxMS45OTcgNi45OThhMiAyIDAgMCAxIC4wMDMgMy40NThsLTEyIDdBMiAyIDAgMCAxIDUgMTl6Ii8%2BPC9zdmc%2B&logoColor=white"></a>
  <a href="#文档"><img alt="Docs" src="https://img.shields.io/badge/Docs-14231E?style=for-the-badge&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgd2lkdGg9IjI0IiBoZWlnaHQ9IjI0Ij48cGF0aCBmaWxsPSJub25lIiBzdHJva2U9IiNmZmZmZmYiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIgc3Ryb2tlLXdpZHRoPSIyIiBkPSJNMTIgNXYxNm04LjAwMS0yQTIgMiAwIDAgMCAyMiAxN1Y1YTIgMiAwIDAgMC0xLjk5OS0yTDE2IDMuMDAyQTUgNSAwIDAgMCAxMiA1YTUgNSAwIDAgMC00LTJINGEyIDIgMCAwIDAtMiAydjEyYTIgMiAwIDAgMCAxLjk5OSAySDhhNSA1IDAgMCAxIDQgMmE1IDUgMCAwIDEgNC0yeiIvPjwvc3ZnPg%3D%3D&logoColor=white"></a>
  <a href="https://localdive.info/?utm_source=github&utm_medium=readme&utm_campaign=localdive-repo&utm_content=website-badge-zh-CN"><img alt="Website" src="https://img.shields.io/badge/Website-14231E?style=for-the-badge&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgd2lkdGg9IjI0IiBoZWlnaHQ9IjI0Ij48ZyBmaWxsPSJub25lIiBzdHJva2U9IiNmZmZmZmYiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIgc3Ryb2tlLXdpZHRoPSIyIj48Y2lyY2xlIGN4PSIxMiIgY3k9IjEyIiByPSIxMCIvPjxwYXRoIGQ9Ik0xMiAyYTE0LjUgMTQuNSAwIDAgMCAwIDIwYTE0LjUgMTQuNSAwIDAgMCAwLTIwTTIgMTJoMjAiLz48L2c%2BPC9zdmc%2B&logoColor=white"></a>
  <a href="https://www.npmjs.com/package/localdive"><img alt="npm" src="https://img.shields.io/badge/npm-14231E?style=for-the-badge&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgd2lkdGg9IjI0IiBoZWlnaHQ9IjI0Ij48ZyBmaWxsPSJub25lIiBzdHJva2U9IiNmZmZmZmYiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIgc3Ryb2tlLXdpZHRoPSIyIj48cGF0aCBkPSJNMTEgMjEuNzNhMiAyIDAgMCAwIDIgMGw3LTRBMiAyIDAgMCAwIDIxIDE2VjhhMiAyIDAgMCAwLTEtMS43M2wtNy00YTIgMiAwIDAgMC0yIDBsLTcgNEEyIDIgMCAwIDAgMyA4djhhMiAyIDAgMCAwIDEgMS43M3oiLz48cGF0aCBkPSJNMTIgMjJWMTIiLz48cG9seWxpbmUgcG9pbnRzPSIzLjI5IDcgMTIgMTIgMjAuNzEgNyIvPjxwYXRoIGQ9Im03LjUgNC4yNyA5IDUuMTUiLz48L2c%2BPC9zdmc%2B&logoColor=white"></a>
  <a href="https://registry.modelcontextprotocol.io/?q=io.github.EschatiaLabs/localdive"><img alt="MCP Registry" src="https://img.shields.io/badge/MCP%20Registry-14231E?style=for-the-badge&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgd2lkdGg9IjI0IiBoZWlnaHQ9IjI0Ij48ZyBmaWxsPSJub25lIiBzdHJva2U9IiNmZmZmZmYiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIgc3Ryb2tlLXdpZHRoPSIyIj48cmVjdCB3aWR0aD0iMjAiIGhlaWdodD0iOCIgeD0iMiIgeT0iMiIgcng9IjIiIHJ5PSIyIi8%2BPHJlY3Qgd2lkdGg9IjIwIiBoZWlnaHQ9IjgiIHg9IjIiIHk9IjE0IiByeD0iMiIgcnk9IjIiLz48cGF0aCBkPSJNNiA2aC4wMU02IDE4aC4wMSIvPjwvZz48L3N2Zz4%3D&logoColor=white"></a>
</p>

<a id="demo"></a>

<p align="center">
  <a href="https://eschatialabs.com/media/localdive-demo-v5-zh.mp4">
    <img src="https://raw.githubusercontent.com/EschatiaLabs/localdive/media/demo/v5/zh-CN.webp" alt="localdive 真实界面演示：打断回复、切换主题、文字输入与麦克风静音" width="1200">
  </a>
</p>
<p align="center"><sub>真实界面，按脚本录制的演示会话。</sub></p>

<div align="center">
<details>
<summary><b>观看 30 秒有声演示</b></summary>

https://github.com/user-attachments/assets/8f8f0891-046a-4b78-98b2-7f86f02ac637

</details>
</div>

只需启动一次即可直接说话。localdive 会常驻后台，在思考、回复和执行任务时持续监听。接入 Claude、Cursor、Codex、Hermes Agent 或其他 MCP 客户端后，这些智能体便能获得本地屏幕、输入与语音工具。

<a id="contributors"></a>
<p align="center">
  <a href="https://github.com/mertkayacs"><img src="https://github.com/mertkayacs.png?size=64" width="48" height="48" alt="mertkayacs"></a>
  <a href="https://github.com/Tretboot"><img src="https://github.com/Tretboot.png?size=64" width="48" height="48" alt="Tretboot"></a>
  <a href="https://github.com/luckey8031"><img src="https://github.com/luckey8031.png?size=64" width="48" height="48" alt="luckey8031"></a>
  <a href="https://github.com/suirindo"><img src="https://github.com/suirindo.png?size=64" width="48" height="48" alt="suirindo"></a>
  <a href="https://github.com/kanalia7355"><img src="https://github.com/kanalia7355.png?size=64" width="48" height="48" alt="kanalia7355"></a>
  <a href="https://github.com/inanitynoupcase"><img src="https://github.com/inanitynoupcase.png?size=64" width="48" height="48" alt="inanitynoupcase"></a>
  <a href="https://github.com/Pybsama"><img src="https://github.com/Pybsama.png?size=64" width="48" height="48" alt="Pybsama"></a>
  <a href="https://github.com/zt90nqm"><img src="https://github.com/zt90nqm.png?size=64" width="48" height="48" alt="zt90nqm"></a>
  <a href="https://github.com/dyagdi"><img src="https://github.com/dyagdi.png?size=64" width="48" height="48" alt="dyagdi"></a>
  <a href="https://github.com/loaff123"><img src="https://github.com/loaff123.png?size=64" width="48" height="48" alt="loaff123"></a>
  <a href="https://github.com/A3GlS"><img src="https://github.com/A3GlS.png?size=64" width="48" height="48" alt="A3GlS"></a>
  <a href="https://github.com/askadityapandey"><img src="https://github.com/askadityapandey.png?size=64" width="48" height="48" alt="askadityapandey"></a>
  <a href="https://github.com/ap0calypse9"><img src="https://github.com/ap0calypse9.png?size=64" width="48" height="48" alt="ap0calypse9"></a>
  <a href="https://github.com/RishiGoswami-code"><img src="https://github.com/RishiGoswami-code.png?size=64" width="48" height="48" alt="RishiGoswami-code"></a>
  <a href="https://github.com/Song-d-s"><img src="https://github.com/Song-d-s.png?size=64" width="48" height="48" alt="Song-d-s"></a>
  <a href="https://github.com/bferanmi806-sketch"><img src="https://github.com/bferanmi806-sketch.png?size=64" width="48" height="48" alt="bferanmi806-sketch"></a>
  <a href="https://github.com/jay23606"><img src="https://github.com/jay23606.png?size=64" width="48" height="48" alt="jay23606"></a>
  <a href="https://github.com/khushiYadav-01"><img src="https://github.com/khushiYadav-01.png?size=64" width="48" height="48" alt="khushiYadav-01"></a>
  <a href="https://github.com/pranaykhodade1922-dot"><img src="https://github.com/pranaykhodade1922-dot.png?size=64" width="48" height="48" alt="pranaykhodade1922-dot"></a>
  <a href="https://github.com/rajvveer"><img src="https://github.com/rajvveer.png?size=64" width="48" height="48" alt="rajvveer"></a>
  <a href="https://github.com/tolgacodes-dev"><img src="https://github.com/tolgacodes-dev.png?size=64" width="48" height="48" alt="tolgacodes-dev"></a>
  <a href="https://github.com/Erfouni"><img src="https://github.com/Erfouni.png?size=64" width="48" height="48" alt="Erfouni"></a>
  <a href="https://github.com/varun29-git"><img src="https://github.com/varun29-git.png?size=64" width="48" height="48" alt="varun29-git"></a>
  <a href="https://github.com/MikhailSagalaev"><img src="https://github.com/MikhailSagalaev.png?size=64" width="48" height="48" alt="MikhailSagalaev"></a>
  <a href="https://github.com/princsh"><img src="https://github.com/princsh.png?size=64" width="48" height="48" alt="princsh"></a>
  <a href="https://github.com/yyh9527J"><img src="https://github.com/yyh9527J.png?size=64" width="48" height="48" alt="yyh9527J"></a>
</p>

<p align="center"><sub>
  <a href="../../README.md">English</a>&nbsp;·&nbsp;
  <a href="README.tr.md">Türkçe</a>&nbsp;·&nbsp;
  <a href="README.de.md">Deutsch</a>&nbsp;·&nbsp;
  <a href="README.es.md">Español</a>&nbsp;·&nbsp;
  <a href="README.fr.md">Français</a>&nbsp;·&nbsp;
  <a href="README.pt-BR.md">Português (Brasil)</a>&nbsp;·&nbsp;
  <a href="README.ar.md">العربية</a>&nbsp;·&nbsp;
  <a href="README.sw.md">Kiswahili</a>&nbsp;·&nbsp;
  <a href="README.hi.md">हिन्दी</a>&nbsp;·&nbsp;
  <a href="README.bn.md">বাংলা</a>&nbsp;·&nbsp;
  <a href="README.zh-CN.md"><strong>简体中文</strong></a>&nbsp;·&nbsp;
  <a href="README.ja.md">日本語</a>&nbsp;·&nbsp;
  <a href="README.ko.md">한국어</a>&nbsp;·&nbsp;
  <a href="README.md"><strong>所有语言</strong></a>
</sub></p>

> **翻译说明：** 本简体中文 README 由社区共同维护与审校。如发现表述不清或不准确之处，欢迎[提交翻译纠错 Issue](https://github.com/EschatiaLabs/localdive/issues/new?template=translation.yml)或发起针对性的 Pull Request。

> 想支持我们？赞助合作请联系：**[founders@eschatialabs.com](mailto:founders@eschatialabs.com?subject=Sponsorship%20inquiry%3A%20localdive)**。我们也接受 GPU 赞助。

<a id="quick-start"></a><a id="install"></a><a id="快速开始"></a>

## 安装

请先安装并启动 [Ollama](https://ollama.com) 0.12.11 或更高版本。默认模型运行在 Ollama 上，决策模型会从中读取首个 token 的 logprobs。然后根据你的系统选择下方命令安装。

**任意操作系统（需 Node.js 18 或更高版本）。** 无需全局安装即可运行一次：

```sh
npx localdive
```

或全局安装，在系统中保留 `localdive` 命令：

```sh
npm install -g localdive
```

**macOS 和 Linux（Homebrew）：**

```sh
brew install eschatialabs/tap/localdive
```

**Windows（Scoop）**，在 PowerShell 中运行：

```powershell
scoop bucket add eschatialabs https://github.com/EschatiaLabs/scoop-bucket
scoop install localdive
```

Homebrew 和 Scoop 会自动为你安装 uv。npm 启动器需要 `PATH` 中已安装 uv 或 pipx；如果两者都缺失，启动器会提示 uv 安装页面链接。

<details>
<summary><strong>pnpm、Bun、uv、pipx 与 Linux 依赖库</strong></summary>

使用 pnpm 临时运行或全局安装：

```sh
pnpm dlx localdive
pnpm add -g localdive
```

使用 Bun：

```sh
bunx localdive
```

使用 uv 从源码安装：

```sh
uv tool install "localdive[all] @ git+https://github.com/EschatiaLabs/localdive"
```

使用 pipx 从源码安装：

```sh
pipx install "localdive[all] @ git+https://github.com/EschatiaLabs/localdive"
```

在 Debian 或 Ubuntu 上，若缺少音频和 Qt 依赖库，请先安装：

```sh
sudo apt install libportaudio2 libegl1 libgl1 libxkbcommon-x11-0 libxcb-cursor0
```

在 Linux 上请使用 X11 会话。当前版本在 Wayland 下的输入控制与屏幕捕获仍存在限制。

</details>

### 首次运行

让 localdive 检测你的硬件、推荐合适的模型配置，并在你确认后自动下载：

```sh
localdive setup
```

启动助手。它会像 Skydive 一样常驻系统托盘或菜单栏，并持续后台监听：

```sh
localdive up
```

接着交给它一个任务：

```sh
localdive do "Open https://github.com/EschatiaLabs/localdive in my browser"
```

如果希望登录后自动就绪，可以在系统托盘或菜单栏中开启“登录时自动启动”，也可以运行：

```sh
localdive autostart enable
```

关闭悬浮栏只会将其隐藏。通过系统托盘或菜单栏图标，你可以随时重新唤出悬浮栏、将麦克风静音、开关语音回复或退出程序。各系统的权限配置、X11 与 Wayland 说明及所有安装方式详见[安装指南](../install.md)。

## 和电脑说话

运行一次 `localdive up` 即可直接说话。localdive 会常驻后台，并在思考、回复和执行任务期间持续监听。你可以随时将其静音。

- **随时待命。** 系统托盘或菜单栏图标让 localdive 始终触手可及。如需登录后自动就绪，可开启“登录时自动启动”。
- **持续监听。** 麦克风开启时，悬浮栏会实时显示你说的话，并将回复呈现在屏幕上。
- **回复显示在屏幕上，语音播放可选。** 你可以直接在悬浮栏阅读回复，也可以打开扬声器逐句收听语音播报。
- **随时打断。** 在 localdive 说话或执行任务时直接开口，它就会立刻停下。说出“stop”即可取消当前任务。
- **随时纠正。** 在任务进行中提出新指令，它会放弃旧任务，并将你的纠正作为新的上下文。
- **也可以文字输入。** 同一个输入框同样支持直接键入请求。

使用扬声器时，localdive 可能会收录到自己的声音，因此佩戴耳机体验最佳。相关设置请参阅[双工会话](../duplex.md)和[语音](../voice.md)文档。

<table>
  <tr>
    <td width="50%"><img src="../assets/overlay/overlay-light-listening@2x.png" alt="浅色模式下的 localdive 监听悬浮栏"></td>
    <td width="50%"><img src="../assets/overlay/overlay-dark-acting@2x.png" alt="深色模式下的 localdive 执行悬浮栏与指针"></td>
  </tr>
  <tr>
    <td align="center"><sub>浅色模式下监听中</sub></td>
    <td align="center"><sub>深色模式下执行中</sub></td>
  </tr>
</table>
<p align="center"><sub>使用内置 FakeSession 渲染。常驻悬浮栏在收到请求时展开，请求间隙自动收起为空闲圆点。</sub></p>

## 功能一览

- **决策循环**通过单次前向推理与概率评估来选择每一步操作。可选的语言模型负责生成回复、待输入文本及语音状态播报。
- **执行模式（Do）**负责实际完成任务，支持点击、输入、滚动、拖动、打开应用及按键操作。
- **指引模式（Show me）**会定位目标控件，在屏幕上画出圆圈或高亮框并说明下一步操作。该模式下绝不会执行点击。
- **语音**支持持续监听，在屏幕上实时显示转写文本与回复内容，并在你需要时为你朗读。
- **MCP** 为其他智能体提供本地屏幕、输入和语音工具。
- **Hermes Agent 插件**可为 Hermes Agent 自动启动同一个 MCP 服务器。

启动常驻悬浮界面、语音输入和全局快捷键：

```sh
localdive up
```

只获取操作指引，不执行自动化点击：

```sh
localdive do "Show me where to change the wallpaper" --show
localdive point "the Save button"
```

将单条请求自动路由至 `act`、`show`、`answer` 或 `ask`：

```sh
localdive run "Show me where to change the wallpaper"
```

请参阅[执行与指引模式](../modes.md)、[语音](../voice.md)和[安全](../safety.md)文档。

## 工作原理

localdive 由四个本地组件构成。每个组件都可独立替换，你也可以只启用其中一部分：

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../assets/readme/how-it-works-dark.png">
    <img src="../assets/readme/how-it-works-light.png" alt="你通过语音或文字发出指令，localdive 读取屏幕内容，决策模型选择操作或向你确认，再由 Deixis 或元素边界框完成指向与点击，随后进入下一轮循环，全流程均在本机运行。" width="680">
  </picture>
</p>

1. **可选语音：** 默认通过 sherpa-onnx 运行，使用 Moonshine 进行语音识别、使用 Kokoro 或 Piper 进行语音合成。VoxCPM 为可选引擎，额外提供声音克隆功能。你也可以改用文字输入。
2. **Deixis（点击与指针定位）：** 识别屏幕画面，精准指向或点击目标控件。
3. **决策模型：** 决定每一步操作。英语可选 Deem-4B，土耳其语可选 Karar-4B，德语可选 Wähler-4B，也可选用原版 Qwen 或其他支持 logprobs 的模型。
4. **可选语言模型：** 负责生成语音或文字回答、待输入文本以及助手回复。

你可以同时启用全部四个组件，将其作为操控电脑的语音助手；也可以只运行点击模块（Deixis 搭配决策模型），通过 CLI、MCP 客户端或 Hermes 调用。

每执行一步操作前，localdive 都会截取屏幕并读取操作系统的无障碍树。决策模型通过单次前向推理为一组带标签的候选操作打分，localdive 则从回复的首个 token 中读取对应概率。当置信度达到或超过 `act_min_confidence` 时，localdive 会在通过安全策略检查后执行操作；低于该阈值时则会向你确认。目标坐标优先取自无障碍元素边界框，必要时由 Deixis 作为视觉定位兜底。每次操作完成后，localdive 会先确认屏幕画面已发生变化，再进入下一轮决策。

旧版基于语言模型工具调用的循环仍可通过 `--planner llm` 使用。详见[模型](../models.md)、[架构](../architecture.md)和[配置](../configuration.md)。

<a id="localdive-and-skydive"></a>

## localdive 与 Skydive 对比

以下对比核对日期为 2026 年 12 月 25 日。localdive 是独立开源项目，与 OpenAI 没有任何隶属关系。参考来源：[官方发布公告](https://openai.com/index/meet-skydive/)、[帮助页面](https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows)及[费率表](https://help.openai.com/en/articles/12642688-chatgpt-rate-card-for-plus-pro-and-business)。

| | localdive | OpenAI Skydive |
|---|---|---|
| 平台 | Windows、macOS、Linux | macOS（2026 年 12 月 14 日起）和 Windows（2026 年 12 月 18 日起）；无 Linux 客户端 |
| 获取方式 | 免费，Apache-2.0，无地区限制 | 欧洲经济区（EEA）、英国和瑞士以外地区的 Pro 100、Pro 200 和 Pro 500 方案；Business Premium 席位 |
| 模型 | 本地决策模型选择操作；语言模型与视觉定位模型负责文本生成与目标定位 | 云端 GPT-6.1 Terra |
| 全部额度用于 Skydive 时的每周可用时长 | 仅受本机硬件限制 | Pro 100：5 小时；Pro 200：10 小时；Pro 500：Default 模式下 25 小时，Fastest 模式下 2.7 小时；Business Premium：5 小时 |
| 超出额度后的点数计费 | 无 | Default 模式每分钟 50 点，Fastest 模式每分钟 500 点，按秒计费 |
| 屏幕与音频 | 使用本地端点时全部留在你的设备上 | 整个桌面的实时视频流与你的语音都会传输至 OpenAI |
| 回复方式 | 悬浮界面显示文字，并支持可选本地语音播报 | 屏幕文字显示 |
| 开源协议 | Apache-2.0 | 未公开源代码 |
| MCP | 本地 MCP 服务器，并提供 Hermes Agent 插件 | 未列出 MCP 接口 |

两款产品做出了不同的取舍。其他本地与托管替代方案请参阅[附有来源的详细对比](../comparison.md)。

## 模型

`tiny`、`balanced` 和 `max` 配置均直接复用主模型作为决策模型。`hermes` 配置需要额外下载 `qwen3.5:4b` 用于决策。下表列出 `src/localdive/models.toml` 中内置的实际标签。

| 配置 | 硬件参考 | 主模型 | 默认决策模型 | 视觉模型 |
|---|---|---|---|---|
| `tiny` | CPU，8 GB RAM | `qwen3.5:2b` | `qwen3.5:2b` | `mertkayacs/deixis-0.8b:q4_k_m` |
| `balanced` | 16 GB RAM | `qwen3.5:4b` | `qwen3.5:4b` | `mertkayacs/deixis-4b:q4_k_m` |
| `max` | 24 GB 显存 GPU 或 32 GB 内存 Apple Silicon | `qwen3.5:27b` | `qwen3.5:27b` | `mertkayacs/deixis-4b:q4_k_m` |
| `hermes` | 16 GB RAM | `hermes3:8b` | `qwen3.5:4b` | `mertkayacs/deixis-4b:q4_k_m` |
| `lmstudio-tiny` | 8 GB RAM，LM Studio | `qwen/qwen3.5-2b` | `qwen/qwen3.5-2b` | `mertkayaai/deixis-0.8b` |
| `lmstudio-balanced` | 16 GB RAM，LM Studio | `qwen/qwen3.5-4b` | `qwen/qwen3.5-4b` | `mertkayaai/deixis-4b` |
| `lmstudio-max` | 24 GB 显存 GPU 或 32 GB 内存 Apple Silicon，LM Studio | `qwen/qwen3.5-27b` | `qwen/qwen3.5-27b` | `mertkayaai/deixis-4b` |
| `mlx-tiny` | 8 GB 内存 Apple Silicon，mlx-vlm | `mlx-community/Qwen3.5-2B-MLX-4bit` | `mlx-community/Qwen3.5-2B-MLX-4bit` | `mlx-community/Holo-3.1-0.8B-4bit` |
| `mlx-balanced` | 16 GB 内存 Apple Silicon，mlx-vlm | `mlx-community/Qwen3.5-4B-MLX-4bit` | `mlx-community/Qwen3.5-4B-MLX-4bit` | `mlx-community/Holo-3.1-4B-4bit` |
| `mlx-max` | 32 GB 内存 Apple Silicon，mlx-vlm | `mlx-community/Qwen3.5-27B-4bit` | `mlx-community/Qwen3.5-27B-4bit` | `mlx-community/Holo-3.1-4B-4bit` |

`models pull` 无法为 LM Studio 或 mlx-vlm 自动下载模型：请先在对应运行时中加载模型，随后再运行该命令保存配置。详见[模型指南](../models.md#hardware-profiles)。

```sh
localdive models list
localdive models pull balanced
```

适用于 8 GB、16 GB 和 24 GB 设备的更多开源模型均列于[模型指南](../models.md#recommended-models-by-ram)，包含拉取标签、许可证及实测结果。[模型对比页面](https://localdive.info/models/)还汇总了 8 GB 与 16 GB 设备的模型对比。

你也可以将主模型和视觉模型指向任意 OpenAI 兼容服务器。自定义的决策端点必须返回首个 token 的 logprobs。端点、决策模型和适配器配置详见[模型](../models.md)与[配置](../configuration.md)。

<a id="use-it-from-your-agent"></a>

## 在你的 AI 智能体中使用

localdive 是一个提供屏幕、输入与语音工具的本地 MCP 服务器，可供 Claude、Cursor、Codex、Hermes Agent 及其他 MCP 客户端调用。若本机已安装 localdive，服务器启动命令为 `localdive mcp`；如未安装，可直接用 uvx 从仓库启动：

```sh
uvx --from "localdive @ git+https://github.com/EschatiaLabs/localdive" localdive mcp
```

<details>
<summary><strong>Hermes Agent</strong></summary>

将以下配置合并到 `~/.hermes/config.yaml`：

```yaml
mcp_servers:
  localdive:
    command: "uvx"
    args: ["--from", "localdive @ git+https://github.com/EschatiaLabs/localdive", "localdive", "mcp"]
```

或者从本仓库的本地克隆中安装插件：

```sh
cp -r integrations/hermes ~/.hermes/plugins/localdive
hermes plugins enable localdive
```

详见 [Hermes 指南](../hermes.md)。

</details>

<details>
<summary><strong>Claude Desktop</strong></summary>

将以下配置合并到 `claude_desktop_config.json`，然后重启 Claude Desktop：

```json
{
  "mcpServers": {
    "localdive": {
      "command": "uvx",
      "args": ["--from", "localdive @ git+https://github.com/EschatiaLabs/localdive", "localdive", "mcp"]
    }
  }
}
```

</details>

<details>
<summary><strong>Cursor</strong></summary>

将以下配置合并到项目目录的 `.cursor/mcp.json`，或合并到 `~/.cursor/mcp.json` 以在所有项目中生效：

```json
{
  "mcpServers": {
    "localdive": {
      "type": "stdio",
      "command": "uvx",
      "args": ["--from", "localdive @ git+https://github.com/EschatiaLabs/localdive", "localdive", "mcp"]
    }
  }
}
```

</details>

<details>
<summary><strong>Codex</strong></summary>

将以下配置合并到 `~/.codex/config.toml`：

```toml
[mcp_servers.localdive]
command = "uvx"
args = ["--from", "localdive @ git+https://github.com/EschatiaLabs/localdive", "localdive", "mcp"]
```

</details>

<details>
<summary><strong>OpenCode</strong></summary>

将以下配置合并到 `opencode.jsonc`：

```json
{
  "mcp": {
    "servers": {
      "localdive": {
        "type": "local",
        "command": ["uvx", "--from", "localdive @ git+https://github.com/EschatiaLabs/localdive", "localdive", "mcp"]
      }
    }
  }
}
```

</details>

其他客户端与模型提供商预设见 [docs/integrations](../integrations/README.md)，也可阅读 [MCP 指南](../mcp.md)。

## 安全

- 屏幕上的文字被视为不可信数据，无法授权发起新任务。
- 高风险操作需要人工确认，除非你显式传入 `--yolo` 或 `--allow-risky`。
- `--dry-run` 仅展示计划执行的操作，不会发送任何鼠标或键盘输入。
- 连按两次 Escape、点击“停止”按钮或按 Ctrl+C 均可立即中止当前任务。
- 所有操作都会以 JSONL 格式记录在你的本机上。

## 隐私

无遥测，无需账号。使用本地端点时，截图、音频和模型提示词均保留在你的电脑上。麦克风音频由本地语音模型在本机完成处理。仅在安装程序和首次下载模型时需要联网。若改用远程模型端点，数据边界将随之改变，详见[配置](../configuration.md)。MCP 客户端会接收工具返回的结果，因此托管型智能体对截图和转写文本有其自身的数据流向。

## 文档

- [安装](../install.md)
- [模型](../models.md)
- [语音](../voice.md)
- [双工会话](../duplex.md)
- [执行与指引模式](../modes.md)
- [配置](../configuration.md)
- [桌面基准测试](../benchmark.md)：在真实应用中完成完整任务
- [视觉定位基准测试](../grounding-benchmark.md)：衡量模型在截图中准确定位目标位置的能力
- [Windows 实测报告](../windows-field-reports.md)
- [MCP](../mcp.md) 与 [Hermes Agent](../hermes.md)
- [安全](../safety.md)
- [故障排除](../troubleshooting.md)
- [对比](../comparison.md)
- [架构](../architecture.md)
- [FAQ](../faq.md)
- [README 翻译](README.md)

## 路线图

计划中的功能与当前平台限制请参阅 [ROADMAP.md](../../ROADMAP.md)。

## 参与贡献

localdive 欢迎新贡献者加入，无论是一行小修复还是全新的平台后端，各种规模的 Pull Request 我们都乐于接纳。目前在 Python、桌面自动化、语音与视觉模型等方向都有开放任务。

- [新手友好 Issue（Good first issues）](https://github.com/EschatiaLabs/localdive/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22good%20first%20issue%22)范围紧凑，适合一次专注完成，并列明了涉及的文件与验收检查。
- [征集协助 Issue（Help wanted）](https://github.com/EschatiaLabs/localdive/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22help%20wanted%22)规模更大，涵盖新功能、平台后端与各类集成。
- 在 Issue 下方评论 `/claim`，机器人会自动将其分配给你。

环境搭建请参阅 [CONTRIBUTING.md](../../CONTRIBUTING.md)，也可以在 [GitHub Discussions](https://github.com/EschatiaLabs/localdive/discussions) 中提问。同样欢迎分享配置问题、硬件实测结果以及文档改进。

## 常见问题

### 有免费的 Skydive 替代方案吗？

localdive 免费且采用 Apache-2.0 许可证。它在你的本机硬件上运行模型，无需订阅或注册账号。你的硬件成本、电费以及各模型自身的许可条款仍需自行承担与遵守。

### 支持 Windows 吗？

支持。普通的 Windows 应用均可正常操控。如果要控制以管理员权限运行的应用，localdive 也必须在管理员权限窗口中运行。[安装指南](../install.md)详细说明了这一权限边界。

### 它会一直保持监听吗？

localdive 只需启动一次即可常驻后台。在开启语音且未静音的状态下，麦克风会保持打开，无需快捷键即可直接说话。你可以随时通过系统托盘或静音快捷键将其静音，也可以切换为按键说话，或彻底关闭监听。使用本地端点时，音频完全由本地语音模型处理，绝不会离开你的电脑。

### 它需要哪些模型？

内置配置通过 Ollama 运行：使用 Qwen 或 Hermes 处理文本，使用 Qwen 负责决策，使用 Deixis 进行视觉定位。语音功能使用 sherpa-onnx 模型。你也可以配置其他通过 OpenAI 兼容端点提供的模型。

### 会有数据离开我的电脑吗？

使用本地端点时，屏幕图像、音频和提示词都会留在你的电脑上。localdive 不含任何遥测，也无需注册账号。仅安装程序和首次下载模型时需要联网。localdive 打开的第三方应用会保持各自原有的网络行为。MCP 客户端会接收工具返回的结果，托管型客户端可能会将这些结果转发给其服务商。

### Claude 或 Hermes 可以使用它吗？

可以。Claude Desktop、Claude Code 和 Hermes Agent 均可通过 MCP 接入。Hermes Agent 还提供专用插件，可为你自动启动 localdive MCP 服务器。请参阅 [MCP](../mcp.md) 和 [Hermes](../hermes.md)。

### 它与 Clicky 有什么区别？

开源的 Clicky 仓库是一个 macOS 桌面助手与教学工具，其文档记载的流程依赖外部服务。localdive 则在本地运行模型流程，支持 Windows、macOS 和 Linux，提供“执行”与“指引”两种模式，并开放 MCP 与 Hermes 工具。以上对比针对的是开源 Clicky 仓库，而非独立的 HeyClicky 服务。

### Linux 支持 Wayland 吗？

X11 已获得完整支持。在 Wayland 环境下，请使用 X11 会话或 XWayland，并运行 `localdive doctor` 进行检查。原生 portal 和 ydotool 后端已列入[路线图](../../ROADMAP.md)。

## Star 历史

[![Star 历史图表](https://api.star-history.com/svg?repos=EschatiaLabs/localdive&type=Date)](https://star-history.com/#EschatiaLabs/localdive&Date)

如果 localdive 对你有帮助，欢迎给仓库点个 Star，方便日后查找，也能帮助更多人发现它。

## 构建基础

localdive 使用 [mss](https://github.com/BoboTiG/python-mss)、[pynput](https://github.com/moses-palmer/pynput)、[Pillow](https://python-pillow.org/)、[httpx](https://www.python-httpx.org/)、[Typer](https://typer.tiangolo.com/)、[platformdirs](https://platformdirs.readthedocs.io/)、[MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)、[NumPy](https://numpy.org/)、[sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)、[sounddevice](https://python-sounddevice.readthedocs.io/)、[PySide6](https://www.qt.io/qt-for-python)、[pyobjc](https://pyobjc.readthedocs.io/)、[UI Automation for Windows](https://github.com/yinkaisheng/Python-UIAutomation-for-Windows)、[Ollama](https://ollama.com/) 和 [uv](https://docs.astral.sh/uv/)。

## 许可证

Apache-2.0。模型权重与语音资源各自遵循其独立许可证，具体协议与来源均列于模型注册表中。

由 [Eschatia Labs](https://eschatialabs.com) 开发。

---

<sub>喜欢这个项目？[成为赞助商](mailto:founders@eschatialabs.com?subject=Sponsorship%20inquiry%3A%20localdive)，让你的公司或产品展示在这里。</sub>
