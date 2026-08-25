# RagHop 医疗知识问答系统

RagHop 是一个面向医疗资料的多知识库 RAG（Retrieval-Augmented Generation，检索增强生成）问答系统。系统支持上传 PDF/TXT 文档、自动切分与向量化、FAISS 本地检索、普通问答、多跳推理、联网搜索以及多轮对话，并通过 Gradio 提供可视化界面。

> 医疗免责声明：本项目用于学习、检索与辅助信息整理，不构成诊断、处方或治疗建议。涉及疾病诊疗、用药剂量和紧急症状时，应咨询有资质的医疗专业人员。

## 功能特性

- 多知识库管理：创建、切换、刷新和删除知识库。
- 文档入库：支持批量上传 PDF 和 TXT 文件。
- 文本处理：PDF 文本抽取、编码识别、清洗和语义分块。
- 向量检索：使用 Embedding API 生成向量，通过 FAISS 检索相关片段。
- 普通 RAG：单次检索相关内容后生成回答。
- 多跳推理：分析已有信息缺口，生成后续查询并迭代检索。
- 联网补充：抓取 Bing 搜索结果，并用关键词或语义向量进行筛选。
- 多轮对话：问题可携带最近三轮对话上下文。
- 表格输出：可要求模型使用 Markdown 表格组织结构化内容。
- 流式状态展示：在界面中展示检索和推理进度。

## 系统工作流程

### 文档入库

```text
上传 PDF/TXT
    ↓
提取与清洗文本
    ↓
语义分块（默认约 800 字符）
    ↓
调用 Embedding API（text-embedding-v3，1024 维）
    ↓
生成 FAISS 索引和 JSON 元数据
    ↓
保存到 knowledge_bases/<知识库名称>/
```

### 普通问答

```text
用户问题 → 问题向量化 → FAISS Top-K 检索 → 拼接相关片段 → qwen-plus 生成回答
```

### 多跳推理

```text
初始检索
    ↓
LLM 分析已有证据和信息缺口
    ↓
生成 1～3 个后续查询
    ↓
继续向量检索（最多 3 跳）
    ↓
聚合、去重检索片段和推理过程
    ↓
生成最终回答
```

启用联网搜索后，系统还会获取网络背景信息，并在本地知识库回答完成后交给模型进行综合。

## 项目结构

```text
RagHop/
├── rag.py                       # 主程序、RAG 流程、知识库管理和 Gradio UI
├── retrievor.py                 # Bing 搜索、网页正文抽取和搜索结果排序
├── text2vec.py                  # 文本向量化和余弦相似度工具
├── config.py                    # 检索、模型、API 和目录配置
├── requirements.txt             # Python 依赖
├── knowledge_bases/             # 多知识库存储目录
│   └── default/
│       ├── *.pdf / *.txt        # 原始知识文档
│       ├── semantic_chunk.index # FAISS 索引
│       └── semantic_chunk_metadata.json
├── output_files/                # 建库过程中产生的临时分块和向量文件
├── 测试PDF/                     # 测试文档
└── 多跳推理医疗知识问答系统.pdf # 项目说明材料
```

## 环境要求

- Windows、Linux 或 macOS
- Python 3.10（当前验证环境为 Python 3.10.20）
- 可访问兼容 OpenAI SDK 的大模型和 Embedding API
- 建议至少 4 GB 可用内存

当前开发环境中的主要版本：

```text
Python   3.10.20
Gradio  6.19.0
OpenAI   2.44.0
FAISS    1.14.3
PyMuPDF  1.27.2.3
```

## 安装

推荐新建独立 Conda 环境：

```powershell
conda create -n medical_rag python=3.10 -y
conda activate medical_rag
cd D:\1\medical_rag\RagHop
python -m pip install --upgrade pip
pip install -r requirements.txt
```

`requirements.txt` 当前没有完整锁定版本。若用于稳定部署，建议在验证运行正常后生成锁定文件：

```powershell
pip freeze > requirements-lock.txt
```

## API 配置

项目目前通过阿里云百炼的 OpenAI 兼容接口调用 Embedding 和大语言模型：

- Embedding 模型：`text-embedding-v3`
- Embedding 维度：`1024`
- LLM：`qwen-plus`

### 安全建议

不要把真实 API Key 写进 `config.py` 或提交到 Git。若密钥曾经写入源码或发给他人，请立即在服务商控制台撤销并重新生成。

