# 知识蒸馏器 — 产品技术规格文档

> **版本:** v1.1 MVP
> **平台:** Python + Kivy → Android
> **目标:** 非虚构EPUB书籍 → AI逐章提炼 → 精简版EPUB + 原文片段sidecar，自定义Kivy阅读器展示

---

## 1. 产品概述

### 1.1 核心功能
用户导入一本非虚构类EPUB电子书，App调用LLM按章节提炼精华，输出一本浓缩到原书1/5~1/10篇幅的**精简版EPUB**，外加一份原文片段sidecar（JSON）。精简版保留原书章节结构，每个段落附带**章节级锚点**（如"原文第3章·第5-7段"），点击后在App内弹窗展示原文片段。

> 锚点**不是** EPUB 标准内部链接，也不依赖系统阅读器跳转——所有阅读交互在自家 Kivy 阅读器中完成。原 `source://` 自定义协议方案已废弃，改为 sidecar JSON 查表。

### 1.2 用户流程

```
导入EPUB → 解析章节 → 选择压缩档位 → 并发AI提炼（带重试+断点续跑）→ 生成精简版EPUB+sidecar → Kivy阅读器（锚点弹原文）→ 导出
```

### 1.3 压缩档位

| 档位 | 压缩比 | 适用场景 |
|------|--------|----------|
| 精简 | ~1/10 | 快速了解全书核心论点，省时间 |
| 标准 | ~1/5 | 平衡信息量和阅读效率，推荐默认 |
| 深度 | ~1/3 | 保留更多细节和案例，适合专业书 |

---

## 2. 技术架构（MVC）

```
distiller/
├── main.py                     # App入口，Kivy初始化
│
├── models/                     # M — 数据模型层
│   ├── __init__.py
│   ├── book.py                 # Book, Chapter, Paragraph, DisplayBlock 数据结构
│   ├── project.py              # DistillProject（一次提炼任务的完整状态）
│   └── config.py               # AppConfig（API配置、压缩档位等）
│
├── views/                      # V — 视图层（Kivy UI）
│   ├── __init__.py
│   ├── home_view.py            # 首页：书架/最近项目
│   ├── home.kv
│   ├── import_view.py          # 导入页：选择EPUB文件
│   ├── import.kv
│   ├── settings_view.py        # 设置页：API Key、模型选择
│   ├── settings.kv
│   ├── processing_view.py      # 处理页：章节列表、进度、启动提炼
│   ├── processing.kv
│   ├── reading_view.py         # 阅读页：精简版内容展示（RecycleView）
│   ├── reading.kv              # 阅读页KV布局
│   └── widgets/                # 可复用组件
│       ├── chapter_card.py     # 章节卡片
│       ├── progress_bar.py     # 处理进度条
│       ├── icon_button.py      # 通用图标按钮（文字图标）
│       ├── display_block.py    # RecycleView块渲染器（5种kind共享）
│       ├── display_block.kv
│       ├── snippet_modal.py    # 原文片段弹窗
│       ├── snippet_modal.kv
│       ├── chapter_drawer.py   # 章节列表抽屉
│       └── chapter_drawer.kv
│
├── controllers/                # C — 控制器层
│   ├── __init__.py
│   ├── import_controller.py    # EPUB解析逻辑
│   ├── distill_controller.py   # 调度AI提炼流程（并发+重试+断点）
│   ├── export_controller.py    # 生成精简版EPUB（含sidecar）
│   ├── project_controller.py   # 项目管理（保存/加载/历史）
│   ├── reading_controller.py   # 阅读状态管理（章节切换、字号、主题）
│   └── kivy_async_bridge.py   # Kivy主循环 ↔ asyncio 桥接
│
├── services/                   # 业务服务层（被Controller调用）
│   ├── __init__.py
│   ├── epub_parser.py          # EPUB解析（ebooklib）
│   ├── epub_generator.py       # EPUB生成（含snippets.json）
│   ├── reader_parser.py        # 解析精简EPUB → DisplayBlock列表
│   ├── llm_client.py           # LLM API调用封装（带重试+限速）
│   ├── chunker.py              # 长章节按token切分
│   ├── checkpoint_store.py     # 提炼进度断点持久化
│   └── cost_calculator.py      # Token用量和费用估算
│
├── prompts/                    # Prompt模板
│   ├── __init__.py
│   ├── distill_prompt.py       # 章节提炼prompt（按档位）
│   └── system_prompt.py        # 系统prompt
│
└── utils/                      # 工具函数
    ├── __init__.py
    ├── file_utils.py           # 文件路径、临时目录管理
    └── logger.py               # 日志工具
```

### 2.1 MVC职责划分

| 层级 | 职责 | 禁止事项 |
|------|------|----------|
| **Model** | 纯数据结构，无业务逻辑 | 不得import任何Kivy组件 |
| **View** | 纯UI展示，响应用户交互 | 不得直接调用LLM API |
| **Controller** | 业务逻辑调度，连接Model和Service | 不得包含UI组件引用 |
| **Service** | 可复用的业务能力（解析、API调用、生成） | 不得直接操作UI |

### 2.2 数据流

```
View（用户点击"导入"）
  → Controller（import_controller）
    → Service（epub_parser解析EPUB）
      → Model（Book对象，含Chapter列表）
    → 返回Model给View渲染
```

---

## 3. 数据模型

```python
# models/book.py

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
import uuid


class CompressionLevel(Enum):
    """压缩档位"""
    BRIEF = "brief"       # 精简 ~1/10
    STANDARD = "standard" # 标准 ~1/5
    DEEP = "deep"         # 深度 ~1/3


@dataclass
class SourceLocation:
    """原书坐标信息
    改为范围定位（start_index, end_index），记录该精简段落
    对应的原文段落区间。AI 重写常出现合并/重组，单点估算误差大。
    """
    chapter_index: int            # 原书章节索引（0-based）
    chapter_title: str            # 原书章节标题
    start_index: int = 0          # 原文段落起始索引（含）
    end_index: int = 0            # 原文段落结束索引（含）
    original_text: str = ""       # 对应原文片段（写入sidecar，弹窗直接展示）

    def to_anchor_text(self) -> str:
        """生成可读的锚点文本"""
        if self.start_index == self.end_index:
            return f"[原文第{self.chapter_index + 1}章 · 第{self.start_index + 1}段]"
        return f"[原文第{self.chapter_index + 1}章 · 第{self.start_index + 1}-{self.end_index + 1}段]"

    def to_href(self) -> str:
        """生成sidecar查表key"""
        return f"source://{self.chapter_index}/{self.start_index}"


@dataclass
class Paragraph:
    """段落"""
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    text: str = ""
    source: Optional[SourceLocation] = None  # 来源坐标（精简版有，原版无）


@dataclass
class Chapter:
    """章节"""
    index: int                          # 章节序号（0-based）
    title: str = ""
    paragraphs: list[Paragraph] = field(default_factory=list)
    summary: str = ""                   # 章节一句话总结（提炼后生成）
    original_word_count: int = 0        # 原文字符数
    distilled_word_count: int = 0       # 精简后字符数

    @property
    def compression_ratio(self) -> float:
        """实际压缩比"""
        if self.original_word_count == 0:
            return 0.0
        return self.distilled_word_count / self.original_word_count


@dataclass
class Book:
    """一本书"""
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    title: str = ""
    author: str = ""
    file_path: str = ""                 # 原始EPUB路径
    chapters: list[Chapter] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)  # EPUB原始metadata

    @property
    def total_word_count(self) -> int:
        return sum(ch.original_word_count for ch in self.chapters)

    @property
    def chapter_count(self) -> int:
        return len(self.chapters)


@dataclass
class DisplayBlockKind(Enum):
    """RecycleView块类型"""
    HEADING = "heading"      # 章节大标题
    SUMMARY = "summary"      # 章节一句话总结
    META = "meta"            # 压缩比等元信息
    PARAGRAPH = "paragraph"  # 普通正文段
    ANCHOR = "anchor"        # 原书锚点（可点击）


@dataclass
class DisplayBlock:
    """阅读视图的最小渲染单元
    由 reader_parser 从精简 EPUB 的 XHTML 解析得到，
    喂给 RecycleView 的 data 列表。
    """
    kind: DisplayBlockKind
    text: str
    href: str = ""           # 仅 ANCHOR 有效，对应 sidecar key
    block_id: str = ""       # 唯一标识，RecycleView 复用判重用
    height: int = 0          # 预计算高度（按字符数×字号估算），避免texture_size延迟


@dataclass
class DistillProject:
    """一次提炼任务"""
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    book: Book = field(default_factory=Book)
    level: CompressionLevel = CompressionLevel.STANDARD
    distilled_book: Optional[Book] = None  # 精简版结果
    output_path: str = ""                   # 输出EPUB路径
    total_cost: float = 0.0                # API总费用（美元）
    processed_chapters: int = 0             # 已处理章节数
    status: str = "pending"                 # pending/processing/completed/failed
```

