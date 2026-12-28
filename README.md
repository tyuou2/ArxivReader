# arXiv Reader · 研究主题版

按研究主题阅读每天的 arXiv 新论文。当前配置关注 **LLM、Agent、Graph、Graph + LLM 和 Graph + Agent**。你可以在 [在线阅读站](https://arxiv.linxii.top) 浏览论文，也可以自行部署并配置感兴趣的主题。

本版本由 [林夕夕（tyuou2）](https://github.com/tyuou2) 基于 [Axi（Axi404）的 ArxivReader](https://github.com/Axi404/ArxivReader) 修改并独立维护。感谢 Axi 和上游贡献者提供论文抓取、翻译、调度和阅读界面。上游站点为 [paper.axi404.top](https://paper.axi404.top)。

## 本版本的主要改动

- **主题筛选**：用 arXiv 官方分类确定抓取范围，再按标题和摘要中的关键词筛选论文。只翻译匹配论文的标题和摘要。修改配置中的 `topic_keywords` 和 `topics` 即可调整主题。
- **按主题阅读**：首页归档中的 G+L 和 G+A 分别代表 Graph + LLM 和 Graph + Agent。每日页将各主题排在同一页，点击右侧目录即可跳转。一篇论文可以属于多个主题，因此各主题数量之和可能大于去重后的论文总数。
- **加载与部署**：每日处理完成后主动刷新首页论文总数缓存。首页和每日页增加了适配浅色与深色主题的加载动画。服务器可定时检查前端更新并保留上一版备份。

## 工作方式

- **抓取**：直接解析 arXiv 的列表页 `https://arxiv.org/list/<分类>/new`。列表页上已经有标题、作者、Comments、主类和摘要，一个分类请求一次，四个分类几秒钟就抓完，不再逐篇打开 abs 页。每个分类会和页头写的数量对照，对不上就在日志里报警。列表页上缺标题或摘要的条目（很少见）才回退去请求 abs 页。
- **新提交和 cross-list**：除了新提交，也可以收 cross-list（主类在别的分类、同时挂到这个分类的论文），见 `arxiv.include_cross_lists`。数据里每篇论文都标了它在这个分类里是 `new` 还是 `cross`。
- **调度**：守护进程在 arXiv 预计公告的时间（美东 20:00，周日到周四；列表页上的日期是第二天）之后，每隔 `poll_interval_minutes` 分钟看一次列表页，出了新的公告日就处理，处理完就等下一次公告。公告推迟、两天合并公告、周末和节假日都不用单独处理。
- **兜底**：arXiv 的列表页偶尔会在上一天停好几个小时（2026-11-10、11-13、11-17 都卡到了下午），这时 abs 页和 OAI-PMH 已经有了当天的论文。预计公告时间过了 `fallback_after_minutes`（默认 3 小时）列表页还没更新，就改从 OAI-PMH（`oaipmh.arxiv.org/oai`，`metadataPrefix=arXivRaw`）拼当天的列表：arXiv 的编号是公告时按顺序分的，所以从上一个公告日的最大编号往后、按每个 datestamp 上单版本记录的最大编号切出每一天（被 hold 了几个月的论文、公告以后又换了版本的论文都能分对；改了元数据的老论文编号是旧的，不会混进来），细节见 `oai.py`。11-13、11-16、11-17 三天和列表页逐篇对过，新提交一篇不差，只缺编号在前一天之前、这次新 cross-list 进来的老论文（一天一篇左右）。同一天的条数要连续两次兜底（间隔 `fallback_interval_minutes`）都一样才处理；新提交少于 `fallback_min_papers` 的日子当作没有公告（节假日）。OAI 是一批一批索引的，条数不变也可能还缺这一批最后一截（11-18 就缺了编号最大的 26 篇），所以还有三道补救：
  - 处理之前，用 abs 页的 200 和 404 二分出这一批最大的编号，再用 GetRecord 查 OAI 上有没有它；没有就再等，最多等两次兜底，之后先处理。
  - 处理以后、列表页恢复之前，每隔 `fallback_interval_minutes` 再取一次 OAI，这几天多出来的论文并进去（只翻译新的；OAI 这次反而少了论文的话不动）。
  - 列表页恢复到这一天时，再用列表页把这一天过一遍（翻译直接复用），补上 cross-list。列表页要是直接跳到了后面的日子，先把 OAI 拼的那几天最后补拉一次，再从 OAI 补上被跳过的公告日，最后处理新的一天。每天的 `status.source` 记着这一天是从列表页（`listing`）还是从 OAI（`oai`）来的。
- **断点续跑**：每个公告日的状态（抓取、翻译）写在 `data/daily/<日期>.json` 的 `status` 里，最近处理完的日期记在 `data/state.json`。中途挂掉或者服务重启，下一次会接着做。

## 🚀 快速开始

### 1. 环境要求

- Python 3.10+
- 翻译需要兼容 OpenAI 接口的模型服务和 API Key，试跑可使用 `--no-llm`
- 本地开发或构建前端需要 Node.js 和 pnpm

### 2. 安装

```bash
# 克隆项目
git clone https://github.com/tyuou2/ArxivReader.git
cd ArxivReader

# 安装依赖
pip install -r requirements.txt

# 或者使用 setup.py 安装
pip install -e .
```

### 3. 配置

复制 `config/config.example.yaml` 为 `config/config.yaml`，填入模型 API 凭据并调整抓取来源和主题。`arxiv.categories` 是从 arXiv 抓取的官方来源分类；`topic_keywords` 定义可复用的关键词组，`topics` 定义页面显示的研究方向。主题的 `require` 中每个关键词组都必须命中，组内任意一个关键词命中即可，因此可自由新增、改名或组合主题。

```yaml
# arXiv Reader 配置文件
# 请根据实际需要修改以下配置

# arXiv 搜索配置
arxiv:
  # 感兴趣的研究领域 (arXiv 分类代码)
  # 常用分类: cs.AI (人工智能), cs.CV (计算机视觉), cs.CL (计算语言学), cs.LG (机器学习)
  # cs.RO (机器人), stat.ML (统计机器学习), physics.data-an (数据分析)
  categories:
    - "cs.AI"
    - "cs.CL"
    - "cs.LG"
    - "cs.MA"
    - "cs.SI"
    - "cs.DB"
    - "cs.DC"
    - "cs.NI"
  
  # 每个分类最多保留多少篇新提交，0 表示不限（超过的会丢掉，并在日志里警告）
  max_results_per_category: 0

  # 是否也收 cross-list：true 全收，false 不收，或者写分类列表，比如 ["cs.RO"]
  include_cross_lists: true

# 关键词组（同组命中任意一个即可）和自定义展示主题（require 的组必须全部命中）
topic_keywords:
  llm: [LLM, LLMs, "large language model", "foundation model"]
  agent: [agent, agents, "AI agent", "multi-agent", agentic]
  graph: ["graph neural network", GNN, "graph learning", "graph mining", "dynamic graph", hypergraph, "network embedding", "graph-based scheduling", "topology-aware scheduling"]
topics:
  - {id: llm, name: LLM, require: [llm]}
  - {id: agent, name: Agent, require: [agent]}
  - {id: graph, name: Graph, require: [graph]}
  - {id: graph_llm, name: "Graph + LLM", require: [graph, llm]}
  - {id: graph_agent, name: "Graph + Agent", require: [graph, agent]}

# GPT 翻译配置
gpt:
  # OpenAI API 配置
  api_key: "sk-abc"
  
  # API 基础URL (支持中转站)
  # 官方: https://api.openai.com/v1
  # 中转站示例: https://api.example.com/v1
  base_url: "https://api.openai.com/v1"
  
  # 使用的模型
  model: "gpt-4o-mini"
  
  # 翻译提示词
  translation_prompt: |
    你是一个专业的学术论文翻译助手。请将以下英文学术论文的标题和摘要翻译成中文。
    要求：
    1. 保持学术严谨性
    2. 专业术语翻译准确
    3. 语言流畅自然
    4. 保留原文的逻辑结构
    
    请分别翻译标题和摘要：

# 数据存储配置
storage:
  # 数据存储目录
  data_dir: "./data"
  
  # 是否保存原始数据
  save_raw_data: true
  
  # 自动删除旧数据：默认关闭；打开以后，每处理完一天，删掉 retention_days 天以前的数据
  retention_enabled: false
  retention_days: 30

# 日志配置
logging:
  # 日志级别: DEBUG, INFO, WARNING, ERROR
  level: "INFO"
  
  # 日志文件路径
  log_file: "./logs/arxiv_reader.log"
  
  # 是否在控制台输出日志
  console_output: true

# 定时任务配置
schedule:
  # 时区（日志里的时间用它显示）
  timezone: "Asia/Shanghai"

  # 是否启用定时任务
  enabled: true

  # arXiv 预计公告之后，每隔几分钟看一次列表页
  poll_interval_minutes: 10

  # 兜底：预计公告时间过了这么多分钟列表页还停在上一天，就从 OAI-PMH 拼当天的列表（0 表示不兜底）
  fallback_after_minutes: 180
  # 兜底多久再试一次：同一天的条数要连续两次一样才处理；OAI 拼的日子也按这个间隔补拉
  fallback_interval_minutes: 30
  # 新提交少于这个数的日子当作没有公告
  fallback_min_papers: 20


# 其他配置
misc:
  # 请求延迟 (秒)，避免频繁请求
  request_delay: 1.0
  
  # 最大重试次数
  max_retries: 3
  
  # 幻觉翻译平台链接模板
  hjfy_url_template: "https://hjfy.top/arxiv/{arxiv_id}"
```

### 4. 测试运行

```bash
# 测试所有连接
python arxiv_reader.py --test

# 立即处理当前的公告（抓取、翻译）
python arxiv_reader.py --run-once

# 试跑：换一个数据目录，不调模型，也不会把这一天标成已完成
python arxiv_reader.py --run-once --no-llm --data-dir /tmp/arxiv-dry
```

### 5. 启动守护进程

```bash
# 启动守护进程（等 arXiv 公告，出了就处理）
python arxiv_reader.py --daemon
```

## 📖 使用指南

### 命令行选项

```bash
# 基本使用
python arxiv_reader.py --test             # 测试所有连接
python arxiv_reader.py --run-once         # 立即处理当前的公告（已处理完的会跳过）
python arxiv_reader.py --run-once --force # 已处理完也重新处理
python arxiv_reader.py --daemon           # 启动守护进程模式
python arxiv_reader.py --from-oai 2026-11-17  # 手动兜底：从 OAI-PMH 拼这个公告日的列表并处理
# 试跑参数：--no-llm（不翻译）、--data-dir（换数据目录）

# Web API 服务
python arxiv_web.py                       # 启动 API (默认 127.0.0.1:7298)
python arxiv_web.py --port 8080           # 指定端口
python arxiv_web.py --reload              # 开发模式 (自动重载)
```

## 🌐 网页和 API

前后端分开：

- **后端** `src/arxiv_reader/web_server.py`：FastAPI，只出 JSON（下表），只读 `storage` 和 `logging` 配置，不需要 GPT 的凭据。
- **前端** `web/`：Astro + Preact + Tailwind，和博客 axi404.top 同一套技术和样式（Century Gothic、单色）。构建出来是静态文件，由 nginx 直接发；页面打开以后从 `/api` 取数据。
  - 首页：最新一期、统计、按月的归档。
  - 每日页 `/daily/<日期>`：按配置中的研究主题筛选论文，同一篇论文只显示一次，并标注命中的主题；日历选日期，设置里切换摘要显示方式和主题；搜索（按 `/`）；收藏存在浏览器里，可以复制 ID。所有日期共用一个页面 `daily/index.html`，日期从地址里读。
  - 标题、摘要、Comments 里的 LaTeX：公式用 KaTeX 排（`$…$`、`$$…$$`、`\(…\)`、`\[…\]`，哪些 `$` 配成一对和 arXiv 列表页上的 MathJax 一样），`\textbf`、`\emph`、`\href` 这类排成对应的样子，排不了的公式显示原文；复制带公式的文字时得到 LaTeX 原文。存下来的中文翻译里，公式的反斜杠常被 JSON 吃掉（`\times` 里的 `\t` 成了制表符），显示前补回去。代码在 `web/src/lib/tex.ts`、`math.ts`。

### API

| 端点 | 说明 |
|------|------|
| `GET /api/dates` | 所有有数据的日期，新的在前 |
| `GET /api/overview` | 首页用：每一天的统计（还没算好的是 `null`）、天数和论文数、访问量 |
| `GET /api/daily/{date}` | 默认返回去重后的主题论文视图；可加 `?topic=graph_llm` 筛选主题。旧的 `?category=cs.RO`、`?kind=new` 或 `?kind=cross` 查询仍保留 |
| `GET /api/paper/{arxiv_id}` | 单篇论文 |
| `GET /api/search?q=keyword&days=7` | 在最近几天匹配自定义主题的论文标题和摘要里搜索 |
| `GET /api/stats` | 存储的统计 |
| `GET /api/traffic` | 访问统计 |
| `POST /api/visit` | 记一次页面访问（网页打开时调用） |
| `GET /docs` | Swagger 文档 |

### 本地开发

```bash
python arxiv_web.py --config config/config.yaml   # 后端，127.0.0.1:7298
cd web
pnpm install
pnpm dev                    # http://localhost:4321，/api 代理到 7298（API_URL 可以改）
pnpm check                  # 类型检查
pnpm test                   # 单元测试（Vitest）
pnpm e2e                    # 构建，再用 Playwright 在 Chrome 和 WebKit 里点一遍页面（/api 用假数据）
pnpm build && API_URL=http://127.0.0.1:7298 pnpm serve   # 看构建结果，路由和线上一样
```

### 服务器部署

- 后端由两个 systemd 服务运行。`arxiv-reader` 负责抓取和翻译，`arxiv-web` 在 `127.0.0.1:7298` 提供 API。更新后端代码后，需手动重启对应服务。
- 前端可用 [systemd 定时器](deploy/systemd/arxivreader-web-deploy.timer) 每天 05:00 在服务器运行 [部署脚本](deploy/deploy-web.sh)。脚本拉取代码，前端有变化时用 pnpm 检查并构建，发布到 `/var/www/arxivreader`，上一版保存在 `/var/backups/arxivreader-web/previous`。启用前请核对 [服务文件](deploy/systemd/arxivreader-web-deploy.service) 中的项目路径和 Node.js 环境。
- 使用下方上游 nginx 模板时，请将域名、站点目录和证书路径改为自己的部署配置。
- nginx 配置在 `deploy/nginx/paper.axi404.top.conf`：静态文件直接发，`/daily/<日期>` 都给 `daily/index.html`，`/api/` 转给 7298。

### 支持的 arXiv 类别

| 类别代码 | 中文名称 | 英文名称 |
|----------|----------|----------|
| cs.AI | 人工智能 | Artificial Intelligence |
| cs.CV | 计算机视觉 | Computer Vision |
| cs.CL | 计算语言学 | Computation and Language |
| cs.LG | 机器学习 | Machine Learning |
| cs.RO | 机器人学 | Robotics |
| cs.NE | 神经与进化计算 | Neural and Evolutionary Computing |
| cs.IR | 信息检索 | Information Retrieval |
| stat.ML | 统计机器学习 | Machine Learning (Statistics) |

完整列表请参考 [arXiv 分类说明](https://arxiv.org/category_taxonomy)。

## 🗂️ 数据存储

### 存储结构

```
data/
├── papers/           # 每篇论文一个文件，翻译也存在这里
│   ├── 2310.12345.json
│   └── 2310.12346.json
├── daily/            # 每个公告日一个汇总（文件名是列表页上的日期）
│   ├── 2023-10-20.json
│   └── 2023-10-21.json
├── state.json        # 调度状态：最近处理完的公告日等
└── web_summary_cache.json  # 首页统计的缓存，删掉会自动重建
```

每日汇总（`"format": 3`）在保留每个来源分类及 cross-list 标记的基础上，为论文增加了 `matched_topics`；旧格式文件仍可读取，Web API 会按当前配置即时计算主题标签：

```json
{
  "date": "2026-11-03",
  "format": 3,
  "counts": {"cs.RO": {"new": 129, "cross": 20}},
  "header_counts": {"cs.RO": {"new": 129, "cross": 20, "replace": 69}},
  "status": {"fetched_at": "...", "translated_at": "...", "done_at": "..."},
  "papers_by_category": {"cs.RO": [{"arxiv_id": "2611.00155", "kind": "new", "...": "..."}]}
}
```

### 论文数据格式

```json
{
  "arxiv_id": "2310.12345",
  "title": "英文标题",
  "title_zh": "中文标题",
  "authors": ["作者1", "作者2"],
  "abstract": "英文摘要",
  "abstract_zh": "中文摘要",
  "categories": ["cs.AI"],
  "arxiv_url": "https://arxiv.org/abs/2310.12345",
  "pdf_url": "https://arxiv.org/pdf/2310.12345.pdf",
  "hjfy_url": "https://hjfy.top/arxiv/2310.12345",
  "published": "2023-10-20T12:00:00",
  "fetched_at": "2023-10-20T15:30:00",
  "translated_at": "2023-10-20T15:35:00",
  "comments": "8 pages, 5 figures",
  "primary_category": "cs.AI",
  "announced": "2023-10-20"
}
```

## 🛠️ 开发指南

### 项目结构

```
arxiv_reader/
├── src/arxiv_reader/
│   ├── __init__.py
│   ├── config.py          # 配置管理
│   ├── listing.py         # 解析 arXiv 列表页
│   ├── arxiv_fetcher.py   # 抓列表页（缺内容时回退 abs 页），列表页卡住时从 OAI-PMH 拼
│   ├── oai.py             # 解析 OAI-PMH 的 arXivRaw 记录，分出新提交
│   ├── pipeline.py        # 一个公告日的完整流程和断点续跑
│   ├── translator.py      # GPT 翻译
│   ├── storage.py         # 数据存储
│   ├── scheduler.py       # 轮询调度
│   ├── web_server.py      # JSON API
│   └── main.py            # 命令行入口
├── web/                   # 网页（Astro + Preact + Tailwind）
│   ├── src/pages/         # 首页、每日页、404
│   ├── src/components/    # 顶栏、论文卡片、目录、日历、设置、收藏……
│   ├── src/lib/           # 接口、数据整理、状态
│   └── tests/             # unit（Vitest）、e2e（Playwright）
├── deploy/                # 发布网页的脚本、nginx 配置
├── tests/                 # 后端的 pytest，`python -m pytest tests`
├── config/
│   └── config.yaml        # 配置文件
├── data/                  # 数据存储目录
├── logs/                  # 日志目录
├── requirements.txt       # 依赖包
├── setup.py               # 安装脚本
├── arxiv_reader.py        # CLI 启动脚本
├── arxiv_web.py           # Web 服务启动脚本
└── README.md              # 说明文档
```

## 🤝 贡献指南

欢迎提交 Issue 和 Pull Request！

1. Fork 项目
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 创建 Pull Request

## 📄 许可证

本版本沿用上游的 [MIT 许可证](LICENSE)，保留原始版权声明。新增的署名仅适用于 tyuou2 对本版本所做的修改。复制或分发本软件或其重要部分时，请一并保留 LICENSE 中的版权声明和许可声明。

## 🙏 致谢

- 特别感谢 [Axi（Axi404）](https://github.com/Axi404) 开源 [ArxivReader](https://github.com/Axi404/ArxivReader)。本版本沿用了原项目的论文抓取、定时调度、翻译流程和阅读界面，并在此基础上增加了自定义研究主题等功能。
- [arXiv](https://arxiv.org/) - 提供优秀的学术论文平台
- [OpenAI](https://openai.com/) - 提供强大的 GPT API
- [幻觉翻译](https://hjfy.top/) - 提供论文翻译服务
- 所有贡献者和用户的支持

## 📞 联系方式

- 本版本仓库：[tyuou2/ArxivReader](https://github.com/tyuou2/ArxivReader)
- 本版本问题反馈：[提交 Issue](https://github.com/tyuou2/ArxivReader/issues)
- 上游项目：[Axi404/ArxivReader](https://github.com/Axi404/ArxivReader)

---

⭐ 如果这个项目对你有帮助，请给它一个 Star！
