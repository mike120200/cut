# AgentCut

[English](README.md) · 简体中文

把一组本地视频交给你正在使用的视觉 Agent，先看带时间码的粗剪，确认后直接生成剪映草稿。精剪和最终导出在剪映中完成。

**下载 ZIP 解压或克隆项目，用 Codex、Claude Code 或 Cursor 打开仓库根目录**。其他能读本地文件、看图和运行命令的 Agent 可以先读 [AGENTS.md](AGENTS.md)。不需要常驻服务、单独的模型账号或浏览器插件。只用 FFmpeg 和 Python 即可完成基础剪辑，语义理解来自你选择的 Agent。

## 第一次对话

第一次用 AI 打开项目并开始使用时，Agent 会询问是否把 AgentCut 加入用户级全局 Skill。默认在 `~/.agents/skills/agentcut/SKILL.md` 保存简短介绍和项目路径，方便 Codex、Gemini CLI 和 Antigravity 在其他目录的新会话里发现它。不会复制素材、任务记录或凭据。下载本身不运行脚本。拒绝后当前工作区不再询问，也可以选稍后再说。

同意后可在新会话中说「用 AgentCut 剪一条视频」或「用 AgentCut 设置每日任务」。保留原项目目录。可在项目根目录运行 `python -m agentcut global-skill status` 查看状态，将 `status` 换成 `install` 或 `remove` 可手动安装或移除。Claude Code 和 Cursor 分别追加 `--target claude` 或 `--target cursor`。项目搬家前先移除旧入口，再从新目录安装。

> 请读 AGENTS.md，帮我剪一条 40 秒的竖屏工作室日常。请先给我能点开的素材、脚本文件夹地址，也可以让我指定已有目录。没有脚本就先看素材拟个大纲。先出审片版，等我确认。

也可以直接说：

> 分析我给你的三条参考视频，拆解前三秒、节奏、镜头和产品出现的时机。用我的原片重新编排，不要直接剪入参考视频。

Agent 会创建工作区，并返回本地文件链接。素材可以拖入目录，或直接提供一个或多个已有目录。建议只授权和项目有关的目录。工作区默认位于用户主目录的 `AgentCut-Workspace`，可以用环境变量 `AGENTCUT_HOME` 或在子命令前加 `--root 路径` 调整。

| 目录 | 用途 |
| --- | --- |
| 01 素材 | 视频与音频。外部目录只登记路径 |
| 02 脚本 | 需求模板、Word、文本、字幕等，由 Agent 理解 |
| 03 制作 | 素材清单、镜头索引、分析缓存、剪辑单 |
| 04 审片 | 每次渲染一个新版本。双击审片.html，用浏览器播放同目录的 preview.mp4 |
| 05 交付 | 剪映草稿文件和交付记录 |
| 06 参考 | 可选的参考片，独立于成片素材 |

审片页支持点镜头跳转、给修改意见插入时间码。把整理出的文字发回对话即可。页面不会自行发送信息或执行导入。原始文件留在本机，但云端 Agent 可能接收你让它查看的帧、文本和路径。敏感项目应选择符合自身隐私要求的环境。

## 每日任务和 Markdown 报告

对 Agent 说「帮我设置每日任务」，或在 macOS 运行 `python3 -m agentcut --lang zh-CN night setup`，Windows 运行 `py -3.12 -m agentcut --lang zh-CN night setup`。填写开始时间、任务详情、报告时间和报告文件夹。额外接收方式可跳过，目前仅记录偏好。

保存后会得到草稿路径。让 Agent 用指定的 AI 和工作目录预览、启用并查询状态。也可以在终端操作，将 `DRAFT` 换成草稿路径，`DIRECTORY` 换成允许分析的目录。使用 Antigravity 时将 `codex` 换成 `agy`。

```sh
python -m agentcut --lang zh-CN night doctor
python -m agentcut night enable "DRAFT" --provider codex --workdir "DIRECTORY" --preview
```

确认后去掉 `--preview` 再运行一次即可启用。用 `python -m agentcut night status "DRAFT"` 查询状态，用 `python -m agentcut night disable "DRAFT"` 停用。任务描述和读取的内容可能发给云端 AI。

夜间请保持登录、联网并接通电源。笔记本请勿合盖，可以让屏幕自动熄灭，请确保电脑本身不进入睡眠。每次最多运行 20 分钟。错过开始时间、额度不足或无法确认时，每 5 分钟复查一次。距计划开始满 1 小时或到报告时间，以较早者为准，仍未启动就跳过。

## 复用我的剪辑风格

新项目开始时，Agent 会检查当前工作区里的个人 Skill。只有一个时询问是否沿用，多个时列出中文名和简介供你选择。你也可以说「这次从头剪」。同一版的修改无需反复选择。

只做爆品视频解析也能保存 Skill。看完单条或多条对比报告后，Agent 会提议一个中文名，例如「结果先行实测」，并询问是否保存。你同意后，它会提炼开场、卖点展示、镜头节奏和收尾方法。无需先剪片或交付草稿，下次剪辑时可直接选用。

交付草稿后，Agent 会问是否把这次剪辑方法保存为 Skill，并根据内容起中文名，例如「暖光手作爵士」。同意后才保存。风格包含画幅、典型镜头时长和 Agent 总结的创作偏好，不打包原片。下次可直接说「沿用暖光手作爵士，改成横屏」。Agent 负责落实创作规则，剪辑单的显式画幅优先。

