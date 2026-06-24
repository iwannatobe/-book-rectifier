[app]

title = 知识蒸馏器
package.name = distiller
package.domain = com.distiller

source.dir = .
source.include_exts = py,ttf,atlas,png,jpg,jpeg,gif,json,kv

version = 0.1

# 主入口
main.py = main.py

icon.filename = assets/icons/icon.png
presplash.filename = assets/icons/presplash.png
presplash.color = #12141A

# 用缓存的 p4a v2023.09.16 + kivy 2.1.0
requirements = python3==3.10.10,kivy==2.1.0,ebooklib,beautifulsoup4,httpx
p4a.branch = v2023.09.16

orientation = portrait
fullscreen = 0

# Android 配置（沿用 fitness 项目的）
android.permissions = INTERNET,ACCESS_NETWORK_STATE
android.archs = arm64-v8a
android.api = 31
android.minapi = 26
android.ndk = 25b
android.enable_androidx = True
android.entrypoint = org.kivy.android.PythonActivity

# 不需要的服务关掉
android.no_minify_python = True

log_level = 1
# 沿用 fitness 项目的 storage_dir，复用 packages 缓存
storage_dir = /home/skaven/buildozer_build

[buildozer]
log_level = 2
warn_on_root = 1