---

## 4. LLM调用策略

### 4.1 API配置

```python
# models/config.py

@dataclass
class AppConfig:
    # LLM配置
    api_key: str = ""
    api_base_url: str = "https://api.deepseek.com"  # 默认DeepSeek
    model: str = "deepseek-v4-flash"                 # 默认flash，省钱
    temperature: float = 0.3                          # 低温度，保证输出稳定
    max_tokens: int = 4096                            # 单次最大输出

    # 提炼配置
    default_level: CompressionLevel = CompressionLevel.STANDARD

    # 缓存配置
    cache_dir: str = ""  # 提炼结果缓存目录

    # 并发与重试
    max_concurrent_chapters: int = 3   # 同时处理的章节数（API限速友好）
    max_retries: int = 3                # 单章最大重试次数
    retry_base_delay: float = 2.0       # 指数退避基准秒数

    # 长章节切分
    max_input_tokens_per_request: int = 6000  # 超过则切分；预留system+输出token
```

### 4.2 Prompt设计

```python
# prompts/distill_prompt.py

SYSTEM_PROMPT = """你是一位专业的书籍编辑和知识提炼专家。你的任务是将非虚构类书籍的章节内容进行深度精简，保留核心信息，去除冗余。

## 原则
1. 保留作者的核心论点、关键数据、重要结论
2. 保留不可替代的案例和证据（但压缩叙述细节）
3. 去除重复论证、过渡性文字、客套铺垫
4. 保持逻辑链条完整——因果关系、论证结构不能断
5. 输出必须是连贯的中文文本，不是要点列表

## 格式要求
- 每个精简段落之间用空行分隔
- 段落内不要使用编号列表，保持叙述流畅
- 保留关键数据和引用时的原文表述"""

# 按压缩档位的差异化指令
LEVEL_INSTRUCTIONS = {
    "brief": """
【精简模式 — 压缩至原文的约1/10】
- 只保留最核心的论点和结论
- 案例只保留1个最具代表性的
- 数据只保留最关键的2-3个
- 去除所有过渡和铺垫文字
""",
    "standard": """
【标准模式 — 压缩至原文的约1/5】
- 保留核心论点和主要论据
- 保留2-3个重要案例（压缩细节）
- 保留关键数据
- 保留必要的逻辑过渡
""",
    "deep": """
【深度模式 — 压缩至原文的约1/3】
- 保留所有核心论点和论据
- 保留大部分案例（压缩叙述细节）
- 保留所有关键数据
- 保留完整逻辑链条
- 只去除明显的重复和冗余铺垫
""",
}


def build_chapter_prompt(
    chapter_title: str,
    chapter_content: str,
    level: str,
    chapter_index: int,
    total_chapters: int
) -> list[dict]:
    """构建单章节提炼的完整prompt"""
    return [
        {"role": "system", "content": SYSTEM_PROMPT + "\n" + LEVEL_INSTRUCTIONS[level]},
        {"role": "user", "content": f"""请精简以下章节内容。

== 书籍信息 ==
章节：第{chapter_index + 1}章 / 共{total_chapters}章 —— {chapter_title}
压缩档位：{level}

== 原文内容 ==
{chapter_content}

== 要求 ==
1. 先输出一句话总结本章核心内容（用 【总结】 开头，单独一行）
2. 空一行后输出精简后的正文
3. 精简后的篇幅应控制在原文的相应压缩比范围内
4. 保持叙述连贯，不要用要点列表"""}
    ]
```

### 4.3 调用流程

```python
# services/llm_client.py

import asyncio
import httpx
import logging
from typing import AsyncIterator

logger = logging.getLogger("llm_client")


class LLMClient:
    """LLM API调用封装（带重试+限速+长章节切分）"""

    # 429/5xx 触发重试；4xx 中仅 408/429 重试
    RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}

    def __init__(self, config: AppConfig):
        self.config = config
        # 连接池大小 = 并发数 + 余量
        limits = httpx.Limits(
            max_connections=config.max_concurrent_chapters + 2,
            max_keepalive_connections=config.max_concurrent_chapters,
        )
        self.client = httpx.AsyncClient(timeout=120.0, limits=limits)
        # 信号量控制并发
        self._semaphore = asyncio.Semaphore(config.max_concurrent_chapters)

    async def distill_chapter(
        self,
        chapter_title: str,
        chapter_content: str,
        level: str,
        chapter_index: int,
        total_chapters: int,
    ) -> dict:
        """
        提炼单个章节（自动重试 + 长章节切分）
        Returns: {"summary": str, "content": str, "input_tokens": int, "output_tokens": int}
        """
        # 长章节切分
        chunks = self._split_chunks(chapter_content)
        if len(chunks) == 1:
            return await self._call_with_retry(
                chapter_title, chunks[0], level, chapter_index, total_chapters
            )

        # 多 chunk：先提炼各段，再合并再精炼
        chunk_results = await asyncio.gather(*[
            self._call_with_retry(
                chapter_title, chunk, level, chapter_index, total_chapters,
                is_partial=True,
            )
            for chunk in chunks
        ])
        merged_content = "\n\n".join(r["content"] for r in chunk_results)
        # 合并后再过一遍做整体连贯
        final = await self._call_with_retry(
            chapter_title, merged_content, level, chapter_index, total_chapters,
            is_merge=True,
        )
        return final

    async def _call_with_retry(
        self, chapter_title, content, level, idx, total,
        is_partial=False, is_merge=False,
    ) -> dict:
        """单次API调用 + 指数退避重试"""
        async with self._semaphore:
            last_err = None
            for attempt in range(1, self.config.max_retries + 1):
                try:
                    return await self._do_request(
                        chapter_title, content, level, idx, total
                    )
                except httpx.HTTPStatusError as e:
                    last_err = e
                    if e.response.status_code not in self.RETRYABLE_STATUS:
                        raise RuntimeError(
                            f"API错误 {e.response.status_code}: {e.response.text[:200]}"
                        ) from e
                except (httpx.TimeoutException, httpx.NetworkError) as e:
                    last_err = e

                delay = self.config.retry_base_delay * (2 ** (attempt - 1))
                logger.warning(
                    "第%d次重试（%s） 等待%.1fs", attempt, type(last_err).__name__, delay
                )
                await asyncio.sleep(delay)

            raise RuntimeError(
                f"重试{self.config.max_retries}次仍失败: {last_err}"
            )

    async def _do_request(
        self, chapter_title, content, level, idx, total
    ) -> dict:
        """实际HTTP调用"""
        messages = build_chapter_prompt(
            chapter_title, content, level, idx, total
        )
        response = await self.client.post(
            f"{self.config.api_base_url}/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.config.model,
                "messages": messages,
                "temperature": self.config.temperature,
                "max_tokens": self.config.max_tokens,
            },
        )
        response.raise_for_status()
        data = response.json()

        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})

        summary, body = self._parse_output(text)
        return {
            "summary": summary,
            "content": body,
            "input_tokens": usage.get("prompt_tokens", 0),
            "output_tokens": usage.get("completion_tokens", 0),
        }

    def _split_chunks(self, content: str) -> list[str]:
        """按段落切分长章节，控制单次输入不超过 token 上限"""
        max_chars = int(self.config.max_input_tokens_per_request / 1.5)
        paragraphs = [p for p in content.split("\n\n") if p.strip()]
        chunks, current, current_len = [], [], 0
        for p in paragraphs:
            p_len = len(p)
            if current and current_len + p_len > max_chars:
                chunks.append("\n\n".join(current))
                current, current_len = [p], p_len
            else:
                current.append(p)
                current_len += p_len
        if current:
            chunks.append("\n\n".join(current))
        return chunks

    def _parse_output(self, text: str) -> tuple[str, str]:
        """解析提炼输出，分离总结和正文"""
        lines = text.strip().split("\n")
        summary = ""
        content_start = 0

        for i, line in enumerate(lines):
            if line.strip().startswith("【总结】"):
                summary = line.strip().replace("【总结】", "").strip()
                content_start = i + 1
                break

        while content_start < len(lines) and not lines[content_start].strip():
            content_start += 1

        content = "\n".join(lines[content_start:]).strip()
        return summary, content

    async def close(self):
        await self.client.aclose()
```

