"""Shared data structures for model sources."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import List, Optional


@dataclass
class Profile:
    profile_id: str
    title: str
    colors: List[str]
    color_source: str  # "profile" (filament config) or "image" (cover clustering)
    print_minutes: Optional[float] = None
    weight_g: Optional[float] = None
    material: Optional[str] = None
    needs_support: Optional[bool] = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ModelRecord:
    source: str
    model_id: str
    title: str
    url: str
    thumb: Optional[str] = None
    license: Optional[str] = None
    mmu: Optional[bool] = None
    needs_support: Optional[bool] = None
    profiles: List[Profile] = field(default_factory=list)
    extra: dict = field(default_factory=dict)

    @property
    def color_count(self) -> int:
        if not self.profiles:
            return 0
        return max(len(p.colors) for p in self.profiles)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["color_count"] = self.color_count
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "ModelRecord":
        from ..color import normalize_hex

        def clean(colors):
            out = []
            for c in colors or []:
                try:
                    out.append(normalize_hex(c))
                except (ValueError, TypeError):
                    continue
            return out

        profiles = []
        for p in data.get("profiles", []):
            p = dict(p)
            p["colors"] = clean(p.get("colors"))
            profiles.append(Profile(**p))
        return cls(
            source=data["source"],
            model_id=str(data["model_id"]),
            title=data.get("title", ""),
            url=data.get("url", ""),
            thumb=data.get("thumb"),
            license=data.get("license"),
            mmu=data.get("mmu"),
            needs_support=data.get("needs_support"),
            profiles=profiles,
            extra=data.get("extra", {}),
        )


def looks_like_support(*texts: Optional[str]) -> Optional[bool]:
    joined = " ".join(t for t in texts if t).lower()
    if not joined:
        return None
    if "support-free" in joined or "support free" in joined or "no support" in joined:
        return False
    if "support" in joined or "サポート" in joined or "支撑" in joined:
        return True
    return None
