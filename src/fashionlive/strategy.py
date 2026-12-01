"""Avalia o material disponível e escolhe a estratégia de produção.

Princípio: um vídeo de 5–15 s NUNCA vira um loop de uma hora. Se o material não
basta, o sistema gera material complementar (quando há motor e referência real)
ou recomenda exatamente o que gravar.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .models import AssetKind, View
from .profiles import RenderProfile
from .project import Project


class Strategy(str, Enum):
    SOURCE_ONLY = "source_only"
    HYBRID_GENERATIVE = "hybrid_generative"
    SOURCE_WITH_CAMERA = "source_with_camera"
    INSUFFICIENT = "insufficient"


@dataclass
class MaterialAssessment:
    video_seconds: float
    views: set[View]
    has_detail: bool
    has_background: bool
    has_face_video: bool
    has_product_reference: bool
    max_unique_seconds: float  # quanto de vídeo original cabe na live sem repetição perceptível
    strategy: Strategy
    warnings: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)


def assess(project: Project, profile: RenderProfile, *, generative_available: bool) -> MaterialAssessment:
    videos = [a for a in project.assets if a.kind == AssetKind.VIDEO]
    images = [a for a in project.assets if a.kind == AssetKind.IMAGE]
    video_seconds = sum(a.duration for a in videos)
    views = {a.view for a in project.assets if a.kind in (AssetKind.VIDEO, AssetKind.IMAGE)}
    views.discard(View.UNKNOWN)
    has_detail = any(a.view == View.DETAIL or "fabric_closeup" in a.tags for a in project.assets)
    has_background = project.background is not None
    has_face_video = any("face_visible" in a.tags for a in videos)
    has_ref = any(p.reference_image for p in project.products) or any(
        a.view == View.FRONT for a in images
    )

    # Cada trecho pode reaparecer no máximo a cada `min_reuse_gap` segundos e até
    # `max_reuse_per_asset` vezes; o resto da duração precisa de outra fonte.
    uses = min(profile.max_reuse_per_asset, max(1, int(project.target_duration // profile.min_reuse_gap)))
    max_unique = video_seconds * uses

    warnings: list[str] = []
    recs: list[str] = []

    if View.FRONT not in views:
        recs.append("Grave ou envie ao menos 15 s da modelo de FRENTE, corpo inteiro, com a peça bem visível.")
    if View.PROFILE not in views:
        recs.append("Grave 10 s girando devagar até o PERFIL, para mostrar o caimento lateral.")
    if View.BACK not in views:
        recs.append(
            "Não há material das COSTAS. O sistema não vai inventar essa vista; "
            "grave 10 s de costas ou envie uma foto de costas se o roteiro mencionar."
        )
    if not has_detail:
        recs.append("Envie closes do tecido e dos detalhes (botões, costuras, estampa) com luz natural.")
    if not has_background:
        recs.append(
            "Envie uma foto ou 5 s do CENÁRIO vazio (mesmo enquadramento). "
            "Ela é usada como referência de consistência do cenário no controle de qualidade."
        )
    if not has_face_video:
        warnings.append("Nenhum vídeo marcado com 'face_visible': falas de frente dependerão de avatar gerado.")

    essential_missing = View.FRONT not in views or not (has_ref or videos)
    if essential_missing:
        strategy = Strategy.INSUFFICIENT
    elif max_unique >= project.target_duration * 0.8 and len(views) >= 2:
        strategy = Strategy.SOURCE_ONLY
    elif generative_available and has_ref:
        strategy = Strategy.HYBRID_GENERATIVE
    else:
        strategy = Strategy.SOURCE_WITH_CAMERA
        coverage = min(1.0, max_unique / max(project.target_duration, 1))
        warnings.append(
            f"Material original cobre ~{coverage:.0%} da duração sem repetição perceptível "
            f"({video_seconds:.0f} s de vídeo). Sem motor generativo configurado, o restante "
            "terá repetição visível. Caminho gratuito: grave mais material real. "
            "Caminho pago: configure um motor de geração (ex.: fal-video/Kling)."
        )
        needed = project.target_duration * 0.8 / uses
        if video_seconds < needed:
            recs.append(
                f"Para {project.target_duration/60:.0f} min de live só com material real, grave "
                f"pelo menos {needed/60:.0f} min de vídeo variado (frente, perfil, caminhando, "
                f"mostrando detalhes). Hoje há {video_seconds:.0f} s."
            )

    return MaterialAssessment(
        video_seconds=video_seconds, views=views, has_detail=has_detail,
        has_background=has_background, has_face_video=has_face_video,
        has_product_reference=has_ref, max_unique_seconds=max_unique,
        strategy=strategy, warnings=warnings, recommendations=recs,
    )
