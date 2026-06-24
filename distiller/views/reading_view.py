"""阅读页：精简版内容展示 + 锚点弹原文"""

import os
from kivy.uix.screenmanager import Screen
from kivy.properties import StringProperty, ListProperty, NumericProperty
from kivy.lang import Builder
from kivy.clock import mainthread, Clock
from kivy.metrics import dp, sp

from distiller.services.reader_parser import ReaderParser, ChapterView
from distiller.controllers.kivy_async_bridge import run_async
from distiller.models.book import DisplayBlockKind
from distiller.utils.logger import get_logger

# 先导入 widgets（这会触发它们的 KV 加载，并注册 Factory 类）
from distiller.views.widgets.display_block import DisplayBlockView
from distiller.views.widgets.snippet_modal import SnippetModal
from distiller.views.widgets.chapter_drawer import ChapterDrawer

import asyncio


logger = get_logger("reading_view")
Builder.load_file(os.path.join(os.path.dirname(__file__), "reading.kv"))


# 主题色定义
LIGHT = {
    "bg":        [0.99, 0.98, 0.94, 1],
    "text":      [0.12, 0.12, 0.12, 1],
    "summary":   [0.4, 0.4, 0.4, 1],
    "meta":      [0.55, 0.55, 0.55, 1],
    "topbar":    [0.95, 0.94, 0.90, 1],
    "accent":    [0.55, 0.30, 0.10, 1],
    "icon":      "夜",
    "btn_bg":    [0, 0, 0, 0],
    "btn_color": [0.2, 0.2, 0.2, 1],
}
DARK = {
    "bg":        [0.12, 0.12, 0.13, 1],
    "text":      [0.92, 0.91, 0.86, 1],
    "summary":   [0.7, 0.7, 0.7, 1],
    "meta":      [0.55, 0.55, 0.55, 1],
    "topbar":    [0.18, 0.18, 0.20, 1],
    "accent":    [0.85, 0.65, 0.45, 1],
    "icon":      "昼",
    "btn_bg":    [0, 0, 0, 0],
    "btn_color": [0.85, 0.85, 0.85, 1],
}


