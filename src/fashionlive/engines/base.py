"""Interfaces dos motores de geração. Qualquer fornecedor entra por aqui.

Para adicionar um motor novo (ex.: servidor próprio com InfiniteTalk), implemente
a interface correspondente e registre com `register("nome", Classe)`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol, runtime_checkable


class EngineUnavailable(RuntimeError):
    """Motor sem credencial, sem dependência ou indisponível."""


@dataclass
class AudioResult:
    path: Path
    duration: float


@dataclass
class VideoResult:
    path: Path
    duration: float
    engine: str
    metadata: dict = field(default_factory=dict)


@dataclass
class VideoRequest:
    """Pedido de geração de movimento a partir de referências REAIS."""

    reference_image: Path                 # foto real da modelo com a peça (obrigatória)
    prompt: str
    duration: float
    extra_references: list[Path] = field(default_factory=list)  # outros ângulos reais
    motion_reference: Path | None = None  # vídeo curto real como referência de movimento
    scene_reference: Path | None = None   # foto do cenário (consistência)
    negative_prompt: str = (
        "mudança de roupa, mudança de cor, tecido diferente, rosto diferente, dedos extras, "
        "mãos deformadas, objetos surgindo, cenário mudando, câmera tremida, zoom rápido, "
        "texto, legenda, marca d'água"
    )
    aspect_ratio: str = "9:16"
    seed: int | None = None


@runtime_checkable
class TTSEngine(Protocol):
    name: str
    def synthesize(self, text: str, out: Path, *, voice: str = "") -> AudioResult: ...


@runtime_checkable
class VideoEngine(Protocol):
    name: str
    def generate(self, request: VideoRequest, out: Path) -> VideoResult: ...


@runtime_checkable
class TalkingEngine(Protocol):
    """Imagem real + áudio → apresentadora falando (corpo/rosto animados)."""
    name: str
    def animate(self, image: Path, audio: Path, out: Path, *, prompt: str = "") -> VideoResult: ...


@runtime_checkable
class LipSyncEngine(Protocol):
    """Vídeo existente + áudio → mesmo vídeo com a boca sincronizada."""
    name: str
    def sync(self, video: Path, audio: Path, out: Path) -> VideoResult: ...


@runtime_checkable
class AmbienceEngine(Protocol):
    name: str
    def ambience(self, duration: float, out: Path) -> AudioResult: ...


_REGISTRY: dict[str, Callable[..., object]] = {}


def register(name: str, factory: Callable[..., object]) -> None:
    _REGISTRY[name] = factory


def create(name: str, **options) -> object:
    if name not in _REGISTRY:
        raise EngineUnavailable(f"Motor desconhecido: {name}. Disponíveis: {sorted(_REGISTRY)}")
    return _REGISTRY[name](**options)


def available() -> list[str]:
    return sorted(_REGISTRY)
