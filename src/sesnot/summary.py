"""The structured result of summarising a note, shared by every summariser."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class ActionItem:
    task: str
    owner: str | None = None  # a name, "ben" (the speaker) or "biz" (the team)
    due: str | None = None  # ISO date or datetime
    due_text: str | None = None  # the words that gave the date: "cuma gününe kadar"


@dataclass
class Summary:
    title: str
    bullets: list[str]
    action_items: list[ActionItem] = field(default_factory=list)
    decisions: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    engine: str = "rules"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> Summary:
        return cls(
            title=str(d.get("title") or "").strip() or "Sesli not",
            bullets=[str(b) for b in d.get("bullets") or []],
            action_items=[
                ActionItem(**{k: a.get(k) for k in ("task", "owner", "due", "due_text")})
                for a in d.get("action_items") or []
            ],
            decisions=[str(x) for x in d.get("decisions") or []],
            tags=[str(t) for t in d.get("tags") or []],
            engine=str(d.get("engine") or "rules"),
        )

    def markdown(self) -> str:
        lines = [f"# {self.title}", ""]
        lines += [f"- {b}" for b in self.bullets]
        if self.action_items:
            lines += ["", "## Yapılacaklar", ""]
            for a in self.action_items:
                meta = ", ".join(x for x in (a.owner, a.due) if x)
                lines.append(f"- [ ] {a.task}" + (f" _({meta})_" if meta else ""))
        if self.decisions:
            lines += ["", "## Kararlar", ""] + [f"- {d}" for d in self.decisions]
        if self.tags:
            lines += ["", " ".join(f"#{t}" for t in self.tags)]
        return "\n".join(lines) + "\n"
