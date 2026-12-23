# SnapGene 蛋白质双序列比对 · Protein Alignment Studio

本地运行的蛋白质双序列全局比对与分析工具，提供**现代化 Web 图形界面（Protein Alignment Studio）**与命令行脚本。支持 Needleman-Wunsch 全局比对（BLOSUM62）、交互式彩色比对视图、参考位点映射、随机打乱置换检验分布图，以及中文彩色 `report.pdf`、Clustal `.aln`、`results.json` 与 `.zip` 一键打包导出。

所有计算均在**本地完成**，序列数据不会上传至任何远端服务器。仓库只包含代码与虚构示例，不包含 SnapGene、MUSCLE、字体、授权密钥或研究数据。

---

## 1. 快速启动 Web 界面

推荐使用 **Python 3.12**。

### 方式一：使用 `venv` + `pip`

```bash
python3.12 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install -r requirements-web.txt
python web_app.py
```

### 方式二：使用 `uv`（更快）

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements-web.txt
.venv/bin/python web_app.py
```

启动后会自动打开浏览器访问 `http://127.0.0.1:8000`。常用启动参数：

```bash
python web_app.py --port 8080          # 指定端口
python web_app.py --host 0.0.0.0       # 允许局域网内访问
python web_app.py --no-browser         # 启动时不自动弹出浏览器
```

---

## 2. Web 界面使用指引

### 第一步：输入两条蛋白质序列
- **参考序列 A（Reference）**与**待比较序列 B（Target）**均支持：
  - 直接拖拽或点击「选择文件」导入 `.fasta` / `.fa` / `.faa` / `.txt`；
  - 直接在文本框中粘贴 FASTA 或纯氨基酸序列（无 `>` 标题时会自动补全）；
  - 点击右上角 **「载入示例序列」** 可一键载入内置示例（`demo-a.fasta`、`demo-b.fasta` 与示例位点）立即体验；
  - 点击 **「交换 A / B」** 可快速对调参考与目标序列。
- 界面会实时校验序列格式并显示序列名与长度：接受 **20 种标准氨基酸**（无空位），自动拦截空序列、未知符号、终止符及仅含 `A/C/G/T` 的疑似 DNA 序列。

### 第二步：设置核心参数
- **标记参考位点**：输入参考序列 A 上要重点关注的残基编号（从 1 开始，逗号或空格分隔，例如 `8, 16, 28`），可留空。
- **随机打乱对照次数**：使用 NumPy PCG64 固定 A、随机打乱 B 后重复全局比对（提供 `关闭 / 99 / 199 / 999` 快捷档位，也可自定义 `0 ~ 10000`）。
- **随机种子**：默认 `103`，保证置换检验结果可复现。

### 第三步：可选高级选项（折叠面板）
按需展开 **「高级选项」**，支持以下扩展功能：
- **PDF 报告结果解读**：填写简短的中文亲缘性或位点说明（最多 260 字 / 3 行，带实时计数），将自动排版写入 `report.pdf` 首页。
- **导入 SnapGene `.praln`**：上传 SnapGene 6.0.2 导出的单对全局比对原生文件（BLOSUM62、空位开启 10、延伸 1）。
- **导入已比对 FASTA**：当原生 `.praln` 格式不兼容、序列短于 40 aa 或两条序列完全相同时，可上传同参数含空位双序列 FASTA 替代 `.praln`。
- **本地 MUSCLE 3.x 交叉核验**：填入本机受信任的 MUSCLE 3.x 可执行文件路径（如 SnapGene 安装目录下的 `Tools/muscle/muscle.exe`），同时生成两套比对并展示对比表。
- **PDF 中文字体**：默认自动探测本机中文字体（macOS / Windows / Linux 常见系统字体），也可手动指定 `.ttf` / `.ttc` 路径；未找到时回退为内置 `STSong-Light`。

### 第四步：查看结果与导出报告
点击 **「开始全局比对」** 后，页面下方将呈现完整分析面板：
1. **指标概览卡片**：展示全长一致性（Identity）、相似性（Similarity）、不含空位一致性、空位比例、A/B 覆盖率、最长连续相同区段及随机对照经验 P 值。
2. **交互式序列比对视图**：
   - 配色与导出 PDF 保持一致：黄色为完全相同，浅青为 BLOSUM62 正分相似替换，灰色为空位，蓝色底线与标签标记所选参考位点；
   - 支持切换每行 **40 / 60 / 80 列**；
   - 支持输入**基序（如 `WQK`）或列号**快速搜索跳转；
   - 悬停或点击任意残基，顶部状态栏实时显示该列编号、A/B 原序列残基编号与 BLOSUM62 得分。
3. **参考位点映射表**：列出所有标记位点对应的比对列、目标 B 残基及保守状态，**点击任意行可直接在上方比对视图中高亮定位**。
4. **随机打乱对照分布图**：以直方图展示随机对照得分分布、均值 ± 标准差与观测全局得分参考线。
5. **一键预览与下载**：顶部工具栏支持新标签页**在线预览 `report.pdf`**，以及单独下载 `report.pdf`、`global.aln`、`muscle.aln`、`results.json` 或一键**打包下载全部文件（`.zip`）**。

---

## 3. 输出文件与指标说明

| 文件 | 用途 |
| --- | --- |
| `report.pdf` | 中文彩色比对报告：首页汇总，后续每页最多 420 列（黄=相同，浅青=正分替换，灰=空位，蓝线=参考位点） |
| `global.aln` | Clustal 格式的全局比对，A 和 B 对应输入顺序 |
| `muscle.aln` | 启用本地 MUSCLE 3.x 时生成的 Clustal 比对 |
| `global.praln` | 仅在导入受支持的 SnapGene 原生文件时保留副本 |
| `results.json` | 输入名称、各方法统计、覆盖率、最长连续匹配、位点映射与随机检验详情 |

- **一致性与相似性分母**：均以全部比对列为分母；相似性统计 BLOSUM62 得分 `> 0` 的列（包含完全相同的残基）。`ungapped_identity` 只统计双方都有残基的列，`coverage` 为该列数分别除以 A、B 原始长度。
- **位点编号**：参考位点基于输入 A 的原始序列从 1 开始编号；若对应目标 B 为空位则显示为 `null` / 空位。
- **随机对照经验 P 值**：计算方式为 `（达到或超过原始得分的次数 + 1）/（重复次数 + 1）`，用于检验固定氨基酸组成下随机排列能否产生同等得分。两条序列不能单独作为最近亲关系或底物特异性的充分证据。

---

## 4. 命令行使用与测试

如果你需要批量脚本调用或配合 Codex Skill 使用，原有命令行接口 [align.py](align.py) 保持 100% 兼容：

```bash
python align.py demo-a.fasta demo-b.fasta --out demo-result --sites 8 16 28 --shuffle 99
```

运行全部单元测试（核心比对 + Web API 端到端测试）：

```bash
.venv/bin/python -m unittest discover -v
```

方法参考见 [MUSCLE 原始论文](https://doi.org/10.1093/nar/gkh340) 和 [Pearson 的序列同源性判读综述](https://pmc.ncbi.nlm.nih.gov/articles/PMC3820096/)。
