"""Motores plugáveis. Importar este pacote registra todos os motores incluídos."""

from __future__ import annotations

from dataclasses import dataclass, field

from . import elevenlabs, fal, local, piper_tts  # noqa: F401  (registro)
from .base import (AmbienceEngine, EngineUnavailable, LipSyncEngine, TalkingEngine, TTSEngine,
                   VideoEngine, VideoRequest, create)

ROLES = ("tts", "video", "talking", "lipsync", "ambience")
DEFAULTS = {"tts": {"name": "local-silence"}, "ambience": {"name": "local-room-tone"}}


@dataclass
class EngineSet:
    tts: TTSEngine
    ambience: AmbienceEngine
    video: VideoEngine | None = None
    talking: TalkingEngine | None = None
    lipsync: LipSyncEngine | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def generative_available(self) -> bool:
        return self.video is not None or self.talking is not None

    def describe(self) -> dict[str, str]:
        return {r: (getattr(self, r).name if getattr(self, r) else "—") for r in ROLES}


def build_engines(config: dict | None) -> EngineSet:
    """Monta os motores a partir da seção [engines] da configuração.

    Um motor remoto sem credencial não derruba o sistema: fica indisponível e o
    planejador escolhe a estratégia de acordo (com aviso explícito).
    """
    config = config or {}
    built: dict[str, object | None] = {}
    warnings: list[str] = []
    for role in ROLES:
        spec = dict(config.get(role) or DEFAULTS.get(role) or {})
        name = spec.pop("name", None)
        if not name:
            built[role] = None
            continue
        try:
            built[role] = create(name, **spec)
        except EngineUnavailable as e:
            warnings.append(f"Motor '{role}' ({name}) indisponível: {e}")
            fallback = DEFAULTS.get(role)
            built[role] = create(fallback["name"]) if fallback else None
    return EngineSet(warnings=warnings, **built)  # type: ignore[arg-type]


__all__ = ["EngineSet", "build_engines", "VideoRequest", "EngineUnavailable"]
