"""详细分析 EPUB 的 TOC 结构"""
import sys
sys.path.insert(0, r'F:\mywork\CurserProject\ReadBookSoon')

from ebooklib import epub
from bs4 import BeautifulSoup

book = epub.read_epub(r'F:\mywork\epub\我在大清官场30年 (黄云凯) (Z-Library).epub')


def walk_toc(items, depth=0):
    """递归遍历 TOC"""
    for item in items:
        if isinstance(item, str):
            print(f'{"  " * depth}[str] {item}')
        elif isinstance(item, tuple):
            section, sub = item
            title = section.title if hasattr(section, 'title') else str(section)
            href = getattr(section, 'href', None)
            print(f'{"  " * depth}[section] {title}  href={href}')
            walk_toc(sub, depth + 1)
        elif hasattr(item, 'title'):
            href = getattr(item, 'href', None)
            print(f'{"  " * depth}[link] {item.title}  href={href}')
        else:
            print(f'{"  " * depth}[?] {item}')


print('=== 完整 TOC 树 ===')
walk_toc(book.toc)

print('\n=== spine 顺序（全部 97 个）===')
for i, (item_id, _) in enumerate(book.spine):
    item = book.get_item_with_id(item_id)
    if item:
        print(f'  [{i:3d}] {item.file_name}')
