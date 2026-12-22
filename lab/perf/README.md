English | [中文](#中文)

# Speed measurements

Scripts behind the [Performance](../../docs/en/07-performance.md) and [Debugging](../../docs/en/05-debugging.md) pages. Run them from the repository root. Raw numbers from past runs are in [`lab/benchmarks/`](../benchmarks/).

- [`kernel_classes.py`](kernel_classes.py): splits a profiled render's GPU kernels by tensor-core accumulator type and bounds what a GeForce FP32-accumulate unlock could gain. Standard library only.
- [`gemm_probe.py`](gemm_probe.py): times a model's linear-layer GEMMs per kernel and accumulator under sustained load, with the GPU clock and power. Needs CUDA and torch.
- [`safetensors_prot_read.py`](safetensors_prot_read.py): maps `.safetensors` checkpoints with `MAP_SHARED | PROT_READ` (`ACCESS_READ` on Windows), checks Linux `/proc/self/maps` (`r--s`) and `RssAnon` to prevent copy-on-write RSS bloat and on-disk corruption on unified-memory boxes, and guards PyTorch tensors against in-place writes when `torch` is installed.
- [`comfy_ab_harness.py`](comfy_ab_harness.py): runs interleaved `A-B-A` or `ABBA` ComfyUI benchmarks with warm-up discard, `nvidia-smi` clock/power/throttle sampling, median/IQR summaries, JSONL output, and a fail-closed `--strict-cache` check against cached samplers or asymmetric encoder caching. Standard library only.

## Kernel classes

`kernel_classes.py` answers one question: if the half-rate cap on FP32-accumulate tensor math were lifted, how much faster could this render get? The method and the Box B results are on [the performance page](../../docs/en/07-performance.md#bounding-a-speed-up-you-cannot-run).

### Run

Trace one warm render with CUDA activity:

```python
with torch.profiler.profile(activities=[torch.profiler.ProfilerActivity.CUDA]) as prof:
    render_once()
prof.export_chrome_trace("render.json")
```

```sh
python3 lab/perf/kernel_classes.py render.json --seconds 9.89
python3 lab/perf/kernel_classes.py render.json --seconds 9.89 --off render_fp32acc.json
```

| Flag | Does |
| --- | --- |
| `--seconds T` | the render's timed median. Without it T is the kernel total, which runs a little short of wall time, so the ceiling comes out high |
| `--off TRACE` | the same render traced with FP16 accumulation switched off; adds the s measured on this card |
| `--s S` | a speed-up for the class-A kernels, repeatable; default 1.7 and 2.0 |
| `--lenient` | list kernels no rule matches as class U instead of stopping |
| `--json OUT` | also write the classes, ceilings and every kernel row |

The output gives seconds and share per class, one ceiling per s, and a review list: every A, B and U kernel, plus each C kernel whose name looks like matrix or attention work. Read that list before trusting a ceiling. Exit status: `0` done, `2` usage error, unreadable trace, or kernels no rule matches.

### Rules and limits

- The first match in `RULES` wins. SageAttention's FP8 kernel and comfy-kitchen's CUTLASS GEMMs are decided by a template argument.
- A kernel no rule matches stops the run. Add a rule, or pass `--lenient`; each ceiling is then a range, with U counted as C at the low end and as A at the high end.
- The rules were checked by hand on SDXL, Anima, Qwen-Image 2.1 and MOSS-Image renders under ComfyUI 0.42.1 with torch 2.10.0+cu130 on Windows, where template kernels appear with mangled names. Other stacks, torch.compile output and other attention libraries will need rules of their own.
- It bounds; it does not measure. Convolution and attention are assumed to gain the same s as GEMMs.
- The comfy-kitchen INT8 attention kernel is placed in class B from its name; its source was not read.

## GEMM probe

`gemm_probe.py` times each layer shape with cuBLAS and cuBLASLt at both accumulator types and with a Triton matmul that accumulates in FP16. Each variant runs for `--seconds` (default 2) while nvidia-smi is sampled, so the clock, power and power-cap share are measured under load. It also reports the error against an FP32 product and the kernel names. Needs a CUDA GPU, torch 2.7 or later, nvidia-smi on the PATH, and triton for the Triton variant (`--no-triton` skips it).

```sh
python3 lab/perf/gemm_probe.py                     # the four layers of a 3072-wide DiT block, M = 4352
python3 lab/perf/gemm_probe.py --shape qkv=3072,9216 --m 4352 --m 4160 --out gemm.jsonl
```

- One line per variant on stdout; `--out` appends one JSON record per variant.
- The relative error tells the accumulator: about 3e-3 with FP16 accumulation and 2e-4 with FP32 at K = 3072 for these operands.
- Efficiency is reported on GeForce Ada (SM 8.9) only: TFLOPS against the dense peak at the median sampled clock, 1024 FLOPs per SM per clock with FP16 accumulation and 512 with FP32. A median clock can put a value near 1.0 slightly above it.
- `--smi-index` picks the nvidia-smi GPU; on a multi-GPU box make it match the device torch uses.
- Run it with the GPU otherwise idle: another process on the card changes the clock and the result.
- Run on Box B (RTX 4060 Ti, Windows, torch 2.10.0+cu130, Triton 3.8.0) on 2026-10-29; not run on other cards.

## Read-only safetensors mmap

`safetensors_prot_read.py` maps `.safetensors` and `.sft` checkpoints with `MAP_SHARED | PROT_READ` on POSIX (`ACCESS_READ` on Windows). On unified-memory Linux boxes (`UMA Box`), default `MAP_PRIVATE` (`ACCESS_COPY`) mappings duplicate pages into anonymous memory during CUDA host-to-device copies (`+4.0 GiB RssAnon` measured on a 4 GiB copy vs `+0.02 GiB RssAnon` under `PROT_READ`), while writable `MAP_SHARED` risks silent on-disk checkpoint corruption if a node patches weights in place.

```sh
python3 lab/perf/safetensors_prot_read.py model.safetensors --touch --json
python3 lab/perf/safetensors_prot_read.py model.safetensors --verify-maps --load-torch
```

- Works with the Python standard library alone for header validation, read-only `memoryview` slicing, and Linux `/proc/self/maps` (`r--s`) plus `/proc/self/status` (`RssAnon`, `RssFile`) checks.
- When `torch` is installed, `load_safetensors_prot_read()` wraps CPU tensors in `ReadOnlyMmapTensor` (`__torch_dispatch__`), raising `ProtReadWriteError` on any mutating op (`add_`, `zero_`, `copy_`, `out=`, and views) instead of crashing the process with `SIGSEGV`. Call `copy_on_patch(t)` or `.clone()` before an intentional weight mutation.
- Exit status: `0` clean, `1` `/proc/self/maps` permission or write-guard failure, `2` usage or corrupt header error.

## ComfyUI A/B harness

`comfy_ab_harness.py` runs interleaved `A-B-A` or `ABBA` benchmarks against a ComfyUI HTTP endpoint using the standard library alone. It submits graphs without a `client_id` (see [05-debugging.md](../../docs/en/05-debugging.md#rules-for-silent-failures)), discards `--warmup` runs per arm, polls `nvidia-smi` in the background when available, prints median and IQR execution times, and writes JSONL records.

```sh
python3 lab/perf/comfy_ab_harness.py --control ctl.json --candidate cand.json \
  --order aba --a2-seed-offset 100000 --strict-cache --out ab.jsonl
python3 lab/perf/comfy_ab_harness.py --control ctl.json --candidate cand.json --off off.json \
  --order abba --seed 1001 --seed 1002 --seed 1003 --strict-cache
```

- `--strict-cache` fails closed (exit `1`) if ComfyUI's `/history` messages show a cached sampler node (catching the `0.07 s` full-graph cache hit when `A_2` repeats `A_1` with the same seed) or asymmetric text-encoder caching across arms (`~1.4 s` uncached `CLIPTextEncode` on one arm against a cached encoder on the other).
- In `aba` mode, `--a2-seed-offset 100000` keeps `A_1` and `B` on identical seeds for pixel/latent gates while giving `A_2` distinct seeds so the sampler always executes. `abba` alternates arm order across seeds without repeating `(arm, seed)`.
- Exit status: `0` clean, `1` `--strict-cache` integrity failure, `2` usage or HTTP/runtime error.

## 中文

[性能](../../docs/zh/07-performance.md)和[调试](../../docs/zh/05-debugging.md)两篇用到的脚本，都从仓库根目录运行。以往测速的原始数据在 [`lab/benchmarks/`](../benchmarks/)。

- [`kernel_classes.py`](kernel_classes.py)：把一张图剖析出的 GPU 内核按张量核累加类型分类，估出 GeForce 的 FP32 累加解锁最多能快多少。只用标准库。
- [`gemm_probe.py`](gemm_probe.py)：持续满载下，按内核和累加类型给模型线性层的矩阵乘计时，同时记下 GPU 频率和功耗。要 CUDA 和 torch。
- [`safetensors_prot_read.py`](safetensors_prot_read.py)：用 `MAP_SHARED | PROT_READ`（Windows 上用 `ACCESS_READ`）映射 `.safetensors` 权重，核验 Linux `/proc/self/maps`（`r--s`）与 `RssAnon`，在统一内存机器上消除写时复制内存膨胀，并挡住磁盘静默写坏；装了 `torch` 时启用 `ReadOnlyMmapTensor` 原地写入拦截。
- [`comfy_ab_harness.py`](comfy_ab_harness.py)：用标准库驱动 ComfyUI `A-B-A` / `ABBA` 交替测速，支持丢弃预热轮、后台采样 `nvidia-smi` 频率与功耗墙占比、输出中位数与 IQR 及 JSONL，并通过 `--strict-cache` 拦截采样器命中缓存或文本编码器非对称缓存。

### 内核分类

`kernel_classes.py` 只回答一个问题：要是 FP32 累加的张量运算不再限半速，这张图最多能快多少？方法和 Box B 上的结果写在[性能那一页](../../docs/zh/07-performance.md#跑不了的提速怎么估上限)。

#### 用法

热态剖析一张图，只录 CUDA 活动：

```python
with torch.profiler.profile(activities=[torch.profiler.ProfilerActivity.CUDA]) as prof:
    render_once()
prof.export_chrome_trace("render.json")
```

```sh
python3 lab/perf/kernel_classes.py render.json --seconds 9.89
python3 lab/perf/kernel_classes.py render.json --seconds 9.89 --off render_fp32acc.json
```

| 参数 | 作用 |
| --- | --- |
| `--seconds T` | 这张图的计时中位数。不给就拿内核总时间当 T，它比墙钟时间略短，算出的上限会偏高 |
| `--off TRACE` | 同一张图关掉 FP16 累加后的剖析，用来算本卡实测的 s |
| `--s S` | A 类内核的加速倍数，可以给多个；默认 1.7 和 2.0 |
| `--lenient` | 对不上规则的内核归为 U 类，不直接退出 |
| `--json OUT` | 另外把分类、上限和每个内核写成 JSON |

输出是每类的秒数和占比、每个 s 对应的上限，以及一份待核清单：所有 A、B、U 类内核，加上名字像矩阵乘或注意力的 C 类内核。信上限之前先把这份清单过一遍。退出码：`0` 完成，`2` 用法错误、剖析文件读不了，或者有内核对不上规则。

#### 规则与局限

- `RULES` 里第一条命中的规则说了算。SageAttention 的 FP8 内核和 comfy-kitchen 的 CUTLASS 矩阵乘要看模板参数。
- 对不上规则的内核会让程序停下。要么补一条规则，要么加 `--lenient`；这时每个上限都给一个区间，U 类当 C 类算是下沿，当 A 类算是上沿。
- 规则是在 Windows 上、ComfyUI 0.42.1 加 torch 2.10.0+cu130 跑 SDXL、Anima、Qwen-Image 2.1 和 MOSS-Image 时逐个人工核过的，那里模板内核报的是修饰过的名字。换了环境、用 torch.compile 或别的注意力库，都得自己补规则。
- 它只估上限，不实测。卷积和注意力按矩阵乘的 s 算。
- comfy-kitchen 的 INT8 注意力内核是按名字归进 B 类的，源码没读。

### 矩阵乘探针

`gemm_probe.py` 对每个层形状分别用 cuBLAS 和 cuBLASLt 的两种累加，外加一个 FP16 累加的 Triton 矩阵乘计时。每种做法连续跑 `--seconds` 秒（默认 2），期间采样 nvidia-smi，所以频率、功耗和顶墙比例都是满载时量的。它还报和 FP32 乘积比的误差，以及内核名。要 CUDA 显卡、torch 2.7 以上、PATH 里有 nvidia-smi；Triton 那一档要装 triton（`--no-triton` 跳过）。

```sh
python3 lab/perf/gemm_probe.py                     # 3072 宽 DiT 块的四个层，M = 4352
python3 lab/perf/gemm_probe.py --shape qkv=3072,9216 --m 4352 --m 4160 --out gemm.jsonl
```

- 每种做法在标准输出打一行；`--out` 每种做法追加一条 JSON。
- 看相对误差就知道用的哪种累加：这组操作数在 K = 3072 时，FP16 累加约 3e-3，FP32 累加约 2e-4。
- 只有 GeForce Ada（SM 8.9）报效率：TFLOPS 除以按采样频率中位数算的稠密峰值，FP16 累加每个 SM 每周期 1024 次浮点运算，FP32 累加 512 次。频率取的是中位数，接近 1.0 的值可能略超过 1。
- `--smi-index` 选 nvidia-smi 里的哪块卡；多卡机器上要和 torch 用的那块对上。
- 跑的时候卡上别有别的活：别的进程会改变频率，也改变结果。
- 2026-10-29 在 Box B（RTX 4060 Ti，Windows，torch 2.10.0+cu130，Triton 3.8.0）上跑过；别的卡没跑过。

### 只读共享权重映射

`safetensors_prot_read.py` 在 POSIX 上固定以 `MAP_SHARED | PROT_READ` 映射 `.safetensors` 与 `.sft` 文件（Windows 上走 `ACCESS_READ`）。在统一内存 Linux 机器（`UMA Box`）上，默认的 `MAP_PRIVATE`（`ACCESS_COPY`）在向 CUDA 拷贝 4 GiB 权重时会触发写时复制，额外多出 `+4.0 GiB RssAnon`（换成 `PROT_READ` 后只有 `+0.02 GiB RssAnon`）；而带写权限的 `MAP_SHARED` 一旦碰到节点原地改权重，就会把磁盘上的 `.safetensors` 原文件静默改坏。

```sh
python3 lab/perf/safetensors_prot_read.py model.safetensors --touch --json
python3 lab/perf/safetensors_prot_read.py model.safetensors --verify-maps --load-torch
```

- 不装 `torch` 也能独立运行，用标准库校验文件头、返回只读 `memoryview` 切片，并在 Linux 上核对 `/proc/self/maps`（严格要求 `r--s`）与 `/proc/self/status`（`RssAnon`、`RssFile`）。
- 环境里有 `torch` 时，`load_safetensors_prot_read()` 把 CPU 张量包进 `ReadOnlyMmapTensor`，拦截所有原地写算子（`add_`、`zero_`、`copy_`、`out=` 以及视图与转置别名）并抛出 `ProtReadWriteError`，避免触发不可恢复的 `SIGSEGV`。确实需要打补丁时先调 `copy_on_patch(t)` 或 `.clone()`。
- 退出码：`0` 正常，`1` 映射权限或写保护校验失败，`2` 参数错误或文件头损坏。

### ComfyUI 交替基准测试器

`comfy_ab_harness.py` 只依赖标准库，向 ComfyUI HTTP 接口提交配对的 API 图谱（`--control`、`--candidate` 及可选 `--off`），不带 `client_id`（见 [05-debugging.md](../../docs/zh/05-debugging.md#静默出错的规则)），自动丢弃各臂预热轮，按 `aba` 或 `abba` 交替执行，在后台采样 `nvidia-smi` 频率、功耗与功耗墙占比，汇总中位数与四分位距（IQR），并写出 JSONL。

```sh
python3 lab/perf/comfy_ab_harness.py --control ctl.json --candidate cand.json \
  --order aba --a2-seed-offset 100000 --strict-cache --out ab.jsonl
python3 lab/perf/comfy_ab_harness.py --control ctl.json --candidate cand.json --off off.json \
  --order abba --seed 1001 --seed 1002 --seed 1003 --strict-cache
```

- `--strict-cache` 遇到两类失真直接报错退出（退出码 `1`）：采样器命中执行缓存（例如 `A_2` 跟 `A_1` 用同一组 seed，直接走缓存返回 `0.07 s`），或文本编码器在各臂之间非对称命中缓存（一侧冷跑 `CLIPTextEncode` 多花约 `1.4 s`，另一侧直接读缓存）。
- `aba` 模式下加 `--a2-seed-offset 100000`，既能让 `A_1` 跟 `B` 保持同种子做画质与潜变量比对，又能保证 `A_2` 真跑采样器；`abba` 模式跨种子正反交替各臂顺序，不重复提交同一对 `(arm, seed)`。
- 退出码：`0` 正常，`1` 触发 `--strict-cache` 缓存失真拦截，`2` 参数或接口运行报错。
