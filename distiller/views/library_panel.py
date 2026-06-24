"""书架面板：每行 3 本书（手动分行），EPUB 封面图"""

import os
import time
import threading
from pathlib import Path

from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.modalview import ModalView
from kivy.uix.scrollview import ScrollView
from kivy.uix.floatlayout import FloatLayout
from kivy.properties import StringProperty, ListProperty, NumericProperty, ObjectProperty, BooleanProperty
from kivy.lang import Builder
from kivy.clock import mainthread
from kivy.metrics import dp


Builder.load_file(os.path.join(os.path.dirname(__file__), "library_panel.kv"))


COLORS = {
    "bg":         [0.97, 0.96, 0.93, 1],
    "card":       [1, 1, 1, 1],
    "primary":    [0.29, 0.43, 0.65, 1],
    "accent":     [0.78, 0.48, 0.31, 1],
    "text":       [0.16, 0.16, 0.16, 1],
    "text_dim":   [0.45, 0.45, 0.45, 1],
    "text_faint": [0.65, 0.65, 0.65, 1],
    "placeholder_bg": [0.92, 0.90, 0.85, 1],
}


COVER_DIR_NAME = ".covers"


def _extract_cover(epub_path: Path, cover_dir: Path):
    """从 EPUB 抽取封面图，缓存到 cover_dir。返回 PNG 路径或 None。"""
    try:
        stat = epub_path.stat()
    except OSError:
        return None

    cache_key = f"{epub_path.stem}_{int(stat.st_mtime)}"
    cache_path = cover_dir / f"{cache_key}.png"
    if cache_path.exists() and cache_path.stat().st_size > 0:
        return str(cache_path)

    try:
        import ebooklib
        from ebooklib import epub
        book = epub.read_epub(str(epub_path))

        cover_data = None

        # 方法 1：OPF meta name="cover"
        try:
            cover_meta = book.get_metadata("OPF", "cover")
            if cover_meta:
                entry = cover_meta[0]
                if isinstance(entry, tuple) and len(entry) >= 2:
                    meta_dict = entry[1]
                    content = meta_dict.get("content", "") if hasattr(meta_dict, "get") else ""
                    if content:
                        for item in book.get_items_of_type(ebooklib.ITEM_IMAGE):
                            if item.id == content:
                                cover_data = item.get_content()
                                break
        except Exception:
            pass

        # 方法 2：第一个图片 item
        if not cover_data:
            try:
                images = list(book.get_items_of_type(ebooklib.ITEM_IMAGE))
                if images:
                    cover_data = images[0].get_content()
            except Exception:
                pass

        if cover_data:
            cover_dir.mkdir(parents=True, exist_ok=True)
            cache_path.write_bytes(cover_data)
            return str(cache_path)
    except Exception:
        pass
    return None