### 4.4 成本估算

```python
# services/cost_calculator.py

class CostCalculator:
    """API费用估算

    提供两套入口，避免预估和实付口径不一致：
    - estimate_by_chars(): 提炼前用字符数粗估（用于UI显示）
    - compute_by_tokens(): 提炼后用API真实token计算（用于最终对账）
    """

    # DeepSeek V4 定价（美元/百万token）
    PRICING = {
        "deepseek-v4-flash": {"input": 0.14, "output": 0.28},
        "deepseek-v4-pro":   {"input": 0.435, "output": 0.87},
    }

    # 中文约 1.5 token/字（粗估，用于提炼前的UI预估）
    ZH_TOKENS_PER_CHAR = 1.5

    @classmethod
    def estimate_by_chars(
        cls, model: str, total_input_chars: int, total_output_chars: int
    ) -> float:
        """按字符数粗估，UI 启动提炼前展示"""
        pricing = cls.PRICING.get(model, cls.PRICING["deepseek-chat"])
        input_tokens = total_input_chars * cls.ZH_TOKENS_PER_CHAR
        output_tokens = total_output_chars * cls.ZH_TOKENS_PER_CHAR
        return cls._compute(model, int(input_tokens), int(output_tokens))

    @classmethod
    def compute_by_tokens(cls, model: str, input_tokens: int, output_tokens: int) -> float:
        """按 API 真实 token 数计算，提炼后对账用"""
        return cls._compute(model, input_tokens, output_tokens)

    @classmethod
    def _compute(cls, model: str, input_tokens: int, output_tokens: int) -> float:
        pricing = cls.PRICING.get(model, cls.PRICING["deepseek-chat"])
        cost = (
            input_tokens * pricing["input"]
            + output_tokens * pricing["output"]
        ) / 1_000_000
        return round(cost, 4)

    @classmethod
    def format_cost(cls, cost: float) -> str:
        """格式化费用显示（1元=100分=10角）"""
        if cost < 0.001:
            return "不到1分钱"
        elif cost < 1:
            fen = cost * 100  # 美元cents? 不，这里cost单位是美元
            # 1 USD ≈ 7.2 CNY（粗略），折算成人民币分
            cny_fen = fen * 7.2
            return f"约{cny_fen:.1f}分钱"
        else:
            cny = cost * 7.2
            return f"约{cny:.2f}元"
```

---

## 5. EPUB解析与生成

### 5.1 解析

```python
# services/epub_parser.py

import ebooklib
from ebooklib import epub
from bs4 import BeautifulSoup
import re


class EPUBParser:
    """EPUB文件解析器"""

    def parse(self, file_path: str) -> Book:
        """解析EPUB文件，返回Book对象"""
        book_epub = epub.read_epub(file_path)

        book = Book(
            title=self._get_metadata(book_epub, "title"),
            author=self._get_metadata(book_epub, "creator"),
            file_path=file_path,
            metadata=dict(book_epub.get_metadata("DC", "title")),
        )

        chapters = self._extract_chapters(book_epub)
        book.chapters = chapters

        return book

    def _get_metadata(self, book_epub, field: str) -> str:
        """提取EPUB元数据"""
        try:
            values = book_epub.get_metadata("DC", field)
            return values[0][0] if values else ""
        except Exception:
            return ""

    def _extract_chapters(self, book_epub) -> list[Chapter]:
        """从EPUB中提取章节"""
        chapters = []
        chapter_index = 0

        for item in book_epub.get_items_of_type(ebooklib.ITEM_DOCUMENT):
            content = item.get_content()
            soup = BeautifulSoup(content, "html.parser")

            # 提取文本
            text = soup.get_text(separator="\n").strip()
            if not text or len(text) < 50:  # 跳过空章节/版权页等
                continue

            # 尝试提取章节标题
            title = self._extract_title(soup)

            # 按段落拆分
            paragraphs = self._split_paragraphs(text)

            chapter = Chapter(
                index=chapter_index,
                title=title or f"第{chapter_index + 1}章",
                paragraphs=[
                    Paragraph(text=p) for p in paragraphs
                ],
                original_word_count=len(text),
            )
            chapters.append(chapter)
            chapter_index += 1

        return chapters

    def _extract_title(self, soup: BeautifulSoup) -> str:
        """从HTML中提取章节标题"""
        # 优先找 h1, h2 标签
        for tag in ["h1", "h2", "h3"]:
            heading = soup.find(tag)
            if heading:
                return heading.get_text().strip()
        return ""

    def _split_paragraphs(self, text: str) -> list[str]:
        """将文本按段落拆分，清洗空白"""
        # 按双换行或多个空行拆分
        raw = re.split(r"\n\s*\n", text)
        # 清洗：去除首尾空白、空段落
        return [p.strip() for p in raw if p.strip() and len(p.strip()) > 10]
```

### 5.2 生成精简版EPUB

```python
# services/epub_generator.py

import ebooklib
import json
from ebooklib import epub


class EPUBGenerator:
    """生成精简版EPUB（含原文片段sidecar）"""

    def generate(self, project: DistillProject) -> str:
        """
        从DistillProject生成精简版EPUB
        同时写入 snippets.json 作为原文片段 sidecar
        Returns: 输出文件路径
        """
        book = epub.EpubBook()

        book.set_identifier(f"distilled-{project.id}")
        book.set_title(f"【精简版】{project.book.title}")
        book.set_language("zh")
        book.add_author(project.book.author)

        style = self._get_css()
        css = epub.EpubItem(
            uid="style",
            file_name="style/default.css",
            media_type="text/css",
            content=style,
        )
        book.add_item(css)

        # 收集原文片段（生成 XHTML 和 sidecar 共享）
        snippets_index: dict[str, dict] = {}
        spine = ["nav"]
        toc = []

        for ch in project.distilled_book.chapters:
            chapter_html, chapter_snippets = self._build_chapter_html(ch)
            snippets_index.update(chapter_snippets)

            chapter_epub = epub.EpubHtml(
                title=ch.title,
                file_name=f"chapter_{ch.index:03d}.xhtml",
                lang="zh",
            )
            chapter_epub.content = chapter_html
            chapter_epub.add_item(css)
            book.add_item(chapter_epub)
            spine.append(chapter_epub)
            toc.append(epub.Link(
                chapter_epub.file_name,
                f"第{ch.index + 1}章 {ch.title}",
                f"ch{ch.index}",
            ))

        book.toc = toc
        book.spine = spine
        book.add_item(epub.EpubNcx())
        book.add_item(epub.EpubNav())

        # ——— 写入原文片段 sidecar ———
        snippets_item = epub.EpubItem(
            uid="snippets",
            file_name="snippets.json",
            media_type="application/json",
            content=json.dumps(
                {"version": 1, "snippets": snippets_index},
                ensure_ascii=False,
            ).encode("utf-8"),
        )
        book.add_item(snippets_item)

        output_path = project.output_path or f"distilled_{project.book.id}.epub"
        epub.write_epub(output_path, book)
        return output_path

    def _build_chapter_html(self, chapter: Chapter) -> tuple[str, dict[str, dict]]:
        """构建单章节HTML，返回 (html, snippets_dict)
        snippets_dict: { href -> {chapter_title, paragraph_range, text} }
        """
        snippets: dict[str, dict] = {}
        paragraphs_html = []

        for para in chapter.paragraphs:
            paragraphs_html.append(f"<p>{para.text}</p>")

            # 锚点：href 作为 sidecar 查表 key
            if para.source:
                href = para.source.to_href()
                anchor_html = (
                    f'<p class="source-anchor">'
                    f'<a href="{href}">'
                    f'📖 {para.source.to_anchor_text()}</a></p>'
                )
                snippets[href] = {
                    "chapter_title": para.source.chapter_title,
                    "paragraph_range": [para.source.start_index, para.source.end_index],
                    "text": para.source.original_text,
                }
            else:
                anchor_html = ""

            paragraphs_html.append(anchor_html)

        header = f"""
<div class="chapter-header">
    <h1>第{chapter.index + 1}章 {chapter.title}</h1>
    <p class="summary">{chapter.summary}</p>
    <p class="compression-info">压缩比 {chapter.compression_ratio:.0%} · 原文{chapter.original_word_count}字 → {chapter.distilled_word_count}字</p>
</div>
"""
        body = "\n".join(paragraphs_html)
        html = f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" lang="zh">
<head><title>{chapter.title}</title></head>
<body>
{header}
{body}
</body>
</html>"""
        return html, snippets

    def _get_css(self) -> bytes:
        """默认样式（标准EPUB阅读器可读，App内样式由Kivy控制）"""
        return """
body { font-family: serif; line-height: 1.8; margin: 1em; }
h1 { font-size: 1.5em; margin-bottom: 0.3em; }
.summary { color: #555; font-style: italic; margin-bottom: 0.5em; }
.compression-info { color: #999; font-size: 0.85em; margin-bottom: 1em; }
.source-anchor { text-align: right; margin: 0.3em 0 1em 0; }
.source-anchor a { color: #8B4513; text-decoration: none; font-size: 0.85em; }
.source-anchor a:hover { text-decoration: underline; }
""".encode("utf-8")
```

