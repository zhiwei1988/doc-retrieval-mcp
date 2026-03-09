# 本地文档知识库检索 MCP Server

## 项目概述

构建一个通用的本地私有文档语义检索 MCP Server，支持多种主流文档格式，使 Claude 能够在对话中检索用户本地知识库中的相关内容。

**典型使用场景：**
- 代码检视：检索组织编程规范文档，为代码审查提供规范依据
- 知识问答：检索产品文档、技术手册、操作规范等
- 文档分析：检索会议记录、报告、内部资料等

---

## 技术选型

| 组件 | 选型 |
|------|------|
| MCP 框架 | `mcp`（Anthropic 官方 Python SDK） |
| Embedding 模型 | `BAAI/bge-m3`，本地 CPU 推理，支持中英文混合 |
| 向量数据库 | `chromadb`，PersistentClient 本地文件存储，无需独立服务 |
| PDF 解析 | `pymupdf4llm`，保留标题层级，输出 Markdown |
| DOCX 解析 | `python-docx`，按段落/标题结构提取 |
| PPTX 解析 | `python-pptx`，按 Slide 提取，含备注 |
| XLSX 解析 | `openpyxl`，按 Sheet 提取，表格转文本 |
| EPUB 解析 | `ebooklib`，按章节提取 |
| TXT / MD 解析 | 内置 `open()`，MD 保留标题结构 |
| 文件锁 | `filelock`，跨平台并发写入保护 |
| 配置文件 | `PyYAML` |

---

## 目录结构

```
doc-retrieval-mcp/
├── server.py                        # MCP Server 入口，注册所有 Tool，stdio 模式运行
├── retriever.py                     # 检索逻辑，封装 Chroma 查询
├── indexer.py                       # 索引构建逻辑，支持增量更新
├── cli.py                           # 命令行入口，支持独立触发索引构建
├── config.py                        # 配置加载，读取 config.yaml
├── config.yaml                      # 用户配置文件
├── install.bat                      # Windows 安装脚本
├── install.sh                       # macOS / Linux 安装脚本
├── requirements.txt                 # 依赖清单（不含 torch，torch 单独安装）
├── parsers/
│   ├── __init__.py
│   ├── base.py                      # 解析器基类，定义统一输出接口
│   ├── pdf_parser.py
│   ├── docx_parser.py
│   ├── pptx_parser.py
│   ├── xlsx_parser.py
│   ├── epub_parser.py
│   └── text_parser.py               # TXT 和 MD 共用
└── data/
    └── knowledge_bases/
        └── {kb_name}/
            ├── chroma_db/           # Chroma 向量数据持久化目录
            └── meta.json            # 知识库元数据（文档列表、hash 记录、统计信息）
```

---

## 配置文件（config.yaml）

```yaml
# 知识库数据根目录，相对于项目根目录，使用 pathlib.Path 解析
knowledge_base_dir: ./data/knowledge_bases

# HuggingFace 模型 ID
embedding_model: BAAI/bge-m3

# 模型缓存目录，null 表示使用系统默认 HuggingFace 缓存
model_cache_dir: null

# macOS Apple Silicon 是否启用 MPS 加速
# 启用前自动检测 torch.backends.mps.is_available()，不支持则降级到 CPU
enable_mps: false

# 建索引时 embedding 的批处理大小
embedding_batch_size: 32

# chunk 目标大小（token 数）
chunk_size: 400

# chunk 重叠大小（token 数），防止条目在边界处被截断
chunk_overlap: 50

# XLSX 每批数据行数（不含表头）
xlsx_batch_rows: 20

# search_documents 默认返回条数
default_top_k: 5
```

---

## MCP Tool 接口定义

MCP Server 以 stdio 模式运行，通过 `mcp` Python SDK 注册以下 4 个 Tool。

### Tool 1：`search_documents`

在指定知识库（或全部知识库）中进行语义检索，返回相关文档片段。

**输入参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `query` | string | 是 | 查询文本，自然语言描述 |
| `knowledge_base` | string | 否 | 知识库名称；不传则跨全部知识库检索后合并结果 |
| `top_k` | integer | 否 | 返回片段数量，默认取配置值，范围 1～20 |

**返回结果（JSON）：**

