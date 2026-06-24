"""运行所有测试（core + app build）"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent
PY = ROOT / ".venv" / "Scripts" / "python.exe"

tests = [
    "tests/test_core.py",
    "tests/test_controller.py",
    "tests/test_reader.py",
    "tests/test_app_builds.py",
]

failed = 0
for t in tests:
    print(f"\n{'=' * 60}\nRunning {t}\n{'=' * 60}")
    r = subprocess.run(
        [str(PY), t],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    # 输出过滤 Kivy INFO 日志
    for line in r.stdout.splitlines():
        if not line.startswith("[INFO") and "Kivy" not in line:
            print(line)
    if r.returncode != 0:
        print(f"FAILED (exit {r.returncode})")
        for line in r.stderr.splitlines():
            if not line.startswith("[INFO"):
                print(f"  STDERR: {line}")
        failed += 1
    else:
        print(f"  ✓ {t} passed")

print(f"\n{'=' * 60}")
if failed:
    print(f"❌ {failed} 个测试失败")
    sys.exit(1)
else:
    print(f"✓ 全部 {len(tests)} 个测试通过")