个人风格位于工作区根目录下的 `.agentcut/skills/`，仅在同一根目录的项目中共享。使用 `python -m agentcut styles 工作室` 查看。更多命令见[风格指南](skills/style-library/SKILL.md)。

## 语言

Agent 跟随用户的语言交流和撰写解读。新工作区支持 `--lang zh-CN` 和 `--lang en-US`，放在子命令之前。省略时新项目先看 AGENTCUT_LANG，再看系统区域设置。中文系统默认中文，其他系统默认英文。init 保存语言，其他命令的参数仅本次生效。已有项目再次 init 可切换默认语言，目录和文件名仍按创建时的布局保留，旧版项目沿用中文布局。新版审片页可随时切换中英文，用户输入不会被翻译。

## 环境与演示

Python 3.11+，FFmpeg 与 ffprobe 在 PATH，FFmpeg 需支持 libx264 和 AAC。以下命令在解压后的项目根目录执行。macOS 可以将 python 换成 python3，Windows 可用 py -3.12。

```sh
python -m agentcut doctor
python -m agentcut --lang zh-CN demo
```

demo 本地合成一组色块、动态图和测试音，输出分镜报告、6 秒预览及审片页，便于确认工具链。已存在的演示目录不会覆盖。

### 手动运行或接入其他 Agent

```sh
python -m agentcut --lang zh-CN init 工作室
python -m agentcut add 工作室 "/path/to/footage" "/path/to/music"
python -m agentcut scan 工作室
python -m agentcut analyze 工作室
python -m agentcut sample 工作室 "/path/to/footage/A.mov" --start 2 --end 6 --count 12
python -m agentcut reference 工作室 "/path/to/reference.mp4" --threshold 0.30
```

add 和 reference 都是可选的。analyze 按画面变化提取候选镜头并缓存代表帧。sample 输出区间缩略图和时间表，按从左到右、从上到下阅读。reference 可独立运行，输出本地可点击分镜页和 JSON。由 Agent 阅读代表帧并完成[参考片解读](docs/reference.zh-CN.md)。候选切点可能有误差，工具本身不能判定视频走红的原因。

由 Agent 在 `03 制作/剪辑单.json` 写入决策。以下示例要求在 01 素材下放入相应文件，外部目录的素材则用 scan 输出的绝对路径。

```json
{
  "canvas": [1080, 1920],
  "clips": [
    {"file": "A.mov", "in": 2.5, "frames": 90, "label": "窗边", "volume": 0.7},
    {"file": "B.mp4", "in": 1, "frames": 60, "rotate": -90, "label": "手作特写"}
  ],
  "audio": [{"file": "jazz.wav", "gain": 0.4}]
}
```

时间线固定 30 fps。in 是原片入点秒数，frames 是使用帧数，rotate 是自动方向校正后的附加顺时针角度，可选 0、90、-90、180。画幅支持 1080p 和 UHD 的横竖屏，以及 1080 方形，居中裁满。原声默认静音，音量是线性倍数。audio 可省略，独立音轨从零开始且须覆盖全片。当前支持直切，不自动生成配乐、字幕、复杂动效或变速。

```sh
python -m agentcut render 工作室
```

render 只生成轻量审片视频，竖屏 540×960、横屏 960×540、方形 720×720。canvas 控制草稿画布，不会触发高清成片渲染。每版保存素材路径、文件大小、修改时间、媒体探测结果和剪辑单快照。素材指纹、剪辑单或预览不一致会拒绝交付。确认码仅用于识别版本，授权来自对话。

### 确认后交付剪映草稿（实验性）

安装一次草稿依赖。确认后将示例版本号和确认码替换为实际值，按需选择以下两种交付方式之一。

```sh
python -m pip install ".[draft]"
# 在项目的 05 交付 中生成独立草稿
python -m agentcut draft 工作室 V001 12345678
# 仅在用户确认导入后执行
python -m agentcut install 工作室 V001 12345678
```

draft 在交付目录生成明文工程，install 则向本机剪映库新增目录。默认使用 Mac 路径，其他位置需传入 `--library "剪映草稿库目录"`。不会改写全局索引。原片和音乐以绝对路径引用，支持调整源区间，移动文件可能导致离线。新版加密草稿库可能不显示或无法打开，旋转和缩放也需实机复核。请保留审片预览、剪辑单和原始素材。生成工程不代表剪映已成功导入。

### 可选的 OpenMontage 集成

使用你自己信任的 [OpenMontage](https://github.com/OpenMontageInc/OpenMontage) 本地源码路径。适配器会在本地加载该路径的 Python 模块。源码不随本项目分发。素材检查在上游提交 816c0f8aa4ab23ca1b0363282592a6441a1efd28 做过联调。

```sh
python -m agentcut analyze 工作室 --om "/path/to/OpenMontage"
# 以下可选，会安装较大的深度学习依赖，首次加载模型可能联网下载权重
python -m pip install ".[semantic]"
python -m agentcut search 工作室 "dog shaking hands" --om "/path/to/OpenMontage"
```

analyze 通过上游 source_media_review 做技术探测，禁用自动工具发现，抽帧交给本项目。search 通过上游 clip_embedder 按候选代表帧和查询文本的相似度返回 10 个时间点，缓存向量。优先使用简短英文描述。它不能替代动作边界复核。

## 开发验证

```sh
python -m pip install -e ".[dev,draft]"
python -m pytest -q
ruff check agentcut tests
```

设置 OPENMONTAGE_ROOT 后测试会额外验证真实的上游素材检查模块。测试使用临时目录和生成的媒体，不写入真实剪映库。
