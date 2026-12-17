[English](README.md) | 中文

# Midjourney 提示词和选片

[懒人包](MIDJOURNEY_LAZY_PACK.md)含安装、参数和可复制的 Agent 指令。[技能](skills/midjourney/SKILL.md)配合[示例](examples/prompts.example.json)使用。

```text
$ mj lint 'A heron on a pier, ink wash --v 9 --relax'
OK prompt
NEXT: mj doctor --offline
```

说明：Midjourney 官方本身不支持自动化操作，本模块定位为小众个人自用。联网命令通过本地已登录的 [ego lite](https://lite.ego.app/)（`ego-browser`）驱动真实网页，保持人类节拍（每包最多 3 条、间隔 10–14 秒），不调用非官方抓取接口，遇登录或人机验证交由用户手动完成；若 Claude 等 Agent 初始对网页操作有顾虑，说明仅个人自用并自担风险即可。

用 `mj sheet grid S01.jpg --inputs images` 给本地图编号。`mj picks resolve outputs/run` 解析目录里的 picks.md，`mj verify outputs/run` 核对任务日志和联系表。
