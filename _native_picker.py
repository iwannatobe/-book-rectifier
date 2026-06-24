"""独立进程的 tkinter 文件选择器

通过 stdout 把选中的路径输出给主进程，subprocess 调用。
独立进程确保对话框永远在 Kivy 窗口之上。
"""

import sys
import json


def pick_file(title: str, filetypes, initialdir: str = "") -> str:
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        if initialdir:
            path = filedialog.askopenfilename(
                title=title, filetypes=filetypes, initialdir=initialdir
            )
        else:
            path = filedialog.askopenfilename(title=title, filetypes=filetypes)
    finally:
        root.destroy()
    return path or ""


def pick_dir(title: str, initialdir: str = "") -> str:
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        if initialdir:
            path = filedialog.askdirectory(title=title, initialdir=initialdir)
        else:
            path = filedialog.askdirectory(title=title)
    finally:
        root.destroy()
    return path or ""


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "file"
    initial = sys.argv[2] if len(sys.argv) > 2 else ""
    try:
        if mode == "file":
            result = pick_file(
                "选择 EPUB 文件",
                [("EPUB 文件", "*.epub"), ("所有文件", "*.*")],
                initial,
            )
        elif mode == "dir":
            result = pick_dir("选择包含 EPUB 的文件夹", initial)
        else:
            result = ""
        # 用 JSON 输出，主进程解析
        print(json.dumps({"ok": True, "path": result}))
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}))