### 5.3 阅读端解析

```python
# services/reader_parser.py

import json
import ebooklib
from ebooklib import epub
from bs4 import BeautifulSoup

from models.book import DisplayBlock, DisplayBlockKind


class ReaderParser:
    """解析精简版EPUB → 阅读视图数据

    输出：
    - chapters: list[ChapterView]   每章的 DisplayBlock 列表
    - snippets: dict[href -> dict]  原文片段查表（与 EPUB 内 snippets.json 等价）

    注意：解析在分帧进行（kivy.clock.schedule_once），
    避免大书一次性解析阻塞 UI。
    """

    AVG_CHAR_PER_LINE = 28   # 中文每行约 28 字（取决于字号）
    LINE_HEIGHT_RATIO = 1.8  # 与 CSS line-height 一致

    def parse(self, epub_path: str) -> tuple[list[dict], dict]:
        """同步解析入口（在子线程或分帧任务中调用）"""
        book = epub.read_epub(epub_path)
        snippets = self._load_snippets(book)
        chapters = []

        for item in book.get_items_of_type(ebooklib.ITEM_DOCUMENT):
            html = item.get_content().decode("utf-8")
            blocks = self._parse_xhtml(html, font_size=16)
            if blocks:
                chapters.append({
                    "file_name": item.file_name,
                    "title": self._extract_title(blocks),
                    "blocks": blocks,
                })
        return chapters, snippets

    def _load_snippets(self, book) -> dict:
        for item in book.get_items_of_type(ebooklib.ITEM_DOCUMENT):
            if item.file_name == "snippets.json":
                return json.loads(item.get_content().decode("utf-8"))["snippets"]
        return {}

    def _parse_xhtml(self, html: str, font_size: int) -> list[DisplayBlock]:
        soup = BeautifulSoup(html, "html.parser")
        blocks = []

        for elem in soup.find_all(["h1", "p"]):
            if elem.name == "h1":
                blocks.append(self._mk_block(
                    DisplayBlockKind.HEADING, elem.get_text().strip(),
                    font_size * 1.5, kind_hint="heading",
                ))
                continue

            cls = elem.get("class", [])
            text = elem.get_text().strip()
            if not text:
                continue

            if "summary" in cls:
                kind, fs = DisplayBlockKind.SUMMARY, int(font_size * 0.85)
            elif "compression-info" in cls:
                kind, fs = DisplayBlockKind.META, int(font_size * 0.75)
            elif "source-anchor" in cls:
                a = elem.find("a")
                href = a.get("href", "") if a else ""
                kind, fs = DisplayBlockKind.ANCHOR, int(font_size * 0.85)
                block = self._mk_block(kind, a.get_text().strip() if a else text, fs, kind_hint="anchor")
                block.href = href
                block.block_id = href
                blocks.append(block)
                continue
            else:
                kind, fs = DisplayBlockKind.PARAGRAPH, font_size

            blocks.append(self._mk_block(kind, text, fs))

        return blocks

    def _mk_block(self, kind, text, font_size, kind_hint=None) -> DisplayBlock:
        """构造 DisplayBlock，预计算高度避免 Kivy texture_size 延迟"""
        # 估算行数
        lines = max(1, len(text) // self.AVG_CHAR_PER_LINE + 1)
        # heading / anchor / meta 有额外 padding
        extra = {"heading": 16, "summary": 8, "meta": 6, "anchor": 8}.get(kind_hint or kind.value, 4)
        height = int(lines * font_size * self.LINE_HEIGHT_RATIO) + extra

        return DisplayBlock(
            kind=kind,
            text=text,
            block_id=f"{kind.value}-{len(text)}-{hash(text) & 0xffff:04x}",
            height=height,
        )

    @staticmethod
    def _extract_title(blocks: list[DisplayBlock]) -> str:
        for b in blocks:
            if b.kind == DisplayBlockKind.HEADING:
                return b.text
        return ""
```

---

## 6. 核心控制器

### 6.1 提炼控制器（最关键）