推荐使用环境变量：

```powershell
$env:DASHSCOPE_API_KEY="替换为新密钥"
python rag.py
```

然后将 `config.py` 中的密钥配置改为：

```python
import os

api_key = os.environ.get("DASHSCOPE_API_KEY", "")
llm_api_key = os.environ.get("DASHSCOPE_API_KEY", "")
```

如未设置密钥，程序应在启动或第一次请求前给出明确提示，而不是继续调用 API。

## 启动项目

进入项目目录后执行：

```powershell
conda activate medical_rag
cd D:\咕泡科技\medical_rag\RagHop
python rag.py
```

启动成功后，在浏览器中访问：

```text
http://127.0.0.1:7860
```

代码当前使用本地安全启动配置：

```python
demo.launch(
    server_name="127.0.0.1",
    server_port=7860,
    share=False,
    theme=custom_theme,
    css=custom_css,
    js=js_code,
)
```

- `server_name="127.0.0.1"` 表示只允许本机访问。
- `share=False` 不会下载或启动 Gradio 公网隧道程序。
- 如需允许局域网设备访问，可在确认防火墙和访问安全后改为 `server_name="0.0.0.0"`。

## 使用方法

### 1. 创建或选择知识库

打开“知识库管理”标签页：

1. 输入知识库名称并点击“创建知识库”。
2. 从下拉框选择目标知识库。
3. 默认知识库 `default` 不能从页面删除。

知识库名称只保留字母、数字、下划线和中文，其他字符会被替换为下划线。

### 2. 上传文档并建立索引

1. 选择一个或多个 PDF/TXT 文件。
2. 系统提取文本、分块并调用 Embedding API。
3. 构建成功后，知识库目录中会出现：
   - `semantic_chunk.index`
   - `semantic_chunk_metadata.json`

扫描版 PDF 若没有可提取的文字，需要先经过 OCR，本项目目前没有内置 OCR。

### 3. 提问

进入“对话交互”标签页：

1. 选择知识库。
2. 按需启用联网搜索、表格输出或多跳推理。
3. 输入问题并提交。

首次排错时建议关闭“联网搜索”和“多跳推理”，先确认本地普通检索可以工作，再逐项打开附加功能。

## 配置参数

主要配置位于 `config.py`：

| 参数 | 默认值 | 说明 |
| --- | ---: | --- |
| `topd` | 3 | 联网检索保留的网页数量 |
| `topt` | 6 | 联网检索保留的文本片段数量 |
| `maxlen` | 128 | 联网页面单个片段的最大长度 |
| `topk` | 5 | 关键词提取数量 |
| `recall_way` | `embed` | 联网结果排序方式：`embed` 或 `keyword` |
| `use_api` | `True` | 是否使用在线 Embedding API |
| `model_name` | `text-embedding-v3` | Embedding 模型 |
| `dimensions` | 1024 | 向量维度，必须与已有索引一致 |
| `batch_size` | 10 | Embedding 批处理大小 |
| `llm_model` | `qwen-plus` | 回答和推理模型 |
| `kb_base_dir` | `knowledge_bases` | 知识库根目录 |
| `default_kb` | `default` | 默认知识库 |
| `output_dir` | `output_files` | 临时处理目录 |

更换 Embedding 模型或向量维度后，必须重新构建所有 FAISS 索引，否则查询向量维度可能与索引不一致。

## Gradio 6 聊天消息兼容问题（已修复）

### 报错内容

```text
gradio.exceptions.Error: Data incompatible with messages format.
Each message should be a dictionary with 'role' and 'content' keys
or a ChatMessage object.
```

### 原因

当前环境安装的是 Gradio 6.19.0。`gr.Chatbot` 使用 messages 数据格式，每条消息应类似：

```python
[
    {"role": "user", "content": "用户问题"},
    {"role": "assistant", "content": "模型回答"},
]
```

但 `rag.py` 的 `process_and_update_chat()` 仍使用旧版二元列表：

```python
chat_history.append([question, "正在思考..."])
```

函数第一次 `yield` 时，Gradio 就会检查 `chatbot` 输出格式并抛出异常，所以错误通常发生在真正的 RAG/LLM 流程之前。

### 项目采用的修复

项目已经把 Gradio 展示历史和传给模型的对话历史统一迁移成 messages 格式，包括：

