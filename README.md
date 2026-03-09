# doc-retrieval-mcp

本地私有文档语义检索 MCP Server。支持多种文档格式，让 Claude 能够在对话中检索本地知识库中的相关内容。

## 功能

- 支持 PDF、DOCX、PPTX、XLSX、EPUB、TXT、MD 格式
- 基于 `BAAI/bge-m3` 模型的语义向量检索，支持中英文混合
- 增量索引，文件未变化时跳过（SHA-256 校验）
- 本地向量存储（ChromaDB），无需独立服务
- 跨知识库合并检索
- macOS Apple Silicon MPS 加速（可选）

## 安装

本项目使用 [uv](https://docs.astral.sh/uv/) 管理 Python 依赖和虚拟环境。

```bash
# 安装依赖（uv 会自动创建虚拟环境并安装 Python）
uv sync
```

## 配置

编辑项目根目录下的 `config.yaml`：

```yaml
# 知识库存储目录（相对于项目根目录）
knowledge_base_dir: ./data/knowledge_bases

# Embedding 模型（首次运行时自动从 HuggingFace 下载）
embedding_model: BAAI/bge-m3

# 模型缓存目录，null 使用系统默认
model_cache_dir: null

# macOS Apple Silicon MPS 加速（需安装支持 MPS 的 torch）
enable_mps: false

# 建索引批处理大小
embedding_batch_size: 32

# chunk 大小（token 数估算）
chunk_size: 400
chunk_overlap: 50

# XLSX 每批数据行数（不含表头）
xlsx_batch_rows: 20

# search_documents 默认返回条数
default_top_k: 5
```

## 使用方法

### 接入 Claude Desktop

在 Claude Desktop 配置文件中添加：

```json
{
  "mcpServers": {
    "doc-retrieval": {
      "command": "uv",
      "args": ["--directory", "/path/to/doc-retrieval-mcp", "run", "doc-retrieval-mcp"]
    }
  }
}
```

### 命令行操作

**建立/更新知识库索引：**

```bash
uv run doc-retrieval-cli index --kb <知识库名称> --dir <文档目录路径>
```

**强制全量重建：**

```bash
uv run doc-retrieval-cli index --kb <知识库名称> --dir <文档目录路径> --force
```

**列出所有知识库：**

```bash
uv run doc-retrieval-cli list
```

**命令行检索（调试用）：**

```bash
uv run doc-retrieval-cli search --kb <知识库名称> --query "查询内容"
```

## MCP 工具说明

| 工具 | 说明 |
|------|------|
| `search_documents` | 在指定知识库（或全部）中语义检索，返回相关文档片段 |
| `list_knowledge_bases` | 列出所有知识库及统计信息 |
| `get_document_outline` | 获取指定文档的章节目录结构 |
| `index_documents` | 对指定目录建立或增量更新索引 |

## 目录结构

```
doc-retrieval-mcp/
├── pyproject.toml                          # 项目配置与依赖
├── uv.lock                                 # uv 锁定文件
├── config.yaml                             # 用户配置
└── src/doc_retrieval_mcp/                  # 源码包
    ├── __init__.py
    ├── server.py                           # MCP Server 入口
    ├── cli.py                              # 命令行入口
    ├── config.py                           # 配置加载
    ├── indexer.py                          # 索引构建
    ├── retriever.py                        # 检索逻辑
    └── parsers/                            # 各格式解析器
        ├── pdf_parser.py
        ├── docx_parser.py
        ├── pptx_parser.py
        ├── xlsx_parser.py
        ├── epub_parser.py
        └── text_parser.py                  # TXT 和 MD 共用
```

数据存储在 `data/knowledge_bases/{知识库名称}/` 目录下：

```
data/knowledge_bases/{kb_name}/
├── chroma_db/     # 向量数据持久化
└── meta.json      # 文档列表、hash 记录、统计信息
```

## 技术栈

| 组件 | 选型 |
|------|------|
| 包管理 | `uv` |
| MCP 框架 | `mcp`（Anthropic 官方 Python SDK） |
| Embedding | `sentence-transformers` + `BAAI/bge-m3` |
| 向量数据库 | `chromadb` PersistentClient |
| PDF | `pymupdf4llm` |
| DOCX | `python-docx` |
| PPTX | `python-pptx` |
| XLSX | `openpyxl` |
| EPUB | `ebooklib` |
| 文件锁 | `filelock` |
| 配置 | `PyYAML` |
