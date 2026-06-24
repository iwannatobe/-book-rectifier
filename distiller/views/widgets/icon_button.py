"""通用图标按钮（纯文字图标，无图片资源依赖）"""

from kivy.uix.button import Button
from kivy.properties import StringProperty, ListProperty


class IconButton(Button):
    """带可选文字图标的按钮

    用法：
        IconButton:
            text: "☰"   # 文字图标
            on_release: root.on_menu()
    """
    icon_color = ListProperty([0.2, 0.2, 0.2, 1])
    btn_bg = ListProperty([0, 0, 0, 0])
