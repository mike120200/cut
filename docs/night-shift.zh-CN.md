# 每日任务和 Markdown 报告

打开仓库后，对 Agent 说「帮我设置每日任务」。也可以直接运行引导。需要 Python 3.11 以上版本。单独设置定时任务无需 FFmpeg。

| 系统 | 启动引导 | 定时方式 |
| --- | --- | --- |
| macOS | `python3 -m agentcut --lang zh-CN night setup` | 用户级 launchd LaunchAgent |
| Windows | `py -3.12 -m agentcut --lang zh-CN night setup` | 当前用户的 Windows 任务计划程序 |

## 引导会问什么

| 问题 | 示例 |
| --- | --- |
| 每天几点开始执行？ | 23:30 |
| 具体做什么？ | 检查 Studio 新增素材清单，列出异常条目，保留原文件 |
| 几点生成执行报告？ | 08:00 |
| 报告保存在哪个文件夹？ | `~/Documents/每日报告` 或 `D:\每日报告` |
| 还希望通过其他方式接收报告吗？ | 回车跳过，或写明方式和接收位置 |

使用本机时间。这个例子会在次日 08:00 生成报告。文件名按任务开始日期和任务编号生成，如 `2026-12-31-agentcut-1234567890.md`。同名文件不会被覆盖。相对目录从工作区根目录解析，首次写报告时才创建文件夹。桌面、邮件和聊天应用等额外方式目前仅记录偏好，不会发送消息。请勿填写密码、密钥或机器人链接。

确认后，草稿保存在工作区的 `.agentcut/night/drafts/`。相同配置复用同一份草稿。草稿没有定时器，需另行启用。修改已启用的计划时先停用旧草稿，再保存、启用新草稿。

## 先检查环境

```sh
python3 -m agentcut --lang zh-CN night doctor
python3 -m agentcut --lang zh-CN night doctor --provider codex --workdir "DIRECTORY" --report-dir "REPORTS"
```

检查系统、Python、系统计划程序、睡眠计时、CLI、登录和可查询的额度。指定目录后还会检查访问权限。预览和启用时会自动检查所选服务。查询可能连接服务商，不提交任务内容，不调用模型推理。

**启用后请保持登录、联网并接通电源。笔记本请勿合盖，可以锁屏或自动熄屏。请检查接电时系统不会自动睡眠。** 空闲睡眠计时不代表实际入睡时间，合盖或其他电源策略仍可能导致睡眠。程序仅读取当前设置，不申请防睡眠、不主动唤醒电脑，也不修改电源设置。

## 开启自动执行

选择已安装并登录的 Codex CLI（`codex`）或 Google Antigravity CLI（`agy`）。后者适用于迁移后的 Google 个人订阅。[Google 迁移说明](https://developers.google.com/gemini-code-assist/docs/deprecations/code-assist-individuals)

仅对信任的仓库和工作目录启用。工作目录用于指定 AI 开始分析的位置，报告目录用于存放结果。任务描述、文件内容、路径和其他上下文可能发给所选服务。工作目录并非严格的文件访问边界，敏感数据应使用另行准备的脱敏副本。Codex 请求只读沙箱，Antigravity 请求规划模式和沙箱。CLI 实际权限以本机配置和支持情况为准。需要严格本地处理的任务请勿启用云端 CLI。

以下示例中的 `DRAFT` 代表引导输出的草稿完整路径，`DIRECTORY` 代表用户授权分析的目录。Windows 可把 `python3` 换为 `py -3.12`。先预览，再决定是否注册。

```sh
python3 -m agentcut night enable "DRAFT" --provider codex --workdir "DIRECTORY" --preview
python3 -m agentcut night enable "DRAFT" --provider codex --workdir "DIRECTORY"
python3 -m agentcut night status "DRAFT"
python3 -m agentcut night disable "DRAFT"
```

- 预览检查目录和可执行文件，不调用模型，也不注册任务。启用后请保持 Python 环境、仓库和工作区路径稳定。Windows 支持原生 CLI 可执行文件以及标准 npm 全局安装的 Codex 和 Node.js。
- 启用会向系统注册两个独立的每日定时器。状态命令检查两项是否已注册，不能保证登录、额度或文件权限在运行时仍然有效。停用移除定时器并保留执行记录和报告。
- 两个平台都需要用户登录。休眠或关机可能错过计划。自然唤醒后，距计划开始未满 1 小时且未到报告时间，才会在下一次检查时尝试补跑。若系统补触发报告，按最近一次应报告的执行日期读取状态。不会主动唤醒电脑。
- 每个计划每天最多启动一次，模型进程限时 20 分钟。Codex 检查 ChatGPT 登录，Antigravity 检查 `agy usage --json` 是否可用。没有自动切换服务或购买额度的步骤。一次启动可能消耗多次请求，实际费用依赖账号设置。本版本按服务返回的窗口实际可用情况决定是否启动，不能预估整个任务所需 Token，也不跨计划分配额度。
- Markdown 报告由本地程序生成，无需再次调用 AI。执行出错、未启动、超时或报告时间仍在运行都会写入相应状态。完成表示 CLI 成功退出且有返回内容，仍需核对实际结果。报告是到点快照，最终结果另存于工作区 `.agentcut/night/jobs/任务编号/执行日期.json`。

## 手动记录已知结果

已有真实结果时可按任务开始日期补写缺失报告。该命令不调用模型。已有该日期的报告时，定时任务会跳过当天的执行和写入。

```sh
python3 -m agentcut night report "DRAFT" --date 2026-12-31 --status completed --summary "已检查 12 项，发现 1 项缺失时长。"
```

## 额度不足时如何处理

每 5 分钟检查一次。从计划开始时间算起，满 1 小时或到报告时间就停止补跑，以较早者为准。睡眠和额度等待都计入这 1 小时。比如 01:00 开始、08:00 报告，01:55 仍可启动，02:00 起跳过。已启动的任务仍有独立的 20 分钟运行上限。首次不足、登录异常或额度无法确认时记录等待状态，不提交任务。首次确认有额度时立即执行。已经提交过或已完成的任务直接返回，不再查额度或重发。即使执行途中耗尽额度，也不会自动重放已提交的工作。若一直没等到额度，报告写明跳过原因。升级前注册的定时器要停用并重新启用才能获得复查周期。

Codex 通过 [App Server](https://developers.openai.com/codex/app-server/) 查询短期和长期窗口、服务拒绝状态及用量控制。Antigravity 使用 [agy usage --json](https://antigravity.google/docs/cli/commands/usage/)。未固定模型组时，要求所有识别到的窗口均有余额。未能识别额度格式时保留等待状态。不会根据重置时间猜测额度已经恢复。
