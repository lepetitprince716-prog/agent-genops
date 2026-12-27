English | [中文](#中文)

# Guard tools

The privacy, secret, workflow and release checks. Scripts for speed tests are in [`lab/perf/`](../lab/perf/), scripts for training sets in [`lab/training/`](../lab/training/).

- [`privacy_scan.py`](privacy_scan.py): keeps personal data out of this public repository. Standard library only.
- [`guards/`](guards/README.md): types, lint rules and scans over the whole repository.
- [`secret_scan.sh`](secret_scan.sh): second scan for secrets, a wrapper around the Betterleaks command line, called by the same three hooks. [Setup and false positives](#second-scan-betterleaks).

## What never goes in

- IP and MAC addresses, hostnames, tunnel names, domains of private services, private ports.
- Emails, usernames, account handles other than the repository's own, home-directory paths.
- API keys, tokens, cookies, passwords, credential file locations, anything token-shaped.
- Names of private repositories, private tools that reveal infrastructure, personal characters.
- Generated images and videos as they come out of a program. Their metadata carries the full workflow (prompts, paths, model files). Which picture may go in is written in [PRIVACY.md](../PRIVACY.md#how-a-picture-gets-in).
- Model weights, datasets, ledgers, logs and screenshots of private systems.
- Health or personal details about anyone.

## Privacy guard

`privacy_scan.py` keeps personal data out of this public repository: LAN addresses, home paths, emails, credentials and image-generation metadata. Python 3.9+, standard library only. It never prints a matched value; a finding is one line, `location: rule_id -- why`.

### Set up (once per clone)

```sh
git config core.hooksPath .githooks
git config user.email "<id>+<name>@users.noreply.github.com"   # the hooks reject any other address
python3 tools/privacy_scan.py --tracked --history              # expect: clean
```

The hooks run the scanner like this. `pre-commit` runs `--identity --staged`. `commit-msg` runs `--message "$1" --as-committed <file in the git directory>` and hands that file to the secret scan (the whole message file when it comes back empty), so both read only what the commit will keep. `pre-push` runs `--rev <sha> --ref-name <ref>` once for each ref being pushed, and then looks at the other local refs only to warn. A push that deletes a remote ref publishes nothing, so it is not checked. Only a hand run of `.githooks/pre-push` with no arguments, or from a terminal, scans `--history`. Each hook also runs the [Betterleaks wrapper](#second-scan-betterleaks). In maintainer mode `pre-push` also refuses a remote whose URL is not the registered upstream (or the one in `genops.allowedPushUrl`); contributor mode does not look at the URL.

The hooks and the scanner cover the whole repository, the project folders under `lab/` included. Submodules, Git LFS pointers and active `refs/replace/*` entries are refused.

CI runs `--no-private --tracked --history` on every push and every pull request. On a push, the scanner, rules and ignore files are the ones in the pushed commit. On a pull request they come from the base branch commit, not from the pull request, and the pull request's own commits are scanned once more with inline allow comments switched off, so a pull request cannot exempt its own finding. CI never loads private rules.

Before a commit, run `./check changed` from the repository root. [AGENTS.md](../AGENTS.md) describes it and `./check release`, the read-only check before a release.

### Modes

Combine them freely. `PATH` may be a file or a directory (recursive, `.git` skipped).

| Flag | Scans |
| --- | --- |
| `--staged` | the index, content and file names: what the next commit will contain |
| `--unstaged` | working-tree changes relative to the index |
| `--untracked` | untracked files that git does not ignore |
| `--tracked` | every tracked file as it is in the working tree |
| `--history` | everything reachable from any ref: every blob, commit and tag, the file names in every commit, the ref names, nested tags layer by layer, refs that point straight at a tree or a blob, and the author, committer and tagger emails and messages. A `refs/replace` entry is a finding. A shallow clone is an error |
| `--rev COMMIT` | one object and everything it reaches: a commit and its history, an annotated tag layer by layer, a tree or a blob |
| `--range BASE..HEAD` | the commits in a range and their file names |
| `--other-refs-except REV` | local history reachable from the other refs, leaving out the given revs (repeatable); the pre-push hook uses it for its warning |
| `--ref-name REF` | check a target ref name against the rules (repeatable) |
| `--identity` | the email in `GIT_AUTHOR_IDENT` and `GIT_COMMITTER_IDENT` must match `allowed_emails` |
| `--message FILE` | a commit message file; every line is scanned, `#` lines too |
| `--as-committed OUT` | with `--message`, for the commit-msg hook: scan only what git keeps after the hook and write it to OUT (a failed write is exit 2). git cleans up after the hook. With no editor (`GIT_EDITOR=:`), or `commit.cleanup` `verbatim` or `whitespace`, that is every line. Under `strip`, the default with an editor, lines starting with the comment string (`core.commentChar` or `core.commentString`, `#` by default) and everything from the scissors line on are dropped; under `scissors`, only the scissors line and what follows. A comment string of `auto`, or a config git cannot read, keeps every line |
| `--rules FILE` | use another public rules file |
| `--no-private` | do not load the private rules |
| `--require-private` | fail unless non-empty private rules are loaded |
| `--source-labels` | prefix staged, unstaged, untracked and branch findings with their source |
| `--json` | print a redacted JSON report on stdout |
| `--clone-mode` | print `maintainer` or `contributor` and exit; the hooks act on this answer |
| `--redact-stream` | read lines from stdin and print them with sensitive paths redacted |

The clone mode is `maintainer` when `git config genops.mode` is `maintainer` (any letter case) or `AGENT_GENOPS_REQUIRE_PRIVATE=1` is set, and `contributor` when the key is `contributor` or not set. Any other value is refused (exit 2) by the scanner and so by every hook.

Exit status: `0` clean, `1` findings, `2` usage or internal error. Locations look like `docs/a.md:12`, `blob 1a2b3c4d5e6f docs/a.md:12` (history), `commit 1a2b3c4d5e6f author:1` or `message:3` (annotated tags say `tag`), and `identity author:1`. Images report line 1. The guard fails closed: a file it cannot read or decode is a finding.

### Rules

| Rule id | Catches |
| --- | --- |
| `lan_ip` | private, CGNAT (100.64/10) and link-local IPv4; IPv6 unique-local and link-local |
| `ipv4_address` | any other dotted quad; documentation ranges pass, and so does a four-part version in a complete Python wheel file name (`<name>-<version>-<python tag>-<abi tag>-<platform tag>.whl`, with or without a build tag) |
| `home_path` | `/Users/<name>`, `/home/<name>`, `~<name>/`; placeholders (`you`, `user`, `me`, `example`, `runner`, `shared`) pass |
| `windows_user_path` | `X:\Users\<name>`; `Public`, `Default` and placeholders pass |
| `email` | any address except noreply, `@example.com/org/net` and `git@github.com` |
| `credential_shape` | GitHub, Anthropic, OpenAI-style, Hugging Face, AWS, Slack and Google keys, private key headers, JWTs, and `key = long-token` assignments |
| `mac_address` | six hex pairs joined by `:` or `-` |
| `tunnel_host` | hosts under ts.net, trycloudflare.com, cfargotunnel.com and ngrok |
| `lan_hostname` | `<name>.local`, `.lan`, `.internal`, `.home.arpa` |
| `generation_metadata` | PNG text chunks `prompt`, `workflow`, `parameters`, `Comment`, `Description`, or a ComfyUI graph; raw-byte check for JPEG, WEBP, GIF, WOFF2 |
| `binary_not_allowed` | a file with NUL bytes whose suffix is not in `allowed_binary_suffixes`; the rules still read its raw bytes, as they do for a file that is not valid UTF-8 |
| `image_header` | a file with an image suffix that does not start with that format's header (PNG signature, JPEG `FF D8 FF`, `GIF87a`/`GIF89a`, `RIFF`…`WEBP`, ICO `00 00 01 00`) |
| `font_format` | a `.woff2` file that is not a WOFF2 font with every byte accounted for: it starts with `wOF2`, the header's length is the file size, the metadata and private blocks are empty, and the table directory and compressed data end where the file ends (up to 3 zero bytes of padding to a multiple of 4); font collections are refused |
| `undecodable` | a file that is not valid UTF-8, a commit message not valid in its encoding (the commit's `encoding` header, `i18n.commitEncoding` for the commit-msg hook, else UTF-8), or a file, PNG chunk or git object that cannot be read or parsed |

Author, committer and tagger emails (`--identity`, `--history`) face a stricter test than `email`: only `allowed_emails` patterns pass.

### Private rules

Your own patterns (names, handles, machine names) live outside the repository in `~/.config/agent-genops/private_rules.json`, or in the file named by `AGENT_GENOPS_PRIVATE_RULES`. The schema is the one in `tools/privacy_rules.json`, and every list is appended to the public one. A line on stderr says how many private rules loaded. In a maintainer clone (`git config genops.mode maintainer`, or `AGENT_GENOPS_REQUIRE_PRIVATE=1`) the hooks and `./check` stop with an error (exit 2) if that file is missing, empty or invalid.

```json
{
  "version": 1,
  "rules": [{"id": "my_handle", "pattern": "\\bmy-handle\\b", "flags": "i", "why": "account handle"}],
  "allow_literals": ["build-box"],
  "allow_patterns": [],
  "allowed_emails": ["^me@example\\.org$"],
  "allowed_binary_suffixes": []
}
```

`version` is required and `note` is free text that is ignored; any other unknown key is an error, so a typo cannot silently drop rules. `flags` is optional (`i` only). `suffixes` optionally limits a rule to file types such as `[".md"]`. `except` optionally spares text from that one rule: a pattern with exactly one group, and only what the group matches is spared. Before a line is matched, every `allow_literals` entry (as a whole token, so `0.0.0.0` never hides a longer address) and every `allow_patterns` match is replaced by spaces. Fix a false positive by adding an entry there, not by weakening the public rules.

### Limits

- Pattern based: base64, URL-encoded or split-up values are not decoded.
- The workflow policy (`tools/workflow_policy.py`) undoes percent-encoding up to four rounds and refuses a string that a fifth round would still change (`over_encoded`); it does not decode HTML entities.
- File names and ref names are scanned against the same rules, and a name that matches is printed as a redacted alias. Pixel data is not inspected, so look at every picture at full size before you commit it.
- A PNG's text chunks are decoded and read, and so is every other chunk except the pixel chunks (`IDAT`, `fdAT`): bytes in the pixel chunks are not matched against the rules.
- A hostname with an underscore right in front of it (`_name.local_`, as Markdown emphasis writes it) is not caught by the `lan_hostname` rule.
- JPEG, WEBP, GIF and WOFF2 are scanned as raw bytes; a large file can rarely trip a rule by chance.
- A WOFF2 font's tables are compressed and are not unpacked, so its glyphs and its name table (author, copyright, version) are not read. Look at the name table before you commit a font.
- `--history` stops on a shallow clone (exit 2); run `git fetch --unshallow` first.
- The commit-msg hook cannot see `--cleanup` on the command line. An editor commit with `--cleanup=verbatim` or `--cleanup=whitespace` keeps git's comment lines in the commit, and the hook does not scan them; the pre-push scan reads the stored commit and still refuses them.
- The hook cannot see `-v` either. Under `strip` it takes a scissors line as git's and skips what follows, which git keeps when `-v` was not given; pre-push catches that too. Under `verbatim` or `whitespace` the `-v` diff is scanned, though git drops it.

## Second scan: Betterleaks

A change must pass both scanners. `privacy_scan.py` knows this repository's own rules. [Betterleaks](https://github.com/betterleaks/betterleaks) is an offline secret scanner with a broad rule set for provider keys and tokens, and it also looks at entropy.

Install it once per machine: `brew install betterleaks`, or a release from https://github.com/betterleaks/betterleaks/releases. Without it on `PATH` the hooks fail (exit 3) and say so. CI installs the pinned release 1.10.1 and checks its SHA-256.

The hooks call the wrapper after the privacy scan:

| Hook | Runs | Looks at |
| --- | --- | --- |
| `pre-commit` | `ignore-check --index`, then `staged` | what the next commit adds |
| `commit-msg` | `ignore-check --index`, then `message` on the text the privacy scan wrote with `--as-committed` | the commit message as it will be stored |
| `pre-push` | `ignore-check <sha>`, then `rev <sha>`, for each pushed ref | the pushed commit and its history, with the commit and tag messages |

Started by hand with no arguments, `pre-push` runs `ignore-check HEAD` and `history` instead. CI runs `history`, and on a pull request also `range` on the pull request's own commits.

### False positives

Checked on Betterleaks 1.10.1:

- Put `betterleaks:allow` (or `gitleaks:allow`) in a comment on the same line. This also works for a line of a commit message.
- Or list the finding in `.betterleaksignore` at the repository root, one per line. `path:rule:line` allows it in the staged files and in every commit of history; `commit:path:rule:line`, with the full commit hash from the finding line, allows it in that one commit. Stage the ignore file together with the change that needs it: the hooks refuse when the working tree and the commit carry different versions.
- For content git treats as binary, only `.betterleaksignore` works; decoded PNG text chunks use the path `path#png-text`.
- For commit objects, tag objects and blobs that a ref points at directly, use the form with the object hash: `<oid>:.git/commit:rule:line`, `<oid>:.git/tag:rule:line`, `<oid>:.git/blob:rule:line`.
- An exemption that a change adds itself does not count in CI on a pull request or in `./check release`. A maintainer who accepts such a finding passes `--approve-exemption <commit>:<path>:<rule>:<line>` to `./check release`, once for each finding, and passes the same flags again to `--verify-manifest`.
- A secret in a commit message that is already pushed cannot be allowed with a comment. See [If something leaks](#if-something-leaks).

### Secret scan wrapper

`secret_scan.sh` runs Betterleaks with `--redact`, with live validation off, and always with Betterleaks' default rules: it loads neither the repository's own Betterleaks config nor one named in the environment (`BETTERLEAKS_CONFIG`, `GITLEAKS_CONFIG` and their `_TOML` forms are cleared). The default config's path prefilter, which skips whole files by name (image and font suffixes, office documents, lock files, `node_modules` and vendor folders), is replaced with one that skips nothing, so those files are read like any other. A finding is one line, `rule path:line commit`. It takes one mode:

| Mode | Scans |
| --- | --- |
| `staged` | the index; content git treats as binary (a NUL byte, non-UTF-8 bytes, PNG, or `binary` or `-diff` in any attributes file git reads: `.gitattributes`, `.git/info/attributes`, the user's or the system's), which Betterleaks skips, is read again with raw bytes, printable-byte isolation, and decoded PNG text chunks (`tEXt`/`zTXt`/`iTXt`), giving each finding a stable per-file fingerprint (`path:rule:line`, or `path#png-text:rule:line`); `rev`, `range` and `history` do the same for the blobs their commits add or change with commit-scoped fingerprints (`commit:path:rule:line`), and `files` does the same for named files |
| `unstaged` | working-tree changes relative to the index; every changed file then goes through the `files` mode as well, because Betterleaks diffs against a copy of the index that can miss a same-size rewrite made in the second the file was staged |
| `message FILE` | one commit message file (inline `betterleaks:allow` works unless `SECRET_SCAN_IGNORE_ALLOW=1`; `.betterleaksignore` is not applied) |
| `history` | every object any ref reaches: each commit diff (a merge against its first parent), all commit messages (`.git/commit`), every tag object layer by layer (`.git/tag`), and trees or blobs that a ref points at directly (`.git/blob` or tree path) |
| `rev OBJECT` | one object and what it reaches, as for `privacy_scan.py --rev` |
| `range BASE..HEAD` | the commits in a range, merges against their first parent, and their messages |
| `files FILE...` | the named working-tree files; symlinks are not followed (their target text uses `path:rule:line`). Files that Betterleaks' dir mode skips by their head or as binary (PDF, ELF, ZIP, gzip, MZ, PNG and more) are read again through the secondary pass with exact file line numbers and normalized repo-relative paths |
| `ignore-check --index` or `ignore-check OBJECT` | exits 1 unless `.betterleaksignore` and `.gitleaksignore` in the working tree are byte for byte the versions in the index or in the tree of `OBJECT`; a missing file counts as a version |

Exit status: `0` clean, `2` usage error, `3` Betterleaks is missing, anything else is a finding or a Betterleaks failure. The hooks run `ignore-check` before each scan, so a working-tree ignore file that the commit does not carry cannot hide a finding. Environment controls (`SECRET_SCAN_IGNORE_PATH`, `SECRET_SCAN_IGNORE_ALLOW=1`, and the redaction settings) are described in the header of the script.

Limits of the secret scan:

- Bare pathless `:rule:line` entries and unscoped `.git/commit:`, `.git/tag:`, or `.git/blob:` entries in `.betterleaksignore` are never honoured. Binary content never honours inline `betterleaks:allow` comments (use `.betterleaksignore` with the stable per-file or commit-scoped fingerprint).
- Other compressed archive formats besides PNG text chunks (`zTXt` and compressed `iTXt`) are not unpacked: a token inside a compressed ZIP or gzip stream is not found. Corrupted or oversized (>64 MiB) compressed PNG text chunks fail closed.

## If something leaks

Assume a pushed secret is already copied. Revoke or rotate it first, then remove it from the tree. The maintainer then decides whether history needs rewriting. Record the incident with [`templates/incident-rule.md`](../templates/incident-rule.md) and add a rule so the scanner catches the same shape next time.

## 中文

隐私、密钥、工作流和发布检查。测速脚本在 [`lab/perf/`](../lab/perf/)，训练集脚本在 [`lab/training/`](../lab/training/)。

- [`privacy_scan.py`](privacy_scan.py)：不让个人信息进这个公开仓库。只用标准库。
- [`guards/`](guards/README.md)：对整个仓库做类型检查、lint 和源码扫描。
- [`secret_scan.sh`](secret_scan.sh)：第二道密钥扫描，包装了 Betterleaks 命令行，由同样三个 hook 调用。[安装和误报放行](#第二道扫描betterleaks)。

### 绝不放进来的内容

- IP 和 MAC 地址、主机名、隧道名、私有服务的域名、私有端口。
- 邮箱、用户名、除本仓库账号以外的账号名、用户目录路径。
- API key、token、cookie、密码、凭据文件位置，以及一切长得像密钥的字符串。
- 私有仓库的名字、会暴露基础设施的私有工具名、私人角色。
- 从程序里直接拿出来的图片和视频。它们的元数据里带着完整的工作流（提示词、路径、模型文件名）。什么样的图可以进来，见 [PRIVACY.md](../PRIVACY.md#图片怎么进来)。
- 模型权重、数据集、账本、日志，以及私有系统的截图。
- 任何人的健康或个人细节。

### 隐私防护

`privacy_scan.py` 在内容进入公开仓库之前拦下个人信息：内网地址、家目录路径、邮箱、凭据，以及图片里嵌入的生成元数据。只用 Python 3.9+ 标准库。命中的原文永远不会打印，每个问题只有一行：`位置: 规则 id -- 原因`。

#### 初次设置（每个克隆做一次）

```sh
git config core.hooksPath .githooks
git config user.email "<id>+<name>@users.noreply.github.com"   # hook 只放行 noreply 邮箱
python3 tools/privacy_scan.py --tracked --history              # 应当输出 clean
```

hook 这样调用扫描器：`pre-commit` 运行 `--identity --staged`；`commit-msg` 运行 `--message "$1" --as-committed <git 目录里的一个文件>`，再把这个文件交给密钥扫描（它是空的就改交整个说明文件），两者都只读提交会留下的内容；`pre-push` 对每个被推送的 ref 运行一次 `--rev <sha> --ref-name <ref>`，再检查本地其余的 ref，但那一步只告警。删除远端 ref 的推送不发布任何内容，所以不检查。只有不带参数、或在终端里手动运行 `.githooks/pre-push` 时，才会扫 `--history`。每个 hook 还会运行 [Betterleaks 包装脚本](#第二道扫描betterleaks)。维护者模式下，`pre-push` 还会拒绝 URL 不是登记的上游（或 `genops.allowedPushUrl`）的远端；贡献者模式不看 URL。

hook 和扫描器管整个仓库，`lab/` 下的项目文件夹也包括在内。子模块、Git LFS 指针和生效的 `refs/replace/*` 条目一律拒绝。

CI 在每次推送和每个 pull request 时运行 `--no-private --tracked --history`。push 时用被推送的提交自己的扫描器、规则和 ignore 文件。pull request 上，这些取自 base 分支的那个提交，不用 pull request 自己带的版本，然后把 pull request 自己的提交关掉行内豁免再扫一遍，所以 pull request 没法给自己的命中放行。CI 从不加载私有规则。

提交前在仓库根目录运行 `./check changed`。它和发布前的只读检查 `./check release` 的用法见 [AGENTS.md](../AGENTS.md)。

#### 参数

可以任意组合；`PATH` 可以是文件或目录（递归，跳过 `.git`）。

| 参数 | 扫描对象 |
| --- | --- |
| `--staged` | 暂存区的内容和文件名，也就是下一次提交会包含的东西 |
| `--unstaged` | 工作区里相对暂存区有改动的文件 |
| `--untracked` | 没被 git 忽略的未跟踪文件 |
| `--tracked` | 工作区里每个已跟踪的文件 |
| `--history` | 所有 ref 可达的一切：每个 blob、提交和标签，每个提交里的文件名，ref 名，逐层展开的嵌套标签，直接指向 tree 或 blob 的 ref，以及作者、提交者、标签者的邮箱和提交说明。`refs/replace` 里有条目就算一条发现。浅克隆会报错 |
| `--rev COMMIT` | 一个对象和它能到达的一切：一个提交连同它的历史、逐层展开的带注释标签、一个 tree 或 blob |
| `--range BASE..HEAD` | 一个提交区间里的提交和文件名 |
| `--other-refs-except REV` | 其余 ref 可达的本地历史，排除给定的 rev（可重复）；pre-push 用它做告警 |
| `--ref-name REF` | 按规则检查目标 ref 名（可重复） |
| `--identity` | `GIT_AUTHOR_IDENT` 和 `GIT_COMMITTER_IDENT` 里的邮箱必须匹配 `allowed_emails` |
| `--message FILE` | 一个提交说明文件，每一行都扫，`#` 开头的也算 |
| `--as-committed OUT` | 和 `--message` 一起用，给 commit-msg 钩子：只扫 git 在钩子之后清理完会留下的内容，并把它写进 OUT（写不进去是退出码 2）。没开编辑器（`GIT_EDITOR=:`），或 `commit.cleanup` 是 `verbatim`、`whitespace` 时，留下的是每一行。`strip`（开编辑器时的默认）去掉以注释字符串（`core.commentChar` 或 `core.commentString`，默认 `#`）开头的行和剪刀线及其后的内容；`scissors` 只去掉剪刀线及其后的内容。注释字符串是 `auto`，或 git 读不出配置时，留下每一行 |
| `--rules FILE` | 换用另一份公开规则 |
| `--no-private` | 不加载私有规则 |
| `--require-private` | 没有加载到非空的私有规则就失败 |
| `--source-labels` | 在暂存、未暂存、未跟踪和分支的命中前加上来源标签 |
| `--json` | 在标准输出打印脱敏的 JSON 报告 |
| `--clone-mode` | 打印 `maintainer` 或 `contributor` 然后退出；hook 按这个答案行事 |
| `--redact-stream` | 从标准输入读行，把敏感路径脱敏后打印 |

克隆模式：`git config genops.mode` 的值是 `maintainer`（大小写不限），或设了 `AGENT_GENOPS_REQUIRE_PRIVATE=1`，就是 `maintainer`；值是 `contributor` 或没设，是 `contributor`；其他值扫描器一律拒绝（exit 2），所以每个 hook 都拒绝。

退出码：`0` 干净，`1` 有发现，`2` 用法错误或内部错误。位置写法见上面的英文部分，图片一律报第 1 行。宁可误报也不漏报：读不了或解不开的文件，本身就算一条发现。

#### 规则

| 规则 id | 拦截内容 |
| --- | --- |
| `lan_ip` | 私有、CGNAT（100.64/10）和链路本地的 IPv4；IPv6 唯一本地和链路本地地址 |
| `ipv4_address` | 其他任何点分 IPv4；文档专用网段放行，完整的 Python wheel 文件名（`<name>-<version>-<python tag>-<abi tag>-<platform tag>.whl`，可带构建号）里的四段版本号也放行 |
| `home_path` | `/Users/<name>`、`/home/<name>`、`~<name>/`；`you`、`user`、`me`、`example`、`runner`、`shared` 这类占位名放行 |
| `windows_user_path` | `X:\Users\<name>`；`Public`、`Default` 和占位名放行 |
| `email` | 所有邮箱，noreply、`@example.com/org/net` 和 `git@github.com` 除外 |
| `credential_shape` | GitHub、Anthropic、OpenAI 风格、Hugging Face、AWS、Slack、Google 的密钥，私钥头，JWT，以及“密钥名 = 长令牌值”的赋值 |
| `mac_address` | 用 `:` 或 `-` 连接的六组十六进制 |
| `tunnel_host` | ts.net、trycloudflare.com、cfargotunnel.com、ngrok 下的主机名 |
| `lan_hostname` | `<name>.local`、`.lan`、`.internal`、`.home.arpa` |
| `generation_metadata` | PNG 文本块 `prompt`、`workflow`、`parameters`、`Comment`、`Description`，或 ComfyUI 节点图；JPEG、WEBP、GIF、WOFF2 查原始字节 |
| `binary_not_allowed` | 含 NUL 字节、后缀又不在 `allowed_binary_suffixes` 里的文件；规则仍按原始字节读它，不是合法 UTF-8 的文件也一样 |
| `image_header` | 带图片后缀、开头却不是该格式文件头的文件（PNG 签名、JPEG `FF D8 FF`、`GIF87a`/`GIF89a`、`RIFF`…`WEBP`、ICO `00 00 01 00`） |
| `font_format` | 不是合格 WOFF2 字体的 `.woff2` 文件。合格的字体每个字节都有着落：开头是 `wOF2`，文件头里的长度等于文件大小，元数据块和私有数据块为空，表目录加压缩数据正好到文件末尾（最多补 3 个零字节凑成 4 的倍数）；字体合集不收 |
| `undecodable` | 不是合法 UTF-8 的文件，按自己的编码（提交的 `encoding` 头；commit-msg 钩子看 `i18n.commitEncoding`；都没有就是 UTF-8）解不开的提交说明，或读不了、解析不了的文件、PNG 数据块、git 对象 |

作者、提交者和标签者的邮箱（`--identity`、`--history`）要过更严的一关：只有匹配 `allowed_emails` 的才放行。

#### 私有规则

你自己的规则（姓名、账号、机器名）放在仓库之外的 `~/.config/agent-genops/private_rules.json`，也可以用环境变量 `AGENT_GENOPS_PRIVATE_RULES` 指向别的文件。格式与 `tools/privacy_rules.json` 相同，各个列表接在公开规则后面。stderr 上会有一行告诉你加载了多少条私有规则。在维护者的克隆里（`git config genops.mode maintainer`，或 `AGENT_GENOPS_REQUIRE_PRIVATE=1`），这个文件缺失、为空或损坏时，hook 和 `./check` 会报错退出（退出码 2）。上面英文部分有一个完整的示例。

`version` 必填，`note` 是会被忽略的备注；其余未知的键一律报错，免得拼错键名悄悄丢掉规则。`flags` 可省略（只支持 `i`）；`suffixes` 可以把一条规则限定在某些文件类型上，例如 `[".md"]`。`except` 可以让一段文字不受这一条规则约束：写一个恰好带一个分组的正则，只有分组匹配到的部分放行。每行匹配之前，`allow_literals` 里的每一项（按整词匹配，所以 `0.0.0.0` 不会遮住更长的地址）和 `allow_patterns` 的每处命中，都会被替换成等长的空格。遇到误报，往这两处加条目，不要去削弱公开规则。

#### 局限

- 只做模式匹配：base64、URL 编码、被拆开的值都不会解码。
- 工作流策略（`tools/workflow_policy.py`）最多解四轮百分号编码，第五轮还会变的字符串直接拒绝（`over_encoded`）；它不解 HTML 实体。
- 文件名和 ref 名也按同一套规则检查，命中的名字以脱敏别名输出。不检查像素数据，所以提交图片前要按原大看一遍。
- PNG 的文本块（`tEXt`、`zTXt`、`iTXt`）会解码后读，除像素块（`IDAT`、`fdAT`）以外的其他块也按原始字节读；像素块里的字节不参与规则匹配。
- 下划线紧贴在主机名开头的写法（如 Markdown 强调写成的 `_name.local_`）不会被 `lan_hostname` 规则抓到。
- JPEG、WEBP、GIF、WOFF2 按原始字节扫描，较大的文件偶尔会碰巧触发规则。
- WOFF2 字体的表是压缩的，不会解开，所以字形和名称表（作者、版权、版本）都没有读。提交字体前先看一眼名称表。
- 浅克隆上 `--history` 会直接报错退出（退出码 2），先执行 `git fetch --unshallow`。
- commit-msg 钩子看不到命令行上的 `--cleanup`。编辑器式提交加 `--cleanup=verbatim` 或 `--cleanup=whitespace` 时，git 的注释行会进提交，钩子不扫它们；推送前的扫描读存下来的提交对象，照样会拦。
- 钩子也看不到 `-v`。`strip` 下它把剪刀线当成 git 加的，不扫其后的内容，而没带 `-v` 时 git 会保留这些内容；推送前的扫描同样会拦。`verbatim` 或 `whitespace` 下 `-v` 的 diff 会被扫，尽管 git 会删掉它。

### 第二道扫描：Betterleaks

一次改动必须同时通过两个扫描器。`privacy_scan.py` 管本仓库自己的规则。[Betterleaks](https://github.com/betterleaks/betterleaks) 是离线的密钥扫描器，内置覆盖各家服务商密钥和令牌的规则集，也看熵值。

每台机器装一次：`brew install betterleaks`，或到 https://github.com/betterleaks/betterleaks/releases 下载。`PATH` 上找不到它时 hook 会失败（退出码 3）并说明原因。CI 安装固定的 1.10.1 版并校验 SHA-256。

hook 在隐私扫描之后调用包装脚本：

| Hook | 运行 | 扫描对象 |
| --- | --- | --- |
| `pre-commit` | 先 `ignore-check --index`，再 `staged` | 这次提交新增的内容 |
| `commit-msg` | 先 `ignore-check --index`，再对隐私扫描用 `--as-committed` 写出的内容跑 `message` | 提交说明存下来的样子 |
| `pre-push` | 对每个被推送的 ref 先 `ignore-check <sha>`，再 `rev <sha>` | 被推送的提交和它的历史，加上提交说明和标签说明 |

不带参数手动运行 `pre-push` 时，改跑 `ignore-check HEAD` 和 `history`。CI 跑 `history`，pull request 上还会用 `range` 扫 pull request 自己的提交。

#### 误报

在 Betterleaks 1.10.1 上验证过：

- 在同一行的注释里写 `betterleaks:allow`（`gitleaks:allow` 也认）。提交说明里的行同样适用。
- 或者把命中逐行写进仓库根目录的 `.betterleaksignore`。`路径:规则:行号` 对暂存的文件和历史里的每个提交都放行；`提交:路径:规则:行号`（提交取命中那一行里的完整哈希）只对那一个提交放行。ignore 文件要和需要它的改动一起暂存：工作区和提交里的版本不一致时，hook 会拒绝。
- git 当作二进制的内容只认 `.betterleaksignore`；解码后的 PNG 文本块，路径写成 `路径#png-text`。
- 提交对象、标签对象和 ref 直接指向的 blob，要用带对象哈希的写法：`<oid>:.git/commit:规则:行号`、`<oid>:.git/tag:规则:行号`、`<oid>:.git/blob:规则:行号`。
- 改动自己新加的豁免，在 pull request 的 CI 和 `./check release` 里不算数。维护者认可这样的命中时，给 `./check release` 逐条传 `--approve-exemption <提交>:<路径>:<规则>:<行号>`，运行 `--verify-manifest` 时把同样的参数再传一遍。
- 已经推送出去的提交说明里的密钥无法用注释放行，见[万一泄露了](#万一泄露了)。

#### 密钥扫描包装脚本

`secret_scan.sh` 用 `--redact` 运行 Betterleaks，关掉在线验证，始终用 Betterleaks 的默认规则：不加载仓库自己的 Betterleaks 配置，也不用环境变量指定的配置（`BETTERLEAKS_CONFIG`、`GITLEAKS_CONFIG` 及其 `_TOML` 形式会被清掉）。默认配置里按文件名整份跳过的路径预过滤（图片和字体后缀、办公文档、lock 文件、`node_modules` 和 vendor 目录等）换成了什么都不跳过的版本，这些文件和别的文件一样读。一条命中就是一行 `规则 路径:行号 提交`。它接受一个模式：

| 模式 | 扫描对象 |
| --- | --- |
| `staged` | 暂存区；git 当作二进制的内容（含 NUL 字节、非合法 UTF-8 字节、PNG，或 git 读到的任一属性文件里标了 `binary`、`-diff`：`.gitattributes`、`.git/info/attributes`、用户级或系统级的属性文件）Betterleaks 会跳过，这部分会按原始字节、隔离非可打印字节后的视图和解码后的 PNG 文本块（`tEXt`/`zTXt`/`iTXt`）再读一遍，每条命中带稳定的按文件指纹（`路径:规则:行号` 或 `路径#png-text:规则:行号`）；`rev`、`range`、`history` 对各自提交新增或改动的 blob 同样处理并带上提交哈希（`提交:路径:规则:行号`），`files` 对指定文件同样处理 |
| `unstaged` | 工作区里相对暂存区的改动；每个改动文件还会再按 `files` 模式扫一遍，因为 Betterleaks 比对的是暂存区的副本，文件在暂存的同一秒内被改写成同样大小时它会漏掉 |
| `message FILE` | 一个提交说明文件（除非设了 `SECRET_SCAN_IGNORE_ALLOW=1`，否则认同行 `betterleaks:allow`；不读 `.betterleaksignore`） |
| `history` | 所有 ref 可达的对象：每个提交的 diff（合并提交对照第一个父提交）、全部提交说明（`.git/commit`）、逐层展开的每个标签对象（`.git/tag`），以及 ref 直接指向的 tree 或 blob（`.git/blob` 或 tree 内路径） |
| `rev OBJECT` | 一个对象和它能到达的一切，与 `privacy_scan.py --rev` 一致 |
| `range BASE..HEAD` | 一个区间里的提交（合并提交对照第一个父提交）和它们的提交说明 |
| `files FILE...` | 指定的工作区文件，不跟随符号链接（符号链接目标使用 `路径:规则:行号`）。文件头被 Betterleaks 的 dir 模式认成 PDF、ELF、ZIP、gzip、MZ、PNG 等而跳过的文件，会走二次扫描保留原始行号与仓库相对路径 |
| `ignore-check --index` 或 `ignore-check OBJECT` | 工作区里的 `.betterleaksignore` 和 `.gitleaksignore` 必须和暂存区里、或 `OBJECT` 的 tree 里的版本逐字节相同，否则退出码为 1；文件不存在也算一个版本 |

退出码：`0` 干净，`2` 用法错误，`3` 找不到 Betterleaks，其余是命中或 Betterleaks 自己失败。hook 在每次扫描之前先跑 `ignore-check`，所以提交里没有的工作区 ignore 文件，不能用来遮住命中。环境变量（`SECRET_SCAN_IGNORE_PATH`、`SECRET_SCAN_IGNORE_ALLOW=1` 和脱敏相关的几个）写在脚本开头的注释里。

密钥扫描的局限：

- `.betterleaksignore` 里不带路径的 `:规则:行号` 以及不带对象哈希的 `.git/commit:`、`.git/tag:`、`.git/blob:` 条目在任何模式下都不会生效。二进制内容不认行内 `betterleaks:allow` 注释，误报只能用稳定指纹写进 `.betterleaksignore`。
- 除 PNG 文本块（`zTXt` 和开了压缩的 `iTXt`）之外，其他压缩归档格式不会解包（ZIP、gzip 压缩流里的令牌不会被解出）。损坏或超过 64 MiB 解压上限的 PNG 压缩文本块会直接报错拒绝。

### 万一泄露了

推送出去的密钥，默认已经被人拷走了。先吊销或更换，再从文件里删掉，要不要改写历史由维护者决定。用 [`templates/incident-rule.md`](../templates/incident-rule.md) 记下这次事故，并补一条规则，让扫描器下次能抓住同样的形态。
