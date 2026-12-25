[English](README.md) | 中文

# Midjourney 提示词和选片

[懒人包](MIDJOURNEY_LAZY_PACK.md)含安装、参数和可复制的 Agent 指令。[技能](skills/midjourney/SKILL.md)配合[示例](examples/prompts.example.json)使用。

```text
$ mj lint 'A heron on a pier, ink wash --v 9 --relax'
OK prompt
NEXT: mj doctor --offline
```

Midjourney 官方不支持用程序操作网页，使用风险自负。联网命令通过 [ego lite](https://lite.ego.app/)（`ego-browser`）在你已登录的网页里运行，每包最多 3 条提示词，间隔 10 到 14 秒，遇到登录或人机验证就停下，由你处理。

用 `mj sheet grid S01.jpg --inputs images` 给本地图编号。`mj picks resolve outputs/run` 解析目录里的 picks.md，`mj verify outputs/run` 核对任务日志和联系表。
