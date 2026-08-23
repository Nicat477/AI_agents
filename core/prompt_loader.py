from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _read(path: Path) -> str:
    if path.exists():
        return path.read_text(encoding="utf-8")
    return ""


def build_system_prompt(agent_name: str) -> str:
    project_ctx = _read(BASE_DIR / "PROJECT.md")
    behavior = _read(BASE_DIR / "agents" / agent_name / "AGENT.md")

    knowledge_dir = BASE_DIR / "agents" / agent_name / "knowledge"
    knowledge_parts = []
    if knowledge_dir.exists():
        for f in sorted(knowledge_dir.glob("*.md")):
            content = _read(f)
            if content.strip():
                knowledge_parts.append(f"### {f.stem}\n{content}")
    knowledge = "\n\n".join(knowledge_parts)

    parts = [p for p in [project_ctx, behavior, knowledge] if p.strip()]
    return "\n\n---\n\n".join(parts)


if __name__ == "__main__":
    print(build_system_prompt("director"))