class LibraryPanel(Screen):
    """书架：每行 3 本书的网格布局"""

    books = ListProperty([])
    status_text = StringProperty("")
    is_empty = NumericProperty(1)
    is_loading = NumericProperty(0)
    primary_color = ListProperty(COLORS["primary"])
    accent_color = ListProperty(COLORS["accent"])
    card_bg = ListProperty(COLORS["card"])
    text_color = ListProperty(COLORS["text"])
    text_dim = ListProperty(COLORS["text_dim"])
    text_faint = ListProperty(COLORS["text_faint"])
    placeholder_bg = ListProperty(COLORS["placeholder_bg"])

    def __init__(self, manager=None, **kwargs):
        super().__init__(**kwargs)
        self._manager = manager
        self.output_dir = Path.cwd() / "output"
        self.cover_dir = self.output_dir / COVER_DIR_NAME
        self._loading_thread = None
        self.bind(books=self._on_books_changed)
        self._load_books()

    def on_enter(self):
        self._load_books()

    def _on_books_changed(self, instance, value):
        """books 变化时重建网格（每行 3 本）"""
        from kivy.clock import Clock
        # 延迟到下一帧，确保 ids 可用
        Clock.schedule_once(lambda dt: self._rebuild_grid(value), 0)

    def _rebuild_grid(self, books):
        if not hasattr(self, "ids") or "rows_container" not in self.ids:
            return
        container = self.ids.rows_container
        container.clear_widgets()

        if not books:
            return

        # 每行 3 本
        for i in range(0, len(books), 3):
            row = BoxLayout(
                orientation="horizontal",
                size_hint_y=None,
                height=dp(200),
                spacing=dp(8),
            )
            for j in range(3):
                if i + j < len(books):
                    item = books[i + j]
                    card = BookCard(
                        title=item.get("title", ""),
                        author=item.get("author", ""),
                        subtitle=item.get("subtitle", ""),
                        cover_path=item.get("cover_path", ""),
                        file_path=item.get("file_path", ""),
                        is_placeholder=item.get("is_placeholder", 1),
                        title_color=self.text_color,
                        subtitle_color=self.text_dim,
                        placeholder_bg=self.placeholder_bg,
                        accent_color=self.accent_color,
                    )
                    row.add_widget(card)
                else:
                    # 占位（让最后一行不满 3 本时也对齐）
                    spacer = BoxLayout(size_hint_x=1)
                    row.add_widget(spacer)
            container.add_widget(row)

    def _load_books(self):
        if not self.output_dir.exists():
            self.books = []
            self.is_empty = 1
            self.status_text = "output 目录还不存在"
            return

        files = sorted(
            self.output_dir.glob("*_distilled.epub"),
            key=lambda p: -p.stat().st_mtime,
        )
        if not files:
            self.books = []
            self.is_empty = 1
            self.status_text = "还没有生成任何书籍\n先到「蒸馏」生成一本"
            return

        quick_items = []
        for ep in files:
            stat = ep.stat()
            quick_items.append({
                "file_path": str(ep),
                "title": ep.stem.replace("_distilled", ""),
                "subtitle": f"{stat.st_size / 1024 / 1024:.1f} MB",
                "cover_path": "",
                "is_placeholder": 1,
            })
        self.books = quick_items
        self.is_empty = 0
        self.is_loading = 1
        self.status_text = f"共 {len(files)} 本，正在加载封面…"

        if self._loading_thread and self._loading_thread.is_alive():
            return
        self._loading_thread = threading.Thread(
            target=self._extract_covers_bg,
            args=(files,),
            daemon=True,
        )
        self._loading_thread.start()

    def _extract_covers_bg(self, files):
        items = []
        for ep in files:
            stat = ep.stat()
            title = ep.stem.replace("_distilled", "")
            author = ""
            try:
                from ebooklib import epub
                b = epub.read_epub(str(ep))
                t = b.get_metadata("DC", "title")
                if t:
                    v = t[0]
                    title = v[0] if isinstance(v, tuple) else str(v)
                a = b.get_metadata("DC", "creator")
                if a:
                    av = a[0]
                    author = av[0] if isinstance(av, tuple) else str(av)
            except Exception:
                pass
            cover_path = _extract_cover(ep, self.cover_dir)
            size_mb = stat.st_size / 1024 / 1024
            items.append({
                "file_path": str(ep),
                "title": title,
                "author": author,
                "subtitle": f"{size_mb:.1f} MB",
                "cover_path": cover_path or "",
                "is_placeholder": 0 if cover_path else 1,
            })
        self._on_covers_loaded(items)

    @mainthread
    def _on_covers_loaded(self, items):
        self.books = items
        self.is_loading = 0
        self.status_text = f"共 {len(items)} 本"

    def open_dir(self):
        def _open():
            import subprocess
            path = str(self.output_dir.absolute())
            try:
                if os.name == "nt":
                    os.startfile(path)
                elif os.name == "posix":
                    subprocess.Popen(["xdg-open", path])
            except Exception:
                pass
        threading.Thread(target=_open, daemon=True).start()

    def on_book_click(self, file_path: str):
        from kivy.app import App
        app = App.get_running_app()
        if app:
            try:
                app.goto_reading(file_path)
            except Exception as e:
                from distiller.utils.logger import get_logger
                get_logger("library").error("goto_reading 失败: %s", e)

    def on_book_delete(self, file_path: str):
        def _do():
            try:
                Path(file_path).unlink()
                from kivy.clock import Clock
                Clock.schedule_once(lambda dt: self._load_books(), 0)
            except Exception:
                pass
        threading.Thread(target=_do, daemon=True).start()