```json
{
  "results": [
    {
      "content": "文档片段文本内容",
      "source_file": "来源文件名（含扩展名）",
      "knowledge_base": "所属知识库名称",
      "chapter": "所属章节路径，如 '3. 命名规范 > 3.1 变量命名'，无则为空字符串",
      "score": 0.87
    }
  ]
}
```

---

### Tool 2：`list_knowledge_bases`

列出当前所有已建立的知识库及基本信息。

**输入参数：** 无

**返回结果（JSON）：**

```json
{
  "knowledge_bases": [
    {
      "name": "知识库名称",
      "document_count": 12,
      "chunk_count": 843,
      "created_at": "2026-03-09T10:00:00Z",
      "updated_at": "2026-03-09T12:00:00Z"
    }
  ]
}
```

---

### Tool 3：`get_document_outline`

获取指定文档的章节目录结构，帮助 Claude 了解文档组织方式后再精准查询。

**输入参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `knowledge_base` | string | 是 | 知识库名称 |
| `filename` | string | 是 | 文件名（含扩展名） |

**返回结果（JSON）：**

```json
{
  "filename": "coding_standards.pdf",
  "outline": [
    {
      "title": "3. 命名规范",
      "level": 1,
      "page_or_index": "12"
    },
    {
      "title": "3.1 变量命名",
      "level": 2,
      "page_or_index": "12"
    }
  ]
}
```

---

### Tool 4：`index_documents`

对指定目录下的文档进行索引构建或增量更新。可由 Claude 调用，也可通过 CLI 触发。

**输入参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `knowledge_base` | string | 是 | 知识库名称，不存在则自动创建 |
| `source_dir` | string | 是 | 文档目录的绝对路径 |
| `force_rebuild` | boolean | 否 | 是否强制全量重建，默认 false（增量更新） |

**返回结果（JSON）：**

```json
{
  "status": "success",
  "added": 3,
  "updated": 1,
  "skipped": 8,
  "failed": 1,
  "failed_files": [
    {
      "filename": "encrypted.pdf",
      "reason": "PDF is encrypted and cannot be parsed"
    }
  ]
}
```

`status` 取值：`success` / `partial_failure`（有失败文件但其余成功） / `failed`（全部失败或系统错误）

---

## 文档解析模块

### 解析器基类（parsers/base.py）

所有解析器继承 `BaseParser`，实现 `parse(file_path: Path) -> list[DocumentChunk]` 方法。

`DocumentChunk` 数据结构：

| 字段 | 类型 | 说明 |
|------|------|------|
| `content` | str | 文本内容 |
| `chapter` | str | 章节路径，如 `"3. 命名规范 > 3.1 变量命名"`，无则为空字符串 |
| `page_or_index` | str | 页码（PDF/PPTX）或段落序号（其他格式） |
| `source_file` | str | 来源文件名 |

### 各格式解析策略

| 格式 | 解析库 | 切分策略 | 特殊处理 |
|------|--------|----------|----------|
| PDF | `pymupdf4llm` | 输出 Markdown 后按 `##` / `###` 标题层级切分 | 保留标题层级作为 chapter 路径 |
| DOCX | `python-docx` | 按 Heading 样式段落切分 | 保留标题层级作为 chapter 路径 |
| PPTX | `python-pptx` | 每张 Slide 作为一个 chunk | 合并正文文本框与备注（Notes）内容 |
| XLSX | `openpyxl` | 每个 Sheet 按 `xlsx_batch_rows` 行批次切分 | 每批附带表头行 |
| TXT | 内置 `open()` | 按连续空行分段，超过 `chunk_size` 时滑动窗口切分 | 强制 UTF-8 编码读取 |
| MD | 内置 `open()` | 按 `#` 标题层级切分 | 保留标题层级作为 chapter 路径；强制 UTF-8 编码读取 |
| EPUB | `ebooklib` | 按 spine item（章节）切分 | 剥离 HTML 标签，保留文本结构 |

**切分原则：** 优先按结构边界（标题、Slide、Sheet）切分；仅当单个结构块超过 `chunk_size` 时才进一步按滑动窗口切分，重叠大小为 `chunk_overlap`。

---

## 索引与检索模块

### 增量索引机制（indexer.py）