```python
# controllers/distill_controller.py

import asyncio
import logging
from typing import Callable, Optional

from services.checkpoint_store import CheckpointStore

logger = logging.getLogger("distill_controller")


class DistillController:
    """AI提炼流程调度
    特性：
    - 并发处理（受配置 max_concurrent_chapters 限流）
    - 自动重试（由 LLMClient 处理）
    - 断点续跑（每章完成即写盘）
    - 进度回调（线程安全，通过 Kivy Clock 投递到主线程）
    """

    def __init__(
        self,
        llm_client: LLMClient,
        config: AppConfig,
        checkpoint_store: CheckpointStore,
    ):
        self.llm = llm_client
        self.config = config
        self.checkpoint = checkpoint_store
        self._cancel_event = asyncio.Event()

    def cancel(self):
        """外部调用，请求取消当前任务"""
        self._cancel_event.set()

    async def run(
        self,
        project: DistillProject,
        on_progress: Optional[Callable] = None,
        on_chapter_done: Optional[Callable] = None,
    ) -> DistillProject:
        """
        执行完整提炼流程
        启动前会自动加载断点，已完成的章节会跳过。
        """
        self._cancel_event.clear()
        project.status = "processing"

        # 加载已有断点
        completed = await self.checkpoint.load_completed(project.id)
        if completed and project.distilled_book is None:
            project.distilled_book = self._restore_distilled_book(project, completed)

        chapters = project.book.chapters
        total = len(chapters)
        # 待处理：排除已完成的
        pending = [i for i in range(total) if i not in completed]
        logger.info("提炼启动: 总%d章，待处理%d章", total, len(pending))

        # 限流信号量
        sem = asyncio.Semaphore(self.config.max_concurrent_chapters)

        async def process_one(idx: int):
            if self._cancel_event.is_set():
                return
            async with sem:
                if self._cancel_event.is_set():
                    return
                chapter = chapters[idx]
                try:
                    result = await self._distill_chapter(
                        chapter, project.level, idx, total
                    )
                    distilled_chapter = self._build_distilled_chapter(
                        chapter, result, idx
                    )

                    # 写盘（断点）
                    await self.checkpoint.save_chapter(project.id, idx, distilled_chapter, result)

                    # 累计费用（用 API 真实 token，避免预估口径不一致）
                    cost = CostCalculator.compute_by_tokens(
                        self.config.model,
                        result["input_tokens"],
                        result["output_tokens"],
                    )
                    project.total_cost += cost
                    project.processed_chapters = len(completed) + 1

                    if on_chapter_done:
                        on_chapter_done(idx, result)
                    if on_progress:
                        on_progress(project.processed_chapters, total)

                except Exception as e:
                    logger.error("第%d章失败: %s", idx + 1, e)
                    project.status = "failed"
                    raise

        # 并发跑
        tasks = [asyncio.create_task(process_one(i)) for i in pending]
        try:
            await asyncio.gather(*tasks)
        except Exception:
            # 部分失败时，gather 不会自动取消其他任务，需要手动 cancel
            for t in tasks:
                t.cancel()
            raise

        if self._cancel_event.is_set():
            project.status = "cancelled"
            raise asyncio.CancelledError()

        project.status = "completed"
        return project

    async def _distill_chapter(
        self, chapter: Chapter, level: CompressionLevel, index: int, total: int
    ) -> dict:
        content = "\n\n".join(p.text for p in chapter.paragraphs)
        return await self.llm.distill_chapter(
            chapter_title=chapter.title,
            chapter_content=content,
            level=level.value,
            chapter_index=index,
            total_chapters=total,
        )

    def _build_distilled_chapter(
        self, original: Chapter, result: dict, index: int
    ) -> Chapter:
        """构建精简版章节对象，原文坐标改为范围记录"""
        raw_paragraphs = [
            p.strip() for p in result["content"].split("\n\n") if p.strip()
        ]
        n_orig = max(len(original.paragraphs), 1)
        n_new = max(len(raw_paragraphs), 1)

        paragraphs = []
        for j, text in enumerate(raw_paragraphs):
            # 范围估算：均分原文章节给各精简段
            start = int(j / n_new * n_orig)
            end = int((j + 1) / n_new * n_orig) - 1
            end = min(max(end, start), n_orig - 1)

            # 拼接该范围内的原文片段
            original_slice = "\n\n".join(
                original.paragraphs[k].text
                for k in range(start, end + 1)
                if k < len(original.paragraphs)
            )

            source = SourceLocation(
                chapter_index=index,
                chapter_title=original.title,
                start_index=start,
                end_index=end,
                original_text=original_slice,
            )
            paragraphs.append(Paragraph(text=text, source=source))

        return Chapter(
            index=index,
            title=original.title,
            paragraphs=paragraphs,
            summary=result["summary"],
            original_word_count=original.original_word_count,
            distilled_word_count=len(result["content"]),
        )

    def _restore_distilled_book(
        self, project: DistillProject, completed: dict[int, Chapter]
    ) -> Book:
        """从断点恢复精简版Book"""
        book = Book(
            title=f"【{project.level.value}】{project.book.title}",
            author=project.book.author,
        )
        for i in sorted(completed.keys()):
            book.chapters.append(completed[i])
        return book
```

### 6.2 Kivy ↔ asyncio 桥接

```python
# controllers/kivy_async_bridge.py

import asyncio
from functools import partial
from kivy.clock import Clock


def run_async(coro, on_done=None, on_error=None):
    """从 Kivy 主线程启动一个 asyncio 协程

    用法：
        run_async(
            controller.run(project, on_progress=self._on_progress),
            on_done=lambda p: setattr(self, 'project', p),
            on_error=lambda e: self._show_error(str(e)),
        )
    """
    def _done(task):
        try:
            result = task.result()
            if on_done:
                Clock.schedule_once(lambda dt: on_done(result), 0)
        except Exception as e:
            if on_error:
                Clock.schedule_once(lambda dt: on_error(e), 0)
            else:
                raise

    # Android 上需要明确指定事件循环策略
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    task = loop.create_task(coro)
    task.add_done_callback(_done)
    return task


def schedule_progress(callback, *args):
    """将进度回调投递到 Kivy 主线程（线程安全）"""
    Clock.schedule_once(partial(callback, *args), 0)
```

---

## 7. UI页面设计

### 7.1 页面流程

```
首页（书架）
  ├─ 导入EPUB → 导入页 → 解析完成 → 处理页
  └─ 打开已有项目 → 处理页/阅读页

处理页
  ├─ 显示章节列表 + 原文字数
  ├─ 选择压缩档位
  ├─ 显示预估费用
  ├─ [开始提炼] → 进度页 → 完成 → 阅读页
  └─ [中途取消]

阅读页
  ├─ 章节目录侧边栏
  ├─ 正文展示（类似电子书阅读器）
  ├─ 点击锚点 → 弹出原文对照
  └─ [导出EPUB]

设置页
  ├─ API Key 配置
  ├─ 模型选择（flash/pro）
  └─ 缓存管理
```

### 7.2 Kivy页面骨架

**KV语言布局文件** (`views/processing.kv`):

```kv
<ProcessingScreen>:
    name: "processing"

    ScrollView:
        BoxLayout:
            orientation: "vertical"
            padding: dp(20)
            spacing: dp(12)
            size_hint_y: None
            height: self.minimum_height

            Label:
                text: root.book_title
                font_size: sp(20)
                bold: True
                size_hint_y: None
                height: dp(30)
                halign: "left"
                text_size: self.size

            Label:
                text: root.book_info
                font_size: sp(13)
                color: 0.4, 0.4, 0.4, 1
                size_hint_y: None
                height: dp(20)
                halign: "left"
                text_size: self.size

            Widget:
                size_hint_y: None
                height: dp(1)

            Label:
                text: "压缩档位"
                font_size: sp(16)
                bold: True
                size_hint_y: None
                height: dp(28)
                halign: "left"
                text_size: self.size

            Spinner:
                id: level_spinner
                text: "标准 (~1/5)"
                values: ["精简 (~1/10)", "标准 (~1/5)", "深度 (~1/3)"]
                size_hint_y: None
                height: dp(44)
                on_text: root.on_level_change(self.text)

            Widget:
                size_hint_y: None
                height: dp(1)

            BoxLayout:
                orientation: "vertical"
                size_hint_y: None
                height: dp(70)
                padding: dp(12)
                canvas.before:
                    Color:
                        rgba: 0.9, 0.95, 1, 1
                    RoundedRectangle:
                        pos: self.pos
                        size: self.size
                        radius: [dp(8)]

                Label:
                    text: "预估费用"
                    font_size: sp(14)
                    bold: True
                    size_hint_y: None
                    height: dp(22)
                    halign: "left"
                    text_size: self.size

                Label:
                    id: cost_label
                    text: root.cost_estimate
                    font_size: sp(13)
                    halign: "left"
                    text_size: self.size
                    valign: "top"

            Widget:
                size_hint_y: None
                height: dp(1)

            Label:
                text: "章节预览"
                font_size: sp(16)
                bold: True
                size_hint_y: None
                height: dp(28)
                halign: "left"
                text_size: self.size

            RecycleView:
                id: chapter_rv
                viewclass: "ChapterItem"
                size_hint_y: None
                height: dp(300)
                data: root.chapter_data

                RecycleBoxLayout:
                    default_size_hint: 1, None
                    default_size: None, dp(56)
                    orientation: "vertical"
                    spacing: dp(4)

            Widget:
                size_hint_y: None
                height: dp(8)

            Button:
                text: "开始提炼"
                size_hint_y: None
                height: dp(48)
                font_size: sp(16)
                on_press: root.on_start_click()
```

**Python Screen类** (`views/processing_view.py`):

