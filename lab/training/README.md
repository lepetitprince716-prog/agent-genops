English | [中文](#中文)

# Training-set and release checks

Scripts for the steps before and after a LoRA run. The whole line, from material to release, is in the [lora-training skill](../../underlight/skills/lora-training/for-publishing.md). [artfetch](../artfetch/) and [gpt-curator](../gpt-curator/) build the sets these scripts check. Run them from the repository root.

## Training gate

`pretrain_gate.py` refuses a dataset that would waste a run. It checks the image count for the task (style 55, character 20, concept 40, prior override 200), one caption per image, tag or prose caption rules, corrupt files, exact and near duplicates, transparency, extreme strips and sides under 512 px. It also needs an `EYEBALL_AUDIT.json` receipt bound to the SHA-256 of the image set, so a file swapped after the review makes the receipt invalid. Pixel checks need Pillow.

```sh
python3 lab/training/pretrain_gate.py make-eyeball-sheet DATASET --out sheet.jpg
python3 lab/training/pretrain_gate.py sign-eyeball DATASET --reviewer NAME
python3 lab/training/pretrain_gate.py verify DATASET --task style --caption-mode prose
```

## Dataset lakehouse

`dataset_lakehouse.py` keeps image pools in one LanceDB table with DINOv3 and SigLIP2 embeddings. The library part splits images by OKLab lightness, removes semantic duplicates (`SemDeDup`) and picks a varied set with K-Center Greedy. A file marked `REJECTED` stays rejected. `scan-pools` needs only the standard library; `stats` and `mark-eyeball` need `lancedb`.

```sh
python3 lab/training/dataset_lakehouse.py --db DB scan-pools --pool main=IMAGES
python3 lab/training/dataset_lakehouse.py --db DB stats
```

## Civitai card lint

`civitai_card_lint.py` checks the HTML of a Civitai model or version page before it is posted: only tags that Civitai's sanitizer keeps, a Quick Start section, no badge spam or stock phrases, and no two cards with the same opening. Standard library only.

```sh
python3 lab/training/civitai_card_lint.py lint card.html --surface model
python3 lab/training/civitai_card_lint.py lint-jobs JOBS/
```

## Tests

```sh
python3 -B -m unittest tests.test_release_gates
```

## 中文

训练 LoRA 前后各一步用的脚本。从选材到发布的整条线写在 [lora-training 技能](../../underlight/skills/lora-training/for-publishing.md)里，[artfetch](../artfetch/) 和 [gpt-curator](../gpt-curator/) 负责攒出要检查的图集。都从仓库根目录运行。

### 开训门禁

`pretrain_gate.py` 拦下会白跑一趟的数据集。它查图量够不够（画风 55、角色 20、概念 40、覆盖先验 200）、图和标注是否一一对应、标签或自然语言标注的写法、坏图、完全重复和近似重复、透明通道、极端长宽比、短边不足 512 px 的图。还要一份 `EYEBALL_AUDIT.json` 目检回执，回执绑定整套图的 SHA-256，看过之后再换图，回执就作废。查像素要装 Pillow。

```sh
python3 lab/training/pretrain_gate.py make-eyeball-sheet DATASET --out sheet.jpg
python3 lab/training/pretrain_gate.py sign-eyeball DATASET --reviewer NAME
python3 lab/training/pretrain_gate.py verify DATASET --task style --caption-mode prose
```

### 图库

`dataset_lakehouse.py` 把各个图池存进一张 LanceDB 表，带 DINOv3 和 SigLIP2 向量。库函数按 OKLab 明度分区、去掉语义重复（`SemDeDup`），再用 K-Center Greedy 挑出差异大的一批。标成 `REJECTED` 的图不会再翻案。`scan-pools` 只用标准库，`stats` 和 `mark-eyeball` 要装 `lancedb`。

```sh
python3 lab/training/dataset_lakehouse.py --db DB scan-pools --pool main=IMAGES
python3 lab/training/dataset_lakehouse.py --db DB stats
```

### Civitai 页面检查

`civitai_card_lint.py` 在发布前检查 Civitai 模型页或版本页的 HTML：只留 Civitai 清洗后还在的标签，要有 Quick Start 一节，不许堆徽章和套话，几张卡片的开头也不能一样。只用标准库。

```sh
python3 lab/training/civitai_card_lint.py lint card.html --surface model
python3 lab/training/civitai_card_lint.py lint-jobs JOBS/
```

### 测试

```sh
python3 -B -m unittest tests.test_release_gates
```