每次执行索引时，通过文件 SHA-256 hash 判断文档是否变化：

| 情况 | 处理方式 |
|------|----------|
| hash 未变化 | 跳过，不重新 embedding |
| hash 已变化 | 删除该文件全部旧 chunk，重新解析并写入新 chunk |
| 新增文件 | 直接解析并写入 |
| 文件已从目录中删除 | 删除对应知识库中该文件的全部 chunk |

hash 记录持久化存储在 `data/knowledge_bases/{kb_name}/meta.json`。

**并发保护：** 索引构建期间使用 `filelock` 对对应知识库目录加文件锁，防止多进程并发写入 Chroma。检索（只读）操作无需加锁。

### Embedding

- 通过 `sentence-transformers` 加载 `BAAI/bge-m3`
- 运行模式：默认本地 CPU；macOS Apple Silicon 可通过配置启用 MPS（启用前自动检测 `torch.backends.mps.is_available()`，不支持则降级 CPU）
- 建索引时按 `embedding_batch_size` 批量处理

### 检索（retriever.py）

- 使用 Chroma 余弦相似度检索
- 跨知识库检索：逐库检索后合并结果，按 score 降序排列，截取 top_k

---

## 跨平台兼容性要求

### 路径处理
- 所有文件路径操作必须使用 `pathlib.Path`，禁止硬编码路径分隔符
- 配置文件中的相对路径以项目根目录（`config.yaml` 所在目录）为基准解析
- README 中提示 Windows 用户：系统默认路径长度限制 260 字符，建议通过组策略或注册表启用长路径支持

### 文件编码
- 所有 TXT / MD 文件读取时强制指定 `encoding="utf-8"`，不依赖系统默认编码
- 文件名处理使用 `pathlib.Path`，兼容 Unicode 文件名

### PyTorch 安装（install 脚本处理）

`install.bat`（Windows）需先安装 CPU 版 torch，再安装其余依赖：

```bat
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
```

`install.sh`（macOS / Linux）直接安装：

```sh
pip install -r requirements.txt
```

`requirements.txt` 中不包含 torch，由安装脚本单独处理，避免 Windows 上拉取带 CUDA 的 torch（约 2GB）。

---

## 命令行接口（cli.py）

支持不通过 Claude 直接触发索引构建，便于初始化或批量更新。

| 命令 | 说明 |
|------|------|
| `python cli.py index --kb <名称> --dir <路径>` | 增量更新指定知识库 |
| `python cli.py index --kb <名称> --dir <路径> --force` | 强制全量重建 |
| `python cli.py list` | 列出所有知识库 |
| `python cli.py search --kb <名称> --query <文本>` | 命令行测试检索（用于调试） |

---

## 错误处理规范

### 索引构建

| 错误场景 | 处理方式 |
|----------|----------|
| 单个文件解析失败（格式损坏、加密等） | 记录 WARNING 日志，跳过该文件，继续处理其余文件，在返回值 `failed_files` 中报告 |
| Embedding 失败 | 单个 chunk 重试 3 次，仍失败则跳过并记录 ERROR |
| 磁盘空间不足 | 抛出明确错误信息，终止本次索引，不破坏已有数据 |
| `source_dir` 不存在 | 返回明确错误，提示用户检查路径 |

### 检索

| 错误场景 | 处理方式 |
|----------|----------|
| 知识库不存在 | 返回错误信息，同时列出当前可用知识库名称 |
| 查询文本为空 | 返回参数校验错误 |
| Chroma 读取异常 | 返回错误信息，建议用户重新建索引 |

### 日志规范
- 使用 Python 标准库 `logging`，输出到 `stderr`（不干扰 MCP stdio 通信）
- INFO：正常流程（跳过未变化文件、完成索引等）
- WARNING：可恢复问题（跳过失败文件、embedding 重试等）
- ERROR：不可恢复错误
- 不将原始文档内容写入日志，避免敏感信息泄露

---

## 依赖清单（requirements.txt）

```
mcp
sentence-transformers
chromadb
pymupdf4llm
python-docx
python-pptx
openpyxl
ebooklib
filelock
PyYAML
```

> torch 不在此文件中，由 `install.bat` / `install.sh` 单独安装。