```python
"""处理页：显示章节、配置档位、启动提炼"""

import os
from kivy.uix.screenmanager import Screen
from kivy.properties import StringProperty, ListProperty
from kivy.lang import Builder

from models.book import CompressionLevel
from services.cost_calculator import CostCalculator


Builder.load_file(os.path.join(os.path.dirname(__file__), "processing.kv"))


class ProcessingScreen(Screen):
    """处理页Screen"""

    book_title = StringProperty("")
    book_info = StringProperty("")
    cost_estimate = StringProperty("")
    chapter_data = ListProperty([])

    def __init__(self, project: DistillProject, **kwargs):
        super().__init__(**kwargs)
        self.project = project
        self._update_ui()

    def _update_ui(self):
        """根据project数据刷新UI"""
        book = self.project.book
        self.book_title = book.title
        self.book_info = f"{book.chapter_count}章 · {book.total_word_count}字"
        self._update_cost()
        self._update_chapters()

    def _update_cost(self):
        """刷新费用预估（用粗估入口，避免和实付口径冲突）"""
        ratio_map = {"brief": 0.1, "standard": 0.2, "deep": 0.33}
        ratio = ratio_map.get(self.project.level.value, 0.2)
        input_chars = self.project.book.total_word_count
        output_chars = int(input_chars * ratio)
        cost = CostCalculator.estimate_by_chars(
            self.project.config.model, input_chars, output_chars
        )
        self.cost_estimate = (
            f"输入约 {input_chars:,} 字 → 输出约 {output_chars:,} 字\n"
            f"预计费用：{CostCalculator.format_cost(cost)}"
        )

    def _update_chapters(self):
        """填充章节列表数据"""
        self.chapter_data = [
            {"text": f"第{ch.index + 1}章 {ch.title}  ({ch.original_word_count}字)"}
            for ch in self.project.book.chapters
        ]

    def on_level_change(self, spinner_text: str):
        """档位切换回调"""
        level_map = {
            "精简 (~1/10)": CompressionLevel.BRIEF,
            "标准 (~1/5)": CompressionLevel.STANDARD,
            "深度 (~1/3)": CompressionLevel.DEEP,
        }
        self.project.level = level_map.get(spinner_text, CompressionLevel.STANDARD)
        self._update_cost()

    def on_start_click(self):
        """开始提炼按钮：通过 Kivy-asyncio 桥启动"""
        from controllers.kivy_async_bridge import run_async
        run_async(
            self.controller.run(self.project, on_progress=self._on_progress),
            on_done=self._on_distill_done,
            on_error=self._on_distill_error,
        )

    def _on_progress(self, processed, total):
        # 刷新UI进度条
        ...

    def _on_distill_done(self, project):
        # 跳转到阅读页
        ...

    def _on_distill_error(self, exc):
        self.ids.status_label.text = f"提炼失败: {exc}"
```

### 7.3 阅读页架构（核心：RecycleView + sidecar）

> **设计决策**：所有阅读交互在自家 Kivy 阅读器中完成，**不依赖** 标准 EPUB 阅读器。
> 锚点不再用 `source://` 自定义协议，而是**嵌入式** sidecar JSON 查表（见 5.2）。

#### 7.3.1 数据流

```
精简 EPUB 文件
 ├─ chapter_000.xhtml ... chapter_N.xhtml   # 章节 XHTML（含锚点 href）
 └─ snippets.json                            # 原文片段 sidecar
                                             # { "source://0/0": {text, range, ...} }

启动阅读
  → ReaderParser.parse() → (chapters, snippets)   # 在子线程执行
  → ReadingScreen 持有 chapters + snippets
  → 用户点击锚点 → 查 snippets[href] → SnippetModal 显示
```

#### 7.3.2 RecycleView 渲染块（`views/widgets/display_block.kv`）

```kv
#:kivy 2.3.0
#:import dp kivy.metrics.dp
#:import sp kivy.metrics.sp

# 5 种 kind 共享一个 widget，通过 properties 切换样式
<DisplayBlockView>:
    orientation: "vertical"
    padding: 0, dp(2)
    size_hint_y: None
    height: self.minimum_height

    canvas.before:
        # 锚点块左侧色条
        Color:
            rgba: root.accent_strip_color if root.kind == "anchor" else (0, 0, 0, 0)
        Rectangle:
            pos: self.x, self.y
            size: dp(3), self.height
        # 块背景
        Color:
            rgba: root.bg_color
        Rectangle:
            pos: self.pos
            size: self.size

    BoxLayout:
        orientation: "horizontal"
        padding: root.h_padding, root.v_padding
        size_hint_y: None
        height: self.minimum_height

        Label:
            text: root.display_text
            font_size: root.font_size
            color: root.text_color
            text_size: self.width, None
            size_hint_y: None
            height: self.texture_size[1] + dp(4)
            halign: root.halign
            valign: "top"
            markup: True

        Label:
            text: "›" if root.kind == "anchor" else ""
            font_size: sp(18)
            color: root.accent_strip_color if root.kind == "anchor" else (0, 0, 0, 0)
            size_hint_x: None
            width: dp(20) if root.kind == "anchor" else 0
            halign: "right"
            valign: "middle"
```

```python
# views/widgets/display_block.py

from kivy.uix.boxlayout import BoxLayout
from kivy.properties import StringProperty, NumericProperty, ListProperty, BooleanProperty


class DisplayBlockView(BoxLayout):
    """RecycleView 渲染块（5 种 kind 共享）"""
    __events__ = ('on_anchor_click',)

    kind = StringProperty("paragraph")
    display_text = StringProperty("")
    font_size = NumericProperty(16)
    text_color = ListProperty([0.1, 0.1, 0.1, 1])
    bg_color = ListProperty([0, 0, 0, 0])
    h_padding = NumericProperty(0)
    v_padding = NumericProperty(4)
    halign = StringProperty("left")
    accent_strip_color = ListProperty([0, 0, 0, 0])

    def on_anchor_click(self, *args):
        # 由 ReadingScreen 注入回调
        pass
```

#### 7.3.3 阅读页主布局（`views/reading.kv` 节选）

```kv
<ReadingScreen>:
    name: "reading"

    canvas.before:
        Color:
            rgba: root.bg_color
        Rectangle:
            pos: self.pos
        size: self.size

    BoxLayout:
        orientation: "vertical"

        # 顶栏：返回 / 标题 / 目录 / 字号 / 主题
        BoxLayout:
            size_hint_y: None
            height: dp(52)
            canvas.before:
                Color:
                    rgba: root.topbar_color
                Rectangle:
                    pos: self.pos
                    size: self.size

            IconButton: { text: "←", on_release: root.on_back() }
            Label:        { text: root.chapter_title, font_size: sp(15), bold: True }
            IconButton:   { text: "☰", on_release: root.toggle_drawer() }
            IconButton:   { text: "A-", on_release: root.font_smaller() }
            IconButton:   { text: "A+", on_release: root.font_bigger() }
            IconButton:   { text: root.theme_icon, on_release: root.toggle_theme() }

        # 章节抽屉
        ChapterDrawer:
            id: drawer
            size_hint: 1, None
            height: 0
            opacity: 0
            disabled: True

        # 正文（RecycleView）
        ScrollView:
            BoxLayout:
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                padding: dp(20), dp(12)

                # 章节大标题（不在 RecycleView 内，避免滚动冲突）
                Label:
                    text: root.chapter_heading_text
                    font_size: sp(24)
                    bold: True
                    size_hint_y: None
                    height: self.texture_size[1] + dp(12)
                    text_size: self.width, None
                    halign: "left"
                    color: root.text_color

                # 块列表
                RecycleView:
                    id: block_rv
                    viewclass: "DisplayBlockView"
                    data: root.block_data
                    size_hint_y: None
                    height: self.minimum_height
                    do_scroll_x: False
                    bar_width: 0

                    RecycleBoxLayout:
                        default_size_hint: 1, None
                        default_size: 0, dp(60)
                        orientation: "vertical"
                        spacing: dp(6)
                        size_hint_y: None
                        height: self.minimum_height

        # 底栏：上一章 / 进度 / 下一章
        BoxLayout:
            size_hint_y: None
            height: dp(48)
            Button:
                text: "← 上一章"
                disabled: root.current_chapter_idx == 0
                on_release: root.prev_chapter()
            Label:
                text: root.progress_text
                size_hint_x: 0.4
            Button:
                text: "下一章 →"
                disabled: root.current_chapter_idx >= root.total_chapters - 1
                on_release: root.next_chapter()

    # 原文片段弹窗（顶层）
    SnippetModal:
        id: snippet_modal
```

#### 7.3.4 关键 Python 端（节选 `views/reading_view.py`）