- 添加用户消息和助手占位消息时使用 `role/content` 字典。
- 更新回答时修改最后一条 assistant 消息的 `content`。
- 构造最近三轮上下文时按 messages 格式读取。
- 清空历史时继续返回空列表。

不要只修改 `gr.Chatbot` 声明；回调函数、状态和历史上下文解析必须一起修改，否则可能解决前端格式错误后又在后端历史解析处报错。

临时降级 Gradio 只能作为短期兼容手段。由于当前 `requirements.txt` 只写了 `gradio` 而没有版本约束，重新安装环境时会再次获取新版，因此长期建议迁移代码并锁定依赖版本。

## 其他启动警告说明

### `theme, css` 参数迁移警告

```text
The parameters have been moved from the Blocks constructor to the launch() method in Gradio 6.0
```

这是 Gradio 6 的 API 迁移警告，不是提问失败的直接原因。应按当前 Gradio API 将主题和 CSS 参数从 `gr.Blocks(...)` 调整到 `launch(...)` 支持的位置。

### `<script>` 不执行警告

项目把 JavaScript 放进了 `gr.HTML`。Gradio 6 不会执行通过 `innerHTML` 插入的 `<script>`，因此自动切换标签页的脚本不会生效，但不会阻止普通问答。应改用 Gradio 支持的 `head` 或 `js_on_load` 机制。

### 无法创建 share link

```text
Could not create share link. Missing file: ...frpc_windows_amd64_v0.3
```

这表示 Gradio 没能下载公网隧道程序，只影响 `share=True` 的公网临时链接，不影响本地服务。若不需要公网分享，改为：

```python
demo.launch(server_name="127.0.0.1", server_port=7860, share=False)
```

若确实需要公网链接，可按终端提示手动下载对应 frpc 文件并放入指定缓存目录，同时检查网络代理和杀毒软件拦截情况。

### Starlette 422 弃用警告

这是依赖库内部的弃用提示，不是当前提问失败的根因。升级到彼此兼容的 Gradio、Starlette/FastAPI 版本后通常会消失；不要仅为消除警告盲目升级所有依赖。

## 常见问题

### 向量化失败

检查：

- API Key 是否有效。
- API Base URL 和模型名称是否正确。
- 当前网络是否可以访问 API。
- 账户是否有余额或调用额度。
- 单个文本是否超过服务限制。

### 找不到相关信息

检查知识库目录中是否同时存在索引和元数据文件，并确认上传过程没有报错。更换 Embedding 模型或维度后需要重新入库。

### PDF 提取结果为空

该 PDF 可能是扫描图片。先使用 OCR 将图片文字转换成可选择、可复制的文本，再上传处理。

### 联网搜索很慢或没有结果

`retrievor.py` 当前依赖 Bing 页面结构和硬编码 Cookie，页面改版、Cookie 失效、反爬限制或网络问题都可能导致失败。调试本地 RAG 时请先关闭联网搜索。

### 端口被占用

将 `rag.py` 中的 `server_port=7860` 改成其他空闲端口，例如 `7861`。

## 已知限制与后续改进

- API Key 和搜索 Cookie 不应硬编码在源码中。
- 上传文件时索引主要基于本次上传内容重建，需要完善增量更新或全量重建策略。
- 不同文件的分块 ID 可能重复，应引入知识库名、文件名或 UUID。
- 元数据缺少文件名、页码等出处字段，回答暂时不能提供可靠引用。
- FAISS 内积检索前应统一执行向量归一化，或明确使用的相似度定义。
- Bing HTML 抓取方式容易受网页结构和反爬策略影响。
- 本地模型分支需要补充 Transformers 相关导入和依赖。
- 项目缺少自动化测试、日志分级、请求超时和稳定的依赖锁定。
- 当前属于医疗信息辅助原型，生产使用前需要增加权限、审计、隐私保护、内容安全与医疗风险提示。

## 建议的开发顺序

1. 撤销源码中暴露过的密钥，并改用环境变量。
2. 完成 Gradio 6 messages 格式迁移，恢复问答功能。
3. 关闭 `share=True`，先完成本地测试。
4. 为依赖增加经过验证的版本约束。
5. 修复增量入库、分块唯一 ID 和来源元数据。
6. 增加检索测试、API 异常测试和最小端到端测试。

## License

项目当前没有提供许可证文件。在公开发布或允许他人使用前，请补充明确的开源或商业许可证，并确认知识库文档的版权和使用权限。
