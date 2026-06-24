"""生成一个真实可用的样本 EPUB 文件，方便人工测试"""
import sys
from pathlib import Path

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "distiller"))
sys.path.insert(0, str(ROOT / "tests"))

from test_core import make_sample_epub

out = ROOT / "samples" / "thinking_fast_slow_sample.epub"
out.parent.mkdir(exist_ok=True)
make_sample_epub(out)
print(f"✓ 样本 EPUB 已生成: {out}")
print(f"  大小: {out.stat().st_size} bytes")
print(f"\n可以这样测试：")
print(f"  1. 启动 App：.venv\\Scripts\\python.exe run.py")
print(f"  2. 到设置页填入你的 DeepSeek API Key")
print(f"  3. 回到首页，点击「导入 EPUB」")
print(f"  4. 选这个文件: {out}")