```python
"""阅读页：精简版阅读 + 锚点弹原文"""

import os
from kivy.uix.screenmanager import Screen
from kivy.properties import StringProperty, ListProperty, NumericProperty
from kivy.lang import Builder
from kivy.clock import Clock, mainthread

from services.reader_parser import ReaderParser
from controllers.kivy_async_bridge import run_async


Builder.load_file(os.path.join(os.path.dirname(__file__), "reading.kv"))


class ReadingScreen(Screen):
    # ——— 数据 ———
    chapter_title = StringProperty("")
    chapter_heading_text = StringProperty("")
    progress_text = StringProperty("1 / 1")
    block_data = ListProperty([])
    current_chapter_idx = NumericProperty(0)
    total_chapters = NumericProperty(1)

    # ——— 主题色（Light 默认） ———
    bg_color = ListProperty([0.99, 0.98, 0.94, 1])
    text_color = ListProperty([0.12, 0.12, 0.12, 1])
    summary_color = ListProperty([0.4, 0.4, 0.4, 1])
    meta_color = ListProperty([0.55, 0.55, 0.55, 1])
    topbar_color = ListProperty([0.95, 0.94, 0.90, 1])
    accent_color = ListProperty([0.55, 0.30, 0.10, 1])
    theme_icon = StringProperty("🌙")

    # ——— 字号（持久化到 config） ———
    base_font_size = NumericProperty(16)

    def __init__(self, epub_path: str, config, **kwargs):
        super().__init__(**kwargs)
        self.epub_path = epub_path
        self.config = config
        self.parser = ReaderParser()
        self.chapters: list[dict] = []
        self.snippets: dict = {}
        self.base_font_size = config.reading_font_size

    def on_enter(self):
        # 异步加载，避免阻塞 UI
        Clock.schedule_once(lambda dt: self._start_load(), 0)

    def _start_load(self):
        run_async(
            self._load_async(),
            on_done=self._on_loaded,
            on_error=lambda e: self._show_error(str(e)),
        )

    async def _load_async(self):
        # 解析在子线程
        import asyncio
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, self.parser.parse, self.epub_path
        )

    @mainthread
    def _on_loaded(self, result):
        self.chapters, self.snippets = result
        self.total_chapters = len(self.chapters)
        self._render_chapter(0)

    def _render_chapter(self, idx: int):
        if not (0 <= idx < self.total_chapters):
            return
        self.current_chapter_idx = idx
        ch = self.chapters[idx]
        self.chapter_title = ch["title"]
        self.chapter_heading_text = ch["title"]
        self.progress_text = f"{idx + 1} / {self.total_chapters}"
        # 转成 RecycleView data
        self.block_data = [
            {
                "kind": b.kind.value,
                "display_text": b.text,
                "font_size": self._kind_font_size(b.kind),
                "text_color": self._kind_text_color(b.kind),
                "bg_color": self._kind_bg_color(b.kind),
                "accent_strip_color": self.accent_color if b.kind.value == "anchor" else [0, 0, 0, 0],
                "h_padding": dp(8),
                "halign": "left" if b.kind.value != "meta" else "left",
                "height": b.height,
            }
            for b in ch["blocks"]
        ]
        # 注入锚点点击回调
        for child in self.ids.block_rv.children:
            if hasattr(child, 'kind') and child.kind == "anchor":
                child.bind(on_anchor_click=self._on_anchor_click)

    def _on_anchor_click(self, instance, *args):
        # RecycleView 复用时回调对象可能不对，统一用 href 传
        pass

    # ——— 用户操作 ———
    def font_bigger(self):
        self.base_font_size = min(self.base_font_size + 2, 28)
        self.config.reading_font_size = self.base_font_size
        self._render_chapter(self.current_chapter_idx)

    def font_smaller(self):
        self.base_font_size = max(self.base_font_size - 2, 12)
        self.config.reading_font_size = self.base_font_size
        self._render_chapter(self.current_chapter_idx)

    def toggle_theme(self):
        # 切换主题色
        if self.bg_color[0] > 0.5:  # 当前是浅色
            self.bg_color = [0.12, 0.12, 0.13, 1]
            self.text_color = [0.92, 0.91, 0.86, 1]
            self.summary_color = [0.7, 0.7, 0.7, 1]
            self.meta_color = [0.55, 0.55, 0.55, 1]
            self.topbar_color = [0.18, 0.18, 0.20, 1]
            self.theme_icon = "☀"
        else:
            self.bg_color = [0.99, 0.98, 0.94, 1]
            self.text_color = [0.12, 0.12, 0.12, 1]
            self.summary_color = [0.4, 0.4, 0.4, 1]
            self.meta_color = [0.55, 0.55, 0.55, 1]
            self.topbar_color = [0.95, 0.94, 0.90, 1]
            self.theme_icon = "🌙"

    def toggle_drawer(self):
        drawer = self.ids.drawer
        if drawer.disabled:
            drawer.size_hint_y = 1
            drawer.height = self.height - dp(52) - dp(48)
            drawer.opacity = 1
            drawer.disabled = False
        else:
            self._close_drawer()

    def _close_drawer(self):
        self.ids.drawer.opacity = 0
        self.ids.drawer.disabled = True

    def prev_chapter(self):
        self._render_chapter(self.current_chapter_idx - 1)

    def next_chapter(self):
        self._render_chapter(self.current_chapter_idx + 1)

    def on_back(self):
        self.manager.current = "home"

    def _show_error(self, msg: str):
        # 顶部 Banner 提示
        ...
```

#### 7.3.5 Kivy 几个坑（必须提前避）

| 坑 | 应对 |
|----|------|
| `RecycleView` 高度需要由 `RecycleBoxLayout.minimum_height` 撑开 | `RecycleView` 自身 `size_hint_y: None; height: self.minimum_height`（指 RecycleBoxLayout 的） |
| 块高度依赖 Label `texture_size`，初始化时延迟导致高度为 0 | `ReaderParser._mk_block()` **预计算高度**（按字符数×字号估算），传进 data 字典 |
| 锚点点击事件在 RecycleView 里要正确传递 | 用 `__events__ = ('on_anchor_click',)` 显式注册，外部 `bind` 回调 |
| Android 状态栏/导航栏遮挡 | 启动时 `Window.on_android` 时顶栏加 `dp(24)`、底栏加 `dp(24)` |
| 字号/主题切换要全量重绘 | 重新调用 `_render_chapter()` 重建 `block_data`（RecycleView 自动回收） |

---

## 8. 依赖清单

```
# requirements.txt

kivy>=2.3.0           # UI框架（跨平台，含Android）
ebooklib>=0.18        # EPUB解析与生成
beautifulsoup4>=4.12  # HTML解析
httpx>=0.27           # 异步HTTP客户端（调用LLM API）
```

### 8.1 打包为Android APK

```bash
# 构建Android APK
buildozer android debug

# 输出目录：./dist/
```

---

## 9. 腾讯App开发规范（Python适配版）

> 以下规范基于腾讯Android开发规范适配Python + Kivy项目，确保代码质量和可维护性。

### 9.1 命名规范

| 类型 | 规范 | 示例 |
|------|------|------|
| 文件名 | snake_case | `epub_parser.py`, `distill_controller.py` |
| 类名 | PascalCase | `EPUBParser`, `DistillController` |
| 函数/方法 | snake_case | `build_chapter_prompt()`, `_parse_output()` |
| 常量 | UPPER_SNAKE_CASE | `SYSTEM_PROMPT`, `LEVEL_INSTRUCTIONS` |
| 私有方法 | 前缀下划线 `_` | `_extract_title()`, `_get_css()` |
| 私有属性 | 前缀双下划线 `__` | `__cache`, `__client` |

### 9.2 代码结构规范

```python
# ✅ 正确：类方法按逻辑分组
class EPUBParser:
    """EPUB文件解析器"""

    # ——— 公开接口 ———

    def parse(self, file_path: str) -> Book:
        """解析EPUB文件"""
        ...

    # ——— 内部方法 ———

    def _get_metadata(self, book_epub, field: str) -> str:
        ...

    def _extract_chapters(self, book_epub) -> list[Chapter]:
        ...


# ❌ 错误：公开和私有方法混在一起，无分组
class EPUBParser:
    def parse(self, file_path): ...
    def _helper1(self): ...
    def public_method(self): ...
    def _helper2(self): ...
```

### 9.3 注释规范

