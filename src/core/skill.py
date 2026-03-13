"""Skill management using Markdown files."""

import re
from pathlib import Path
from dataclasses import dataclass, field
from typing import Any
from datetime import datetime


@dataclass
class SkillDefinition:
    """A skill defined from a Markdown file."""

    name: str
    description: str
    content: str
    triggers: list[str] = field(default_factory=list)
    parameters: list[dict[str, Any]] = field(default_factory=list)
    examples: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_prompt(self) -> str:
        """Convert skill to a prompt for the agent."""
        parts = [f"## Skill: {self.name}", ""]
        if self.description:
            parts.append(f"**Description**: {self.description}")
            parts.append("")
        if self.triggers:
            parts.append(f"**Triggers**: {', '.join(self.triggers)}")
            parts.append("")
        parts.append("**Content**:")
        parts.append(self.content)
        return "\n".join(parts)


class SkillManager:
    """
    Manages skills defined in Markdown files.

    Skill file format:
    ```markdown
    # Skill Name

    <!-- description: Description of the skill -->
    <!-- triggers: trigger1, trigger2, trigger3 -->
    <!-- parameters: [{"name": "param1", "type": "str", "required": true}] -->

    ## Content

    The actual skill content/instructions here.

    ## Examples

    - Example usage 1
    - Example usage 2
    ```
    """

    def __init__(self, skills_dir: str | Path | None = None) -> None:
        """Initialize the skill manager.

        Args:
            skills_dir: Directory containing skill Markdown files.
                        Defaults to ./skills
        """
        self.skills_dir = Path(skills_dir) if skills_dir else Path.cwd() / "skills"
        self._skills: dict[str, SkillDefinition] = {}
        self._load_all_skills()

    def _load_all_skills(self) -> None:
        """Load all skills from the skills directory."""
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        for skill_file in self.skills_dir.glob("*.md"):
            self._load_skill_file(skill_file)

    def _load_skill_file(self, path: Path) -> SkillDefinition | None:
        """Load a skill from a Markdown file."""
        content = path.read_text()
        name = path.stem

        # Parse metadata from comments
        description = ""
        triggers: list[str] = []
        parameters: list[dict[str, Any]] = []
        examples: list[str] = []

        # Extract description
        desc_match = re.search(
            r"<!--\s*description:\s*(.+?)\s*-->",
            content,
            re.IGNORECASE,
        )
        if desc_match:
            description = desc_match.group(1).strip()

        # Extract triggers
        trigger_match = re.search(
            r"<!--\s*triggers:\s*(.+?)\s*-->",
            content,
            re.IGNORECASE,
        )
        if trigger_match:
            triggers = [
                t.strip() for t in trigger_match.group(1).split(",")
            ]

        # Extract parameters
        param_match = re.search(
            r"<!--\s*parameters:\s*(.+?)\s*-->",
            content,
            re.IGNORECASE,
        )
        if param_match:
            import json
            try:
                parameters = json.loads(param_match.group(1))
            except json.JSONDecodeError:
                pass

        # Extract examples from markdown list
        examples_section = re.search(
            r"##\s*Examples?\s*\n([\s\S]*?)(?:\n##|\Z)",
            content,
        )
        if examples_section:
            examples = re.findall(r"^[-*]\s*(.+)$", examples_section.group(1), re.MULTILINE)

        # Extract content (everything after the metadata comments)
        content_body = re.sub(
            r"<!--\s*.*?\s*-->\n?",
            "",
            content,
            flags=re.MULTILINE,
        ).strip()

        skill = SkillDefinition(
            name=name,
            description=description or name,
            content=content_body,
            triggers=triggers,
            parameters=parameters,
            examples=examples,
            metadata={"file_path": str(path)},
        )

        self._skills[name] = skill
        return skill

    def get_skill(self, name: str) -> SkillDefinition | None:
        """Get a skill by name."""
        return self._skills.get(name)

    def get_skill_by_trigger(self, trigger: str) -> SkillDefinition | None:
        """Get a skill by trigger keyword."""
        for skill in self._skills.values():
            if trigger.lower() in [t.lower() for t in skill.triggers]:
                return skill
        return None

    def list_skills(self) -> list[SkillDefinition]:
        """List all loaded skills."""
        return list(self._skills.values())

    def reload_skill(self, name: str) -> SkillDefinition | None:
        """Reload a skill from its file."""
        skill = self._skills.get(name)
        if skill and skill.metadata.get("file_path"):
            return self._load_skill_file(Path(skill.metadata["file_path"]))
        return None

    def build_skills_context(self, include_all: bool = False) -> str:
        """Build a context string with all skills.

        Args:
            include_all: If True, include full skill content.
                        If False, include only names and descriptions.

        Returns:
            Formatted context string
        """
        if not self._skills:
            return "No skills available."

        parts = ["# Available Skills", ""]
        for skill in self._skills.values():
            if include_all:
                parts.append(skill.to_prompt())
            else:
                parts.append(f"- **{skill.name}**: {skill.description}")
            parts.append("")

        return "\n".join(parts)

    def register_skill(
        self,
        name: str,
        content: str,
        description: str = "",
        triggers: list[str] | None = None,
        **metadata: Any,
    ) -> SkillDefinition:
        """Register a skill programmatically."""
        skill = SkillDefinition(
            name=name,
            description=description or name,
            content=content,
            triggers=triggers or [],
            metadata=metadata,
        )
        self._skills[name] = skill
        return skill
