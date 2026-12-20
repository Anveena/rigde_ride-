"""Inventory actual files, including untracked models. No UE installation required."""
from collections import Counter
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "Assets"
GAME = ROOT / "Content/RidgeRide"


def scan():
    lines = ["# 制作与导入清单", "",
             "> 参考资料 · 生效 · 资产清单", "",
             "由 [inventory.py](../../Scripts/Validation/inventory.py) 扫描本机目录生成。文件存在只证明制作或导入产物可见，选人、比赛与碰撞接入另见[项目现状](../项目现状.md)。",
             "", "| ID 和制作目录 | GLB 文件数 | 主导出或版本 | UE 资源数 |",
             "| --- | ---: | --- | ---: |"]
    for group in ("Characters", "Vehicles/Bikes", "Vehicles/Snowboards", "Vehicles/Skis",
                  "Environment/Work", "Environment/Buildings", "Environment/Vegetation"):
        for model in sorted((ART / group).iterdir()):
            if not model.is_dir():
                continue
            name = model.name
            rel = model.relative_to(ROOT).as_posix()
            exports = sorted(model.rglob("*.glb"))
            main = model / "Export" / (name + ".glb")
            imported = GAME / group / name
            if group == "Environment/Work":
                imported = GAME / "Environment/Field" / name
            versions = [p.name for p in sorted(model.glob("V*")) if p.is_dir()]
            detail = ", ".join(versions) or ("主导出" if main.is_file() else "未见同名主导出")
            count = len(list(imported.rglob("*.uasset")))
            lines.append(f"| [{name}](../../{rel}/) | {len(exports)} | {detail} | {count} |")
    lines.extend(["", "## 其他源资产与 UE 资源", ""])
    for group in (ART / "Audio", ART / "UI", ART / "Maps", GAME / "UI", GAME / "Maps", GAME):
        counts = Counter(p.suffix for p in group.rglob("*") if p.is_file() and p.suffix != ".dvc")
        items = "、".join(f"{n} 个 {ext}" for ext, n in sorted(counts.items()))
        lines.append(f"- {group.relative_to(ROOT).as_posix()}　{items}")
    return "\n".join(lines) + "\n"


def test_index():
    lines = ["# 自动化用例索引", "", "> 参考资料 · 生效 · C++ 自动化测试注册名", "",
             "由 [inventory.py](../../Scripts/Validation/inventory.py) 扫描 Tests 目录中的简单自动化注册与复合测试前缀。"
             "按[测试类型](验收索引.md)选择用例。注册名不代表已运行或通过。", ""]
    for file in sorted((ROOT / "Source/RidgeRide/Tests").rglob("*Tests.cpp")):
        tests = re.findall(r'IMPLEMENT_(?:SIMPLE|COMPLEX)_AUTOMATION_TEST\s*\(\s*\w+\s*,\s*"([^"]+)"', file.read_text(encoding="utf-8-sig"))
        if tests:
            lines.append(f"- [{file.stem}](../../{file.relative_to(ROOT).as_posix()})　" + "、".join(tests))
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    (ROOT / "Docs/Art/资产清单.md").write_text(scan(), encoding="utf-8")
    (ROOT / "Docs/Testing/自动化用例索引.md").write_text(test_index(), encoding="utf-8")