```python
# ✅ 正确：模块级docstring + 关键方法docstring + 复杂逻辑行内注释
"""EPUB解析与生成模块

提供电子书导入和精简版输出功能。
依赖：ebooklib, beautifulsoup4
"""

class EPUBParser:
    """EPUB文件解析器

    支持标准EPUB2/3格式，提取章节结构和文本内容。
    不支持：加密DRM、音频/视频内容。
    """

    def parse(self, file_path: str) -> Book:
        """解析EPUB文件

        Args:
            file_path: EPUB文件的绝对路径

        Returns:
            Book对象，包含章节列表和元数据

        Raises:
            FileNotFoundError: 文件不存在
            ValueError: 不是有效的EPUB文件
        """
        ...


# ❌ 错误：无docstring，无类型标注
class EPUBParser:
    def parse(self, file_path):
        # 打开文件
        book = epub.read_epub(file_path)
        return book
```

### 9.4 错误处理规范

```python
# ✅ 正确：分层捕获，明确异常类型
async def distill_chapter(self, chapter: Chapter, ...) -> dict:
    try:
        result = await self.llm.distill_chapter(...)
    except httpx.TimeoutException:
        raise RuntimeError(f"第{chapter.index + 1}章调用超时，请检查网络")
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 401:
            raise RuntimeError("API Key无效，请在设置中重新配置")
        elif e.response.status_code == 429:
            raise RuntimeError("API调用频率过高，请稍后重试")
        else:
            raise RuntimeError(f"API返回错误 {e.response.status_code}")
    except Exception as e:
        raise RuntimeError(f"第{chapter.index + 1}章处理异常: {e}")


# ❌ 错误：裸except，吞掉所有异常
async def distill_chapter(self, chapter, ...):
    try:
        result = await self.llm.distill_chapter(...)
    except:
        pass  # 谁知道出了什么问题
```

### 9.5 日志规范

```python
# utils/logger.py

import logging

def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(
            "%(asctime)s [%(name)s] %(levelname)s: %(message)s"
        ))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger

# 使用
logger = get_logger("epub_parser")
logger.info("开始解析: %s", file_path)
logger.warning("章节 '%s' 内容过短（%d字），已跳过", title, len(text))
logger.error("EPUB解析失败: %s", str(e))
```

### 9.6 异步规范

```python
# ✅ 正确：IO操作使用async/await，不阻塞主线程
async def run_distill(self, project: DistillProject):
    """异步执行提炼，通过回调通知进度"""
    for i, chapter in enumerate(project.book.chapters):
        result = await self.llm.distill_chapter(...)  # 异步等待
        # ...处理结果
        await asyncio.sleep(0.5)  # 限速


# ❌ 错误：在UI线程同步调用IO
def run_distill(self, project):
    for chapter in project.book.chapters:
        result = requests.post(...)  # 同步阻塞UI！
```

### 9.7 安全规范

```python
# ✅ 正确：API Key不硬编码，从配置文件读取
class AppConfig:
    def __init__(self):
        self.api_key = self._load_api_key()

    def _load_api_key(self) -> str:
        # 从加密配置文件读取，不写入代码
        config_path = Path.home() / ".distiller" / "config.json"
        if config_path.exists():
            with open(config_path) as f:
                return json.load(f).get("api_key", "")
        return ""


# ❌ 错误：API Key硬编码
API_KEY = "sk-1234567890abcdef"  # 永远不要这样！
```

---

## 10. MVP范围定义

### 10.1 MVP必须有

- [ ] EPUB文件导入与解析
- [ ] 章节列表展示（标题+字数）
- [ ] 三种压缩档位选择
- [ ] 费用预估显示（提炼前粗估+提炼后实付）
- [ ] **并发** AI提炼（受 semaphore 限流）
- [ ] 单章失败自动重试（指数退避）
- [ ] **断点续跑**（重启后跳过已完成章节）
- [ ] 长章节自动切分（避免超 LLM 上下文）
- [ ] 提炼进度展示
- [ ] 精简版 EPUB + `snippets.json` sidecar 生成
- [ ] Kivy 自定义阅读器（RecycleView 渲染）
- [ ] 原文片段弹窗（点击锚点 → Modal 展示原文）
- [ ] 章节切换 / 字号调节 / 主题切换
- [ ] API Key 配置页
- [ ] Kivy-asyncio 桥接（Controller 异步跑、回调投主线程）

### 10.2 MVP不做

- [ ] 书架管理/历史项目
- [ ] 多语言支持（仅中文）
- [ ] 批量处理多本书
- [ ] 标准 EPUB 阅读器兼容（**已明确放弃**，不做兜底）
- [ ] 网络爬虫导入（后续版本）
- [ ] 用户账户系统
- [ ] 云端同步
- [ ] 原书 EPUB 同包分发（弹窗看原文片段足够）

---

## 11. 开发顺序建议

```
Phase 1：基础管道（2-3天）
  → EPUB解析 + 章节展示 + API Key配置 + 提炼Controller基础版（串行）
  → 验证：能打开EPUB、章节列表正确、串行能跑通整本

Phase 2：AI提炼健壮性（2-3天）
  → LLMClient加重试 + 长章节切分
  → DistillController改并发（semaphore限流）
  → CheckpointStore实现 + 断点续跑
  → 验证：故意制造失败（关网、限流），重试生效；重启后跳过已完成

Phase 3：EPUB输出 + Sidecar（1天）
  → EPUBGenerator写入 snippets.json
  → 验证：解包EPUB能看到sidecar，snippet数据完整

Phase 4：阅读器（3-4天）
  → ReaderParser + DisplayBlock 5种kind
  → RecycleView 渲染 + DisplayBlockView
  → SnippetModal + ChapterDrawer
  → 字号/主题切换
  → 验证：流畅阅读、点击锚点弹原文、字号/主题切换无闪烁

Phase 5：Kivy-asyncio桥接 + 打包（1-2天）
  → run_async 桥接，进度回调投主线程
  → Android 真机调试（状态栏、滚动惯性、字号限制）
  → Buildozer 打包 APK
  → 验证：手机走完完整流程

合计：~10-13 天
```

---

*文档版本：v1.1 | 最后更新：2026-06-24 | UI框架：Kivy*

---

## 附录 A：v1.0 → v1.1 修订摘要

| 模块 | 变更 | 原因 |
|------|------|------|
| 锚点产品形态 | 弃用 `source://` 自定义协议 + 标准阅读器兜底 | 标准阅读器不认自定义协议，跨阅读器体验无法保证 |
| 锚点实现 | 改为 EPUB 内嵌 `snippets.json` sidecar + 自家 Kivy 阅读器查表 | 单一分发单元，点击即时弹原文 |
| `SourceLocation` | 字段由单点 `paragraph_index` 改为 `start_index` / `end_index` 范围 + `original_text` | AI 重写常合并多段，单点估算误差大；sidecar 需要原文文本 |
| 新增 `DisplayBlock` / `DisplayBlockKind` | 抽象出 RecycleView 渲染单元 | 阅读器渲染逻辑与数据模型解耦 |
| LLMClient | 新增长章节切分 + 指数退避重试 + semaphore 并发限流 | 长章节超上下文会截断；API 偶发错误不该让整本书失败 |
| DistillController | 串行 → `asyncio.gather` 并发；新增 CheckpointStore 接入 | 提速 + 断点续跑 |
| CostCalculator | 拆为 `estimate_by_chars()` / `compute_by_tokens()` 两入口 | 解决预估和实付口径不一致 |
| LLM 模型名 | 维持 `deepseek-v4-flash` / `deepseek-v4-pro` | DeepSeek 当前公开型号即 V4 系列 |
| 阅读页 | 新增 7.3 节：RecycleView + DisplayBlock + SnippetModal + ChapterDrawer | 旧 spec 只有处理页 KV，缺阅读页 |
| Kivy ↔ asyncio | 新增 6.2 节：`run_async` / `schedule_progress` 桥接 | Kivy 主循环非 asyncio，Controller 都是 async 必须桥接 |
| MV C 文件树 | 新增 `reader_parser.py` / `display_block.*` / `snippet_modal.*` / `chapter_drawer.*` / `kivy_async_bridge.py` / `chunker.py` / `checkpoint_store.py` | 对应上述新功能 |
| 开发顺序 | 从 4 阶段 ~7-11 天扩到 5 阶段 ~10-13 天 | 并发/重试/断点/阅读器都需要额外工时 |
