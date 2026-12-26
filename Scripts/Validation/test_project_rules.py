"""Check the live documentation graph or print just the rules for one task."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = ROOT / "AGENTS.md"
DOCS = ROOT / "Docs"
ROADMAP = DOCS / "Roadmap"
FIELDS = ("当前任务", "必须阅读", "主要工作范围", "本次禁止修改", "完成条件", "执行步骤")
META = re.compile(r"> (强制规范|游戏设计|技术设计|执行计划|测试标准|实测记录|参考资料) · (草案|生效) · \S.*")
LINK = re.compile(r"\]\(([^)\n]+)\)")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def relative(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def workspace_path(base: Path, value: str) -> Path:
    path = (base / value).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError(f"Outside workspace: {value}")
    return path


def reading_links(page: Path, section: str) -> list[str]:
    items = []
    for ref in LINK.findall(section):
        if re.match(r"^[a-zA-Z]+:", ref):
            continue
        url, sep, anchor = ref.partition("#")
        dest = workspace_path(page.parent, unquote(url)) if url else page
        items.append(relative(dest) + sep + unquote(anchor))
    return items


def routes() -> dict[Path, list[str]]:
    """Read the task table in the single project protocol."""
    body = read(PROTOCOL)
    table = body.partition("## 按任务选读\n")[2].split("\n## ", 1)[0]
    rows = [line for line in table.splitlines() if line.strip()]
    result = {}
    for row in rows[2:]:
        _, prefixes, refs = (cell.strip() for cell in row.strip("|").split("|"))
        items = reading_links(PROTOCOL, refs)
        for value in prefixes.split(","):
            prefix = workspace_path(ROOT, value.strip())
            if prefix == ROOT or prefix in result or not prefix.exists() or not items:
                raise ValueError(f"Invalid or duplicate routing entry: {row}")
            result[prefix] = items
    if not result:
        raise ValueError("No task routes in AGENTS.md")
    return result


def task_files(goal: str | None, targets: list[str]) -> list[str]:
    paths = [relative(PROTOCOL), relative(DOCS / "项目现状.md")]
    if goal:
        if not re.fullmatch(r"P\d{2}-G\d{2}", goal):
            raise ValueError(f"Invalid goal: {goal}")
        stage, number = goal.split("-")
        found = list(ROADMAP.glob(f"{stage}_*/{number}_*/plan.md"))
        if len(found) != 1:
            raise ValueError(f"Expected one current plan for {goal}, found {len(found)}")
        plan = found[0]
        body = read(plan)
        issues = check_plan(body, goal)
        if issues:
            raise ValueError(f"{goal}: {', '.join(issues)}")
        paths.append(relative(plan))
        required = re.split(r"(?m)^## (.+)$", body)[4]
        paths.extend(reading_links(plan, required))
    rules = routes()
    for target in targets:
        path = workspace_path(ROOT, target)
        for prefix, pages in rules.items():
            if path.is_relative_to(prefix):
                paths.extend(pages)
    return list(dict.fromkeys(paths))


def check_plan(text: str, goal: str) -> list[str]:
    issues = []
    if not text.startswith(f"# {goal} ") or "\n> 执行计划 · " not in text:
        issues.append(f"expected {goal} execution plan")
    parts = re.split(r"(?m)^## (.+)$", text)
    if tuple(parts[1::2][:len(FIELDS)]) != FIELDS:
        issues.append("missing or reordered plan sections")
    elif any(not body.strip() for body in parts[2::2][:len(FIELDS)]):
        issues.append("empty mandatory section")
    elif not LINK.search(parts[4]):
        issues.append("missing required reading link")
    return issues


def anchors(text: str) -> set[str]:
    return {re.sub(r"[^\w -]", "", title.strip().lower()).replace(" ", "-")
            for title in re.findall(r"(?m)^#+ (.+)$", text)}


def saved_layout_issues(saved: Path) -> list[str]:
    """Only inspect the public directory boundaries, never private data or linked targets."""
    engine = {
        "Autosaves", "Backup", "BuildGraph", "Collections", "Config", "Cooked", "Crashes",
        "DerivedDataCache", "EditorCooked", "Logs", "MaterialStats", "Profiling", "SaveGames",
        "Screenshots", "ShaderDebugInfo", "Shaders", "SourceControl", "StagedBuilds",
        "ToolsetDevManifests", "UnrealBuildTool", "WebCache",
    }
    # Existing reimport paths and independent local environments stay in place.
    pinned = {"AlpesBanks", "AlpesCutbank", "AlpesForest", "SnowSelection", "Rider02Joint",
              "Emoca", "DD", "user_private"}
    groups = {
        "": engine | {"CharacterQuality", "SelectionAtlases", "Maps", "Packages", "Reports", "Temp", "Work"},
        "Temp": pinned | {"Assets", "Build", "Tests", "WorldData", "Win64", "Mac", "ObjectTrial", "Protocol"},
        "Work": {"Archive", "Assets", "Recovery", "Studies", "Tools"},
        "Reports": {"Assets", "Maintenance", "Performance", "Tests"},
    }
    errors = []
    for name, allowed in groups.items():
        directory = saved / name
        if directory.is_symlink() or directory.is_junction():
            errors.append(f"Linked output directory: {directory}")
            if not name:
                break
            continue
        if not directory.exists():
            continue
        if not directory.is_dir():
            errors.append(f"Expected directory: {directory}")
            continue
        for child in directory.iterdir():
            if child.name == "user_private" and name == "Temp":
                continue
            if child.name not in allowed or child.is_symlink() or child.is_junction() or not child.is_dir():
                errors.append(f"Unexpected Saved entry: {child.relative_to(saved.parent).as_posix()}")
    return errors


def audit(strict: bool) -> int:
    docs = {p.resolve() for p in DOCS.rglob("*.md")}
    skills = {p.resolve() for p in (ROOT / ".agents/skills").rglob("*.md")}
    issues = saved_layout_issues(ROOT / "Saved") if strict else []
    for name in ("README.md", "todo.md"):
        if (ROOT / name).exists():
            issues.append(f"Retired root entry: {name}")
    # Check untracked project files too. Generated output and local copies are separate.
    ignored = {".git", ".user", "Binaries", "DerivedDataCache", "Intermediate", "Saved"}
    for folder in ROOT.iterdir():
        if folder.name not in ignored and folder.is_dir() and not folder.is_junction() and not folder.is_symlink():
            for extra in folder.rglob("AGENTS.md", case_sensitive=False):
                issues.append(f"Nested protocol: {relative(extra)}")
    if PROTOCOL.is_file():
        try:
            routes()
        except ValueError as error:
            issues.append(str(error))
    graph = {}
    total = skipped = 0
    plans = set()
    for path in sorted(docs | skills | {PROTOCOL}):
        label = relative(path)
        if not path.is_file():
            issues.append(f"Missing {label}")
            continue
        body = read(path)
        lines = body.splitlines()
        if path in skills and path.name == "SKILL.md":
            if not body.startswith("---\n") or not re.search(
                    rf"(?m)^name: {re.escape(path.parent.name)}$", body.split("\n---\n", 1)[0]):
                issues.append(f"{label}: skill folder and name must match")
        if path in docs:
            if len(lines) < 3 or not META.fullmatch(lines[2]):
                issues.append(f"{label}: missing document type, status or scope")
            if ("History" in path.parts or path == DOCS / "plan.md" or
                    path.name.lower() in {"readme.md", "todo.md"}):
                issues.append(f"{label}: retired entry")
            if path.name == "plan.md":
                match = re.fullmatch(r"Docs/Roadmap/(P\d{2})_[^/]+/(G\d{2})_[^/]+/plan.md", label)
                if not match:
                    issues.append(f"{label}: invalid plan path")
                else:
                    goal = "-".join(match.groups())
                    if goal in plans:
                        issues.append(f"Duplicate {goal}")
                    plans.add(goal)
                    issues.extend(f"{label}: {e}" for e in check_plan(body, goal))
        graph[path] = set()
        for ref in LINK.findall(body):
            if re.match(r"^[a-zA-Z]+:", ref):
                continue
            total += 1
            url, _, anchor = ref.partition("#")
            dest = (path.parent / unquote(url.split("?")[0])).resolve() if url else path
            if not dest.is_relative_to(ROOT):
                issues.append(f"{label}: external file path {ref}")
                continue
            if not dest.exists():
                if not strict and relative(dest).startswith(("Saved/", ".user/", "Research/")):
                    skipped += 1
                    continue
                issues.append(f"{label}: missing {ref}")
            elif dest in docs or dest in skills or dest == PROTOCOL:
                graph[path].add(dest)
                if anchor and unquote(anchor).lower() not in anchors(read(dest)):
                    issues.append(f"{label}: missing section {ref}")

    reached = set()
    pending = [PROTOCOL]
    while pending:
        page = pending.pop()
        if page not in reached:
            reached.add(page)
            pending.extend(graph.get(page, ()))
    for page in sorted(docs - reached):
        issues.append(f"Unreachable: {relative(page)}")

    stages = sorted(ROADMAP.glob("P*_*/阶段里程碑.md"))
    if [p.parent.name[:3] for p in stages] != [f"P{i:02d}" for i in range(12)]:
        issues.append("Expected one milestone for each of P00 through P11")
    for stage in stages:
        if stage not in graph.get(ROADMAP / "阶段路线.md", ()):
            issues.append(f"Missing roadmap entry for {relative(stage)}")
        for plan in stage.parent.glob("G*_*/plan.md"):
            if plan not in graph.get(stage, ()):
                issues.append(f"Missing milestone entry for {relative(plan)}")

    for message in issues:
        print(message)
    print(f"{len(docs)} documents, {sum(p.name == "SKILL.md" for p in skills)} skills, {len(stages)} stages, {len(plans)} goals, "
          f"{total} links, {skipped} unavailable local references, {len(issues)} errors")
    return int(bool(issues))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--goal")
    parser.add_argument("--target", action="append", default=[])
    parser.add_argument("--strict-local", action="store_true")
    args = parser.parse_args()
    if not args.goal and not args.target:
        return audit(args.strict_local)
    try:
        for item in task_files(args.goal, args.target):
            print(item)
    except ValueError as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
