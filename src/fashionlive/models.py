"""Estruturas de dados serializáveis do pipeline."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class AssetKind(str, Enum):
    VIDEO = "video"
    IMAGE = "image"
    BACKGROUND = "background"  # plano do cenário vazio (referência de consistência)
    AUDIO = "audio"


class View(str, Enum):
    FRONT = "front"
    PROFILE = "profile"
    BACK = "back"
    DETAIL = "detail"
    UNKNOWN = "unknown"


# Tags visuais conhecidas. Um recurso só é usado para uma fala se tiver as tags exigidas.
KNOWN_TAGS = {
    "sleeve_visible",   # manga visível
    "drape_visible",    # caimento visível (corpo inteiro / movimento)
    "fabric_closeup",   # close de tecido
    "color_accurate",   # luz neutra, cor fiel ao produto
    "full_body",
    "face_visible",     # rosto de frente (necessário para lip sync)
    "pointing_detail",  # apresentadora aponta um detalhe
    "talking",          # a pessoa já está falando no material original
    "neckline_visible",
    "length_visible",
}


@dataclass
class Asset:
    id: str
    path: str
    kind: AssetKind
    view: View = View.UNKNOWN
    tags: list[str] = field(default_factory=list)
    duration: float = 0.0  # segundos (0 para imagens)
    width: int = 0
    height: int = 0
    fps: float = 0.0
    has_audio: bool = False
    product_id: str | None = None
    notes: str = ""

    @property
    def is_motion(self) -> bool:
        return self.kind == AssetKind.VIDEO

    def has_tags(self, required: set[str]) -> bool:
        return required.issubset(set(self.tags))


@dataclass
class Product:
    id: str
    name: str
    colors: list[str] = field(default_factory=list)  # nomes das cores reais
    reference_image: str | None = None               # foto de referência fiel (cor/modelagem)
    details: list[str] = field(default_factory=list)  # ex.: "botões de madrepérola"


@dataclass
class ScriptBeat:
    index: int
    text: str
    topics: list[str] = field(default_factory=list)
    product_id: str | None = None
    est_duration: float = 0.0  # estimativa antes do TTS
    pause_after: float = 0.6   # pausa natural após a fala (s)


class SegmentSource(str, Enum):
    ORIGINAL = "original"            # trecho do material real
    GENERATE_MOTION = "generate"     # gerar movimento a partir de referência real (image-to-video)
    TALKING = "talking"              # apresentadora falando (avatar / lip sync)
    STILL_DETAIL = "still_detail"    # foto de detalhe com câmera virtual lenta
    MISSING = "missing_material"     # não há referência real: não inventar


@dataclass
class CameraMove:
    kind: str = "hold"          # hold | push_in | pull_out | drift | handheld
    zoom_from: float = 1.0
    zoom_to: float = 1.0
    drift_x: float = 0.0        # fração da largura
    drift_y: float = 0.0
    shake: float = 0.0          # amplitude do micro-tremor (fração)


@dataclass
class Segment:
    id: str
    start: float
    duration: float
    beat_index: int | None
    source: SegmentSource
    asset_id: str | None
    asset_in: float = 0.0       # ponto de entrada no recurso
    camera: CameraMove = field(default_factory=CameraMove)
    needs_lipsync: bool = False
    reference_image: str | None = None  # para geração
    generation_prompt: str = ""
    match_score: float = 0.0
    topics: list[str] = field(default_factory=list)
    rendered_path: str | None = None
    audio_path: str | None = None
    status: str = "planned"     # planned | rendered | failed_qa | approved
    notes: list[str] = field(default_factory=list)


@dataclass
class LivePlan:
    title: str
    profile: str
    strategy: str
    target_duration: float
    width: int
    height: int
    fps: int
    segments: list[Segment] = field(default_factory=list)
    beats: list[ScriptBeat] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)
    ai_disclosure: str = (
        "Conteúdo audiovisual produzido e/ou montado com inteligência artificial."
    )

    @property
    def total_duration(self) -> float:
        return sum(s.duration for s in self.segments)

    def to_json(self) -> str:
        return json.dumps(_to_jsonable(self), ensure_ascii=False, indent=2)

    def save(self, path: str | Path) -> None:
        Path(path).write_text(self.to_json(), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "LivePlan":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        segs = []
        for s in data.pop("segments"):
            s["source"] = SegmentSource(s["source"])
            s["camera"] = CameraMove(**s["camera"])
            segs.append(Segment(**s))
        beats = [ScriptBeat(**b) for b in data.pop("beats")]
        return cls(segments=segs, beats=beats, **data)


@dataclass
class QAIssue:
    segment_id: str | None
    kind: str        # scene | product | repetition | cut | audio | sync | identity | distortion
    severity: str    # info | warning | fail
    detail: str
    value: float | None = None


@dataclass
class QAReport:
    passed: bool
    issues: list[QAIssue] = field(default_factory=list)
    checks_run: list[str] = field(default_factory=list)
    checks_unavailable: list[str] = field(default_factory=list)

    @property
    def segments_to_regenerate(self) -> list[str]:
        return sorted({i.segment_id for i in self.issues if i.severity == "fail" and i.segment_id})

    def to_json(self) -> str:
        d = _to_jsonable(self)
        d["segments_to_regenerate"] = self.segments_to_regenerate
        return json.dumps(d, ensure_ascii=False, indent=2)


def _to_jsonable(obj: Any) -> Any:
    if hasattr(obj, "__dataclass_fields__"):
        return {k: _to_jsonable(v) for k, v in asdict(obj).items()}
    if isinstance(obj, Enum):
        return obj.value
    if isinstance(obj, dict):
        return {k: _to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_to_jsonable(v) for v in obj]
    return obj