class BookCard(BoxLayout):
    """单本书卡片：封面（或文字占位）+ 标题 + 删除按钮"""

    title = StringProperty("")
    author = StringProperty("")
    subtitle = StringProperty("")
    cover_path = StringProperty("")
    file_path = StringProperty("")
    is_placeholder = NumericProperty(1)
    item_bg = ListProperty([1, 1, 1, 1])
    title_color = ListProperty([0.16, 0.16, 0.16, 1])
    subtitle_color = ListProperty([0.45, 0.45, 0.45, 1])
    placeholder_bg = ListProperty([1, 1, 1, 1])
    accent_color = ListProperty([0.78, 0.48, 0.31, 1])

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            # X 按钮的触摸交给 LongPressButton 自己处理（记录按下时间）
            delete_btn = self._find_delete_btn()
            if delete_btn is not None and delete_btn.collide_point(*touch.pos):
                return super().on_touch_down(touch)
            # 其它区域 → 打开书
            w = self.parent
            while w is not None:
                if hasattr(w, "on_book_click") and callable(w.on_book_click):
                    w.on_book_click(self.file_path)
                    return True
                w = w.parent
            return True
        return super().on_touch_down(touch)

    def _find_delete_btn(self):
        for child in self.walk(restrict=True):
            if isinstance(child, Button) and getattr(child, "is_delete", False):
                return child
        return None

    def do_delete(self):
        """X 按钮长按回调：弹出确认框"""
        dlg = DeleteConfirmDialog(
            book_title=self.title or "这本书",
            confirm_callback=self._confirm_delete,
        )
        dlg.open()

    def _confirm_delete(self):
        w = self.parent
        while w is not None:
            if hasattr(w, "on_book_delete") and callable(w.on_book_delete):
                w.on_book_delete(self.file_path)
                return
            w = w.parent


class LongPressButton(Button):
    """长按按钮：按住 >= 0.5s 才触发 on_long_press 事件"""
    long_press_duration = NumericProperty(0.5)
    _touch_start = NumericProperty(0)
    _touch_inside = BooleanProperty(False)
    _triggered = BooleanProperty(False)

    def __init__(self, **kwargs):
        self.register_event_type("on_long_press")
        super().__init__(**kwargs)

    def on_long_press(self, *args):
        pass

    def on_touch_down(self, touch):
        if self.disabled or not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        self._touch_start = time.time()
        self._touch_inside = True
        self._triggered = False
        return super().on_touch_down(touch)

    def on_touch_up(self, touch):
        if not self._touch_inside:
            return super().on_touch_up(touch)
        self._touch_inside = False
        elapsed = time.time() - self._touch_start
        if (
            self.collide_point(*touch.pos)
            and not self._triggered
            and elapsed >= self.long_press_duration
        ):
            self._triggered = True
            self.dispatch("on_long_press")
            return True
        return super().on_touch_up(touch)

    def on_touch_move(self, touch):
        if self._touch_inside and not self.collide_point(*touch.pos):
            self._touch_inside = False
        return super().on_touch_move(touch)


class DeleteConfirmDialog(ModalView):
    """删除确认弹窗"""
    book_title = StringProperty("")
    confirm_callback = ObjectProperty(None)

    def _do_confirm(self):
        cb = self.confirm_callback
        self.dismiss()
        if cb:
            cb()
