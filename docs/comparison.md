# localdive and other computer-use tools

This comparison was checked on December 25, 2026. Products and licenses change, so follow the linked sources when making a decision. localdive is independent and has no affiliation with OpenAI or the other projects listed here. The Skydive section and the Skydive-style projects were read on December 25, 2026. The rows for Clicky, Agent S, Browser Use, Windows-MCP and Self-Operating Computer were last checked on December 14, 2026.

## OpenAI Skydive

| | localdive | OpenAI Skydive |
|---|---|---|
| Launch | Windows, macOS and Linux | macOS on December 14, 2026; Windows added on December 18, 2026 ([announcement](https://openai.com/index/meet-skydive/)) |
| Linux | Supported on X11 | No Linux client is listed ([help page](https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows)) |
| Access | Free, Apache-2.0, no region lock | Pro 100, Pro 200 and Pro 500 plans outside the EEA, UK and Switzerland; Business Premium seats where ChatGPT Business is available ([help page](https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows)) |
| Model | A local decision model picks actions; language and grounding models handle words and targets | GPT-6.1 Terra in the cloud ([announcement](https://openai.com/index/meet-skydive/)) |
| Weekly hours if all usage goes to Skydive | Limited by your hardware | Pro 100: 5 h. Pro 200: 10 h. Pro 500 on Default: 25 h. Pro 500 on Fastest: 2.7 h. Business Premium: 5 h ([announcement](https://openai.com/index/meet-skydive/)) |
| Credits after the allowance | None | 50 credits per minute on Default and 500 per minute on Fastest, billed by the second ([help page](https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows), [rate card](https://help.openai.com/en/articles/12642688-chatgpt-rate-card-for-plus-pro-and-business)) |
| Data path | Local screen and audio processing with local endpoints | A live video feed of the entire desktop and your voice stream to OpenAI; OpenAI states it does not store the images, video or audio ([announcement](https://openai.com/index/meet-skydive/)) |
| Replies | Text on the overlay, with optional local speech | Text on screen; no spoken replies are documented ([announcement](https://openai.com/index/meet-skydive/), [help page](https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows)) |
| Per-app exclusion | No per-app exclusion setting | None is documented; the announcement describes a feed of the entire desktop |
| Source | Apache-2.0 | No source release is listed |
| Agent integration | MCP server and Hermes Agent plugin | No MCP interface is listed |
| Interaction | Do, Show me, text and local voice | Screen control by voice or typing; the stop controls are an on-screen button and Escape twice |

Choose Skydive when you have an eligible account and want OpenAI's managed Mac or Windows app. Choose localdive when local execution, Linux support, an open license or agent integration matter more. No speed or task-quality comparison is made, because localdive has no matched test against Skydive yet.

Sources: [OpenAI's Skydive announcement](https://openai.com/index/meet-skydive/), [Using Skydive on Mac and Windows](https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows) and [the ChatGPT rate card](https://help.openai.com/en/articles/12642688-chatgpt-rate-card-for-plus-pro-and-business). The rows marked "None is listed" or "No ... is listed" describe what those pages do not mention.

## Open Skydive-style projects

These projects target the same job as Skydive. Licenses and star counts were read from the GitHub API (`https://api.github.com/repos/OWNER/REPO`) on December 25, 2026. None of them was installed or run for this page, so the descriptions come from each repository's own text.

| Project | License | Stars | What it does |
|---|---|---|---|
| [Freefall](https://github.com/walidboulanouar/freefall) | MIT | 43,072 | Voice and screen agent for Mac, with Windows and Linux in preview; works with hosted models or a model on your own machine |
| [Opensky](https://github.com/saadkamal/opensky) | MIT | 8,272 | Desktop agent for macOS, Windows and Linux controlled by voice or text; signs in with ChatGPT, uses your own API key, or runs locally |
| [DeskDive](https://github.com/lymvista/DeskDive) | Apache-2.0 | 6,208 | Native Rust binary that gives any AI model or coding agent screen observation and pointer and keyboard control on Linux, macOS and Windows |
| [Dive Makeup](https://github.com/web-casa/divemakeup) | Apache-2.0 | 1,446 | Go desktop tutor and computer-use companion for macOS, Windows and Linux |
| [Cua](https://github.com/trycua/cua) | MIT, with exceptions | 37,058 | Computer-use drivers, sandboxes and benchmarks. The README lists Cua Driver Bench under FSL-1.1-MIT and the optional `cua-som` package under AGPL-3.0-or-later |
| [FlashCUA](https://github.com/Pranjal2041/FlashCUA) | Apache-2.0 | 349 | Research project from Carnegie Mellon for real-time computer use with open vision-language models |
| [MiniSkydive](https://github.com/MiG-NJU/MiniSkydive) | Apache-2.0 | 1,299 | Skydive-style desktop agent for macOS, Windows, Linux and Android; macOS has the complete experience and the other systems are previews |

Two curated lists include localdive. [awesome-skydive-alternatives](https://github.com/manuelpaulo/awesome-skydive-alternatives) names it as its "Fully local / privacy" pick, and [awesome-skydive-agents](https://github.com/RealtimeAgents/awesome-skydive-agents) lists it with "Local only (Ollama)". Both were opened on December 25, 2026.

UI-TARS Desktop and Bytebot are archived on GitHub as of December 25, 2026 and are no longer listed on this page.

## Other open source and self-hosted alternatives

A local executor can still call a cloud model. An MCP client also has a different role from an MCP server. The table separates those boundaries.

| Project | Platform and scope | Local model path | Integration and main distinction |
|---|---|---|---|
| [Clicky](https://github.com/farzaa/clicky) | MIT; macOS 14.2+; screenshot-grounded companion and tutor | Documented pipeline uses Claude, AssemblyAI and ElevenLabs through a Cloudflare Worker | Voice guidance. Its repo is distinct from the current HeyClicky service |
| [Agent S](https://github.com/simular-ai/agent-s) | Apache-2.0; macOS, Windows and Linux; native and sandbox modes | Documents an Ollama on-device mode | Direct local computer-use agent with several execution modes |
| [Browser Use](https://github.com/browser-use/browser-use) | MIT; Chromium browser automation | Supports local models including Ollama | Provides an MCP server for browser work, with a browser-only scope |
| [Windows-MCP](https://github.com/CursorTouch/Windows-MCP) | MIT; Windows 10 and 11 | Caller supplies the model | MCP tools for Windows screenshots, UI state and input |
| [Self-Operating Computer](https://github.com/OthersideAI/self-operating-computer) | MIT; macOS, Windows and Linux with X server | LLaVA through Ollama | Early visual computer-use project; its repository warns about LLaVA error rates |

## How localdive differs from Clicky

The open source Clicky repository centers on a voice companion that teaches with screen context. localdive combines that style of visual guidance with autonomous Do tasks, local STT and TTS, three desktop platforms, an MCP server and a native Hermes plugin. Clicky's documented external speech and model services create a different privacy and offline boundary.

This comparison does not describe every feature of the separate HeyClicky product.

## Selection guide

- For local native computer use with several sandbox choices, evaluate Agent S alongside localdive.
- For a browser-only workflow, Browser Use has a narrower surface than a desktop agent.
- For a Windows-only MCP toolset supplied by your own agent, Windows-MCP is a direct option.
- For computer-use drivers and sandbox infrastructure, evaluate Cua and its component licenses.
- For local models, Do and Show me modes, voice, MCP and Hermes in one package, try localdive.

Read each project's current documentation and test the exact workflow you need. Feature names alone do not establish task reliability, offline behavior or license compatibility.
