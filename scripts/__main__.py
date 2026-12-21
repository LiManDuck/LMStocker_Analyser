"""列出项目脚本的启动命令。可指定分类查看该组，不执行选股、采集或发信。"""
import argparse
import ast
from pathlib import Path


def description(path):
    doc = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8"))) or ""
    return doc.splitlines()[0] if doc else ""


def main():
    root = Path(__file__).resolve().parent
    groups = {p.name: p for p in sorted(root.iterdir())
              if (p / "__init__.py").is_file() and p.name != "archive"}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", nargs="?", choices=groups, help="只列出该分类")
    args = parser.parse_args()
    print("从仓库根目录执行。查看具体参数时，在命令后追加 --help。")
    for name, directory in groups.items():
        if args.group and args.group != name:
            continue
        print(f"\n{name}  {description(directory / '__init__.py')}")
        for path in sorted(directory.glob("*.py")):
            if path.stem.startswith("_") or "if __name__" not in path.read_text(encoding="utf-8"):
                continue
            print(f"  python -m scripts.{name}.{path.stem}")
    print("\n历史辅助程序单独存放在 scripts/archive/。")


if __name__ == "__main__":
    main()
