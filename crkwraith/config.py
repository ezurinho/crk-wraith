"""Config model for CRK Wraith: one JSON file, validated on every write."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

NAME_RE = re.compile(r"[^a-z0-9_-]+")
TAP_RE = re.compile(r"^\s*(-?\d+)\s*,\s*(-?\d+)\s*$")
DEFAULT_PORT = 16384


def sanitize_name(raw: str) -> str:
    """Lowercase slug used for template files and action names."""
    name = NAME_RE.sub("-", str(raw).strip().lower()).strip("-_")
    name = re.sub(r"-{2,}", "-", name)
    if not name:
        raise ValueError("name is empty after sanitising")
    return name[:32]


def clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


@dataclass
class ActionSpec:
    name: str
    template: str
    threshold: float = 0.82
    cooldown_ms: int = 900
    tap: list[int] | None = None          # fixed device point; wins over the match centre
    offset: list[int] = field(default_factory=lambda: [0, 0])
    enabled: bool = True

    def normalised(self) -> "ActionSpec":
        tap = None
        if self.tap is not None:
            if len(self.tap) != 2:
                raise ValueError(f"{self.name}: tap needs [x, y]")
            tap = [int(self.tap[0]), int(self.tap[1])]
        offset = list(self.offset) if self.offset is not None else [0, 0]
        if len(offset) != 2:
            raise ValueError(f"{self.name}: offset needs [dx, dy]")
        return ActionSpec(
            name=sanitize_name(self.name),
            template=sanitize_name(self.template),
            threshold=round(clamp(float(self.threshold), 0.05, 0.999), 3),
            cooldown_ms=int(clamp(int(self.cooldown_ms), 0, 600_000)),
            tap=tap,
            offset=[int(offset[0]), int(offset[1])],
            enabled=bool(self.enabled),
        )

    def to_json(self) -> dict:
        return {
            "name": self.name,
            "template": self.template,
            "threshold": self.threshold,
            "cooldown_ms": self.cooldown_ms,
            "tap": list(self.tap) if self.tap else None,
            "offset": list(self.offset),
            "enabled": self.enabled,
        }

    @classmethod
    def from_json(cls, raw: dict) -> "ActionSpec":
        if not isinstance(raw, dict):
            raise ValueError("action must be a JSON object")
        try:
            tap = raw.get("tap")
            if isinstance(tap, str):
                match = TAP_RE.match(tap)
                if not match:
                    raise ValueError(f"tap must look like '640,360' — got {tap!r}")
                tap = [int(match.group(1)), int(match.group(2))]
            elif tap is not None and len(tap) != 2:
                raise ValueError("tap must be [x, y] or null")
            return cls(
                name=str(raw["name"]),
                template=str(raw["template"]),
                threshold=float(raw.get("threshold", 0.82)),
                cooldown_ms=int(raw.get("cooldown_ms", 900)),
                tap=tap,
                offset=list(raw.get("offset", [0, 0])),
                enabled=bool(raw.get("enabled", True)),
            )
        except KeyError as exc:
            raise ValueError(f"action is missing '{exc.args[0]}'") from exc


@dataclass
class Config:
    confidence: float = 0.82
    tick_ms: int = 700
    template_width: int = 0               # 0 = templates already match the device resolution
    actions: list[ActionSpec] = field(default_factory=list)

    def normalised(self) -> "Config":
        actions = [action.normalised() for action in self.actions]
        seen: set[str] = set()
        for action in actions:
            if action.name in seen:
                raise ValueError(f"duplicate action name: {action.name}")
            seen.add(action.name)
        return Config(
            confidence=round(clamp(float(self.confidence), 0.05, 0.999), 3),
            tick_ms=int(clamp(int(self.tick_ms), 150, 10_000)),
            template_width=int(clamp(int(self.template_width), 0, 8192)),
            actions=actions,
        )

    def to_json(self) -> dict:
        return {
            "confidence": self.confidence,
            "tick_ms": self.tick_ms,
            "template_width": self.template_width,
            "actions": [action.to_json() for action in self.actions],
        }

    @classmethod
    def from_json(cls, raw: dict) -> "Config":
        if not isinstance(raw, dict):
            raise ValueError("config must be a JSON object")
        actions_raw = raw.get("actions", [])
        if not isinstance(actions_raw, list):
            raise ValueError("actions must be a list")
        return cls(
            confidence=float(raw.get("confidence", 0.82)),
            tick_ms=int(raw.get("tick_ms", 700)),
            template_width=int(raw.get("template_width", 0)),
            actions=[ActionSpec.from_json(item) for item in actions_raw],
        ).normalised()

    @classmethod
    def load(cls, path: Path) -> "Config":
        path = Path(path)
        if not path.is_file():
            return default_config()
        return cls.from_json(json.loads(path.read_text(encoding="utf-8")))

    def save(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(self.to_json(), indent=2) + "\n"
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)


# First-run outline. Actions stay listed even before the PNG exists so the
# dashboard shows what is still missing; the engine warns once per template.
DEFAULT_ACTIONS: tuple[tuple[str, int], ...] = (
    ("claim", 1500),
    ("confirm", 1200),
    ("ok", 1000),
    ("replay", 1500),
    ("ready", 1800),
    ("play", 2000),
)


def default_config() -> Config:
    return Config(
        actions=[
            ActionSpec(name=name, template=name, cooldown_ms=cooldown)
            for name, cooldown in DEFAULT_ACTIONS
        ]
    )


def default_home() -> Path:
    """Repository root: config/, templates/ and shots/ sit beside the package."""
    return Path(__file__).resolve().parent.parent