class ReadingScreen(Screen):
    """阅读页"""

    # ——— 数据 ———
    chapter_title = StringProperty("加载中…")
    chapter_heading_text = StringProperty("")
    chapter_summary_text = StringProperty("")
    chapter_meta_text = StringProperty("")
    progress_text = StringProperty("")
    chapter_list_data = ListProperty([])
    current_chapter_idx = NumericProperty(0)
    total_chapters = NumericProperty(1)

    # ——— 主题色（Light 默认） ———
    bg_color = ListProperty(LIGHT["bg"])
    text_color = ListProperty(LIGHT["text"])
    summary_color = ListProperty(LIGHT["summary"])
    meta_color = ListProperty(LIGHT["meta"])
    topbar_color = ListProperty(LIGHT["topbar"])
    accent_color = ListProperty(LIGHT["accent"])
    btn_bg = ListProperty(LIGHT["btn_bg"])
    btn_color = ListProperty(LIGHT["btn_color"])
    theme_icon = StringProperty(LIGHT["icon"])
    theme_name = StringProperty("light")

    # ——— 字号 ———
    base_font_size = NumericProperty(16)

    def __init__(self, epub_path: str, **kwargs):
        super().__init__(**kwargs)
        self.epub_path = epub_path
        self.parser = ReaderParser()
        self.chapters: list[ChapterView] = []
        self.snippets: dict = {}
        self._load_started = False
        self._theme_idx = 0  # 0=light, 1=dark

    # ——— 生命周期 ———

    def on_enter(self):
        if not self._load_started:
            self._load_started = True
            Clock.schedule_once(lambda dt: self._start_load(), 0)
        # 重建 chapter drawer（每次进入页面时刷新）
        self._build_drawer()

    def on_pre_leave(self):
        if hasattr(self, "_drawer") and self._drawer is not None:
            self._drawer.dismiss()
        # dismiss 会从 window 移除；下次进入时重建

    def _build_drawer(self):
        """创建或刷新 chapter drawer（ModalView）"""
        if hasattr(self, "_drawer") and self._drawer is not None:
            # 已存在：只刷新数据
            self._drawer.chapter_data = self.chapter_list_data
            self._drawer.progress_text = self.progress_text
            self._drawer.current_chapter_idx = self.current_chapter_idx
            return
        # 首次创建
        self._drawer = ChapterDrawer(
            chapter_data=self.chapter_list_data,
            progress_text=self.progress_text,
            current_chapter_idx=self.current_chapter_idx,
            select_callback=lambda idx: self.on_chapter_selected(idx),
        )

    # ——— 异步加载 ———

    def _start_load(self):
        run_async(
            self._load_async(),
            on_done=self._on_loaded,
            on_error=lambda e: self._show_error(str(e)),
        )

    async def _load_async(self):
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.parser.parse, self.epub_path)

    @mainthread
    def _on_loaded(self, result):
        self.chapters, self.snippets = result
        self.total_chapters = len(self.chapters)
        if self.total_chapters == 0:
            self._show_error("EPUB 中没有可显示的章节")
            return
        self._render_chapter(0)
        self._refresh_chapter_list()

    @mainthread
    def _show_error(self, msg: str):
        self.chapter_title = f"错误: {msg}"

    # ——— 渲染 ———

    def _render_chapter(self, idx: int) -> None:
        if not (0 <= idx < self.total_chapters):
            return
        self.current_chapter_idx = idx
        ch = self.chapters[idx]

        # 章节标题：原书标题（可能为空）
        # 顶栏和内容用原书标题（如果为空就显示空白或简短提示）
        original_title = ch.title.strip()
        self.chapter_title = original_title if original_title else f"第{idx + 1}章"
        self.chapter_heading_text = original_title  # 可能为空，正文里就不显示标题

        # 第一个 summary/meta 块
        self.chapter_summary_text = next(
            (b.text for b in ch.blocks if b.kind == DisplayBlockKind.SUMMARY), ""
        )
        self.chapter_meta_text = next(
            (b.text for b in ch.blocks if b.kind == DisplayBlockKind.META), ""
        )

        self.progress_text = f"{idx + 1} / {self.total_chapters}"

        # 重建 block 容器
        self._rebuild_blocks(ch.blocks)
        self._refresh_chapter_list()
        # 关闭已打开的 drawer
        if hasattr(self, "_drawer") and self._drawer is not None and self._drawer._is_open:
            self._drawer.dismiss()

    def _rebuild_blocks(self, blocks) -> None:
        """重建 block_container 里的所有 DisplayBlockView"""
        container = self.ids.block_container
        container.clear_widgets()
        for b in blocks:
            block_view = DisplayBlockView(
                kind=b.kind.value,
                display_text=b.text,
                font_size=self._kind_font_size(b.kind.value),
                text_color=list(self._kind_text_color(b.kind.value)),
                bg_color=self._kind_bg_color(b.kind.value),
                accent_strip_color=(
                    list(self.accent_color) if b.kind.value == "anchor" else [0, 0, 0, 0]
                ),
                halign="left",
                show_arrow=b.kind.value == "anchor",
                href=b.href,
            )
            container.add_widget(block_view)
        # 重置滚动位置
        self.ids.scroll_view.scroll_y = 1

    def _block_to_data(self, b) -> dict:
        kind = b.kind.value
        accent = list(self.accent_color)
        return {
            "kind": kind,
            "display_text": b.text,
            "font_size": self._kind_font_size(kind),
            "text_color": list(self._kind_text_color(kind)),
            "bg_color": self._kind_bg_color(kind),
            "accent_strip_color": accent if kind == "anchor" else [0, 0, 0, 0],
            "halign": "left",
            "show_arrow": kind == "anchor",
            "href": b.href,
            "height": b.height,
        }

    def _kind_font_size(self, kind: str) -> int:
        base = self.base_font_size
        return {
            "heading":  int(base * 1.5),
            "summary":  int(base * 0.85),
            "meta":     int(base * 0.75),
            "anchor":   int(base * 0.85),
            "paragraph": base,
        }.get(kind, base)

    def _kind_text_color(self, kind: str):
        if kind == "summary":
            return self.summary_color
        if kind == "meta":
            return self.meta_color
        return self.text_color

    def _kind_bg_color(self, kind: str):
        # 锚点块用淡米色背景（accent 颜色 + 8% 透明度）
        if kind == "anchor":
            return [self.accent_color[0], self.accent_color[1], self.accent_color[2], 0.08]
        return [0, 0, 0, 0]

    # ——— 章节列表 ———

    def _refresh_chapter_list(self) -> None:
        items = []
        for i, ch in enumerate(self.chapters):
            para_count = sum(1 for b in ch.blocks if b.kind == DisplayBlockKind.PARAGRAPH)
            # 用 display_title 便于导航（原书无标题时回退到「第N章」）
            nav_title = getattr(ch, "display_title", ch.title) or f"第{i + 1}章"
            items.append({
                "chapter_index": i,
                "title": nav_title,
                "subtitle": f"第{i + 1}章 · {para_count}段",
                "is_current": i == self.current_chapter_idx,
                "item_bg": (
                    [self.accent_color[0], self.accent_color[1], self.accent_color[2], 0.10]
                    if i == self.current_chapter_idx else [0, 0, 0, 0]
                ),
                "title_color": list(self.text_color),
                "subtitle_color": list(self.meta_color),
                "accent_color": list(self.accent_color),
            })
        self.chapter_list_data = items
        # 同步到 drawer（如果已创建）
        if hasattr(self, "_drawer") and self._drawer is not None:
            from distiller.utils.logger import get_logger
            log = get_logger("chapter_drawer")
            log.info("_refresh_chapter_list: setting drawer.chapter_data, len=%d", len(self.chapter_list_data))
            self._drawer.chapter_data = self.chapter_list_data
            self._drawer.progress_text = self.progress_text
            self._drawer.current_chapter_idx = self.current_chapter_idx
            log.info("_refresh_chapter_list: drawer.chapter_data set, drawer.chapter_data len=%d", len(self._drawer.chapter_data))

    # ——— 用户操作 ———

    def on_anchor_clicked(self, href: str) -> None:
        """RecycleView 锚点点击回调"""
        if not href:
            return
        snippet = self.snippets.get(href)
        if not snippet:
            logger.warning("未找到原文片段: %s", href)
            return
        modal = self.ids.snippet_modal
        modal.font_size = self.base_font_size
        modal.text_color = list(self.text_color)
        modal.meta_color = list(self.meta_color)
        modal.modal_title_color = list(self.accent_color)
        modal.show(snippet)

    def font_bigger(self) -> None:
        self.base_font_size = min(self.base_font_size + 2, 28)
        self._render_chapter(self.current_chapter_idx)

    def font_smaller(self) -> None:
        self.base_font_size = max(self.base_font_size - 2, 12)
        self._render_chapter(self.current_chapter_idx)

    def toggle_theme(self) -> None:
        self._theme_idx = 1 - self._theme_idx
        theme = LIGHT if self._theme_idx == 0 else DARK
        self.bg_color = theme["bg"]
        self.text_color = theme["text"]
        self.summary_color = theme["summary"]
        self.meta_color = theme["meta"]
        self.topbar_color = theme["topbar"]
        self.accent_color = theme["accent"]
        self.btn_bg = theme["btn_bg"]
        self.btn_color = theme["btn_color"]
        self.theme_icon = theme["icon"]
        self.theme_name = "light" if self._theme_idx == 0 else "dark"
        self._render_chapter(self.current_chapter_idx)

    def toggle_drawer(self) -> None:
        drawer = getattr(self, "_drawer", None)
        if drawer is None:
            return
        if drawer._is_open:
            drawer.dismiss()
            return
        # 打开：刷新数据
        drawer.chapter_data = self.chapter_list_data
        drawer.progress_text = self.progress_text
        drawer.current_chapter_idx = self.current_chapter_idx
        drawer.show()

    def on_chapter_selected(self, idx: int) -> None:
        if 0 <= idx < self.total_chapters:
            self._render_chapter(idx)
        # 选中后自动关闭抽屉
        if hasattr(self, "_drawer") and self._drawer is not None and self._drawer._is_open:
            self._drawer.dismiss()

    def prev_chapter(self) -> None:
        if self.current_chapter_idx > 0:
            self._render_chapter(self.current_chapter_idx - 1)

    def next_chapter(self) -> None:
        if self.current_chapter_idx < self.total_chapters - 1:
            self._render_chapter(self.current_chapter_idx + 1)

    def on_back(self) -> None:
        drawer = getattr(self, "_drawer", None)
        if drawer is not None and drawer._is_open:
            drawer.dismiss()
            return
        self.manager.current = "home"
