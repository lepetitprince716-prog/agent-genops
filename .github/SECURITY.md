# Security policy

English | [中文](#中文)

## Report privately

Use GitHub's private vulnerability reporting: open the
[Security tab](https://github.com/lepetitprince716-prog/agent-genops/security) and click
**Report a vulnerability**, or go straight to
[the form](https://github.com/lepetitprince716-prog/agent-genops/security/advisories/new). Only the
maintainer and the people they add to the report can read it. Do not open a public issue or pull
request for a security problem.

Report here:

- a vulnerability in this repository's code: `./check` and the tools under `tools/`, the project
  folders `underlight/`, `lab/cwc/`, `lab/rdbg/`, `lab/artfetch/`, `comfyui/canvas-turbo/` and `comfyui/workbench/`, the workflows and the
  skills. For `underlight/` that includes a way for a web page or another computer to reach the desk, and a way to
  have something downloaded, installed or changed without the person's yes;
- a way past the privacy and secret guards (the hooks, `tools/privacy_scan.py`,
  `tools/secret_scan.sh`, the CI jobs) that lets private content or a secret into a public commit;
- a secret, a private detail or personal data that is already in a file or in the history.

Say where it is (file, commit, rule or shape) and never paste the value itself. A leaked secret is
handled as [If something leaks](../tools/README.md#if-something-leaks) describes: revoked first, removed
from the tree second, and history rewritten only if the maintainer decides so.

Bugs in ComfyUI, custom nodes, model weights or the cloud services that the documents mention
belong to those projects. Report them there.

## Versions

Fixes land on `main`. Release archives that are already published, such as the starter pack, are
not changed afterwards; a fix reaches them in a later release.

## After a report

One person maintains this repository, so there is no fixed response time. When a fix is on `main`,
the maintainer may publish the advisory, with credit to the reporter if they want it.

---

## 中文

### 私下报告

请用 GitHub 的私密漏洞报告：打开 [Security 标签页](https://github.com/lepetitprince716-prog/agent-genops/security)，点 **Report a vulnerability**，或直接打开[表单](https://github.com/lepetitprince716-prog/agent-genops/security/advisories/new)。只有维护者和被维护者加进这份报告的人能看到内容。安全问题不要开公开的 issue 或 pull request。

这些问题请走这里：

- 本仓库代码里的漏洞：`./check` 和 `tools/` 下的工具，项目文件夹 `underlight/`、`lab/cwc/`、`lab/rdbg/`、`lab/artfetch/`、`comfyui/canvas-turbo/`、`comfyui/workbench/`，以及工作流和 skill；
- 绕过隐私与密钥防护（hook、`tools/privacy_scan.py`、`tools/secret_scan.sh`、CI 任务）、让私密内容或密钥进入公开提交的办法；
- 已经出现在文件或历史里的密钥、私密细节或个人信息。

写清楚在哪里（文件、提交、命中的规则或形态），不要贴值本身。泄露的密钥按[万一泄露了](../tools/README.md#万一泄露了)处理：先吊销，再从文件里删掉，要不要改写历史由维护者决定。

ComfyUI、自定义节点、模型权重，以及文档里提到的云服务，它们自己的问题请报给各自的项目。

### 版本

修复合进 `main`。已经发布的压缩包（比如 starter pack）发布后不再改动，修复会随之后的版本发出。

### 报告之后

这个仓库只有一位维护者，没有固定的回复时限。修复进了 `main` 之后，维护者可能公开这份安全公告；报告人愿意的话会署上名字。
