"""Perfis de renderização. REALISMO_PRIORITARIO é o padrão do sistema."""

from __future__ import annotations

from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class RenderProfile:
    name: str
    description: str

    # Saída
    width: int = 1080
    height: int = 1920
    fps: int = 30
    crf: int = 18
    audio_bitrate: str = "192k"
    target_lufs: float = -16.0

    # Transições: só cortes secos, como uma live real trocando de plano.
    allowed_transitions: tuple[str, ...] = ("cut",)

    # Câmera virtual (frações do quadro)
    max_zoom: float = 0.06
    max_drift: float = 0.015
    handheld_shake: float = 0.0015
    camera_hold_ratio: float = 0.4  # fração dos segmentos sem movimento de câmera

    # Segmentação
    min_segment: float = 3.0
    max_segment: float = 12.0

    # Reutilização de material original
    min_reuse_gap: float = 480.0     # s entre dois usos do mesmo trecho
    max_reuse_per_asset: int = 6
    allow_pingpong: bool = False     # loop ida-e-volta denuncia artificialidade
    allow_mirror: bool = False       # espelhar inverte estampas/logos: infidelidade ao produto

    # Fidelidade
    allow_invented_views: bool = False  # nunca pedir vista sem referência real
    require_lipsync_on_face: bool = True

    # Áudio
    ambience_db: float = -38.0       # ambiente bem abaixo da fala
    max_silence: float = 1.2         # silêncio absoluto máximo (s)

    # Acabamento (mínimo: só para casar planos de origens diferentes)
    grain: float = 3.0
    color_filter: str | None = None

    # Limiares de QA
    qa_scene_min_similarity: float = 0.80
    qa_product_max_delta_e: float = 12.0
    qa_cut_max_luma_jump: float = 0.22
    qa_repetition_window: float = 480.0
    qa_sync_tolerance: float = 0.08
    qa_identity_min_similarity: float = 0.55

    extra: dict = field(default_factory=dict)


REALISMO_PRIORITARIO = RenderProfile(
    name="realismo_prioritario",
    description=(
        "REALISMO PRIORITÁRIO — padrão. Prioriza realismo, consistência de identidade, "
        "cenário e roupa, movimentos naturais, sincronia audiovisual e continuidade; "
        "reduz efeitos e transições."
    ),
)

# Perfil de rascunho: mesma lógica, render rápido para revisar o plano.
RASCUNHO = replace(
    REALISMO_PRIORITARIO,
    name="rascunho",
    description="Prévia rápida em baixa resolução. Não usar para publicação.",
    width=540,
    height=960,
    crf=30,
    grain=0.0,
)

PROFILES = {p.name: p for p in (REALISMO_PRIORITARIO, RASCUNHO)}
DEFAULT_PROFILE = REALISMO_PRIORITARIO


def get_profile(name: str | None = None, *, landscape: bool = False) -> RenderProfile:
    profile = PROFILES[name] if name else DEFAULT_PROFILE
    if landscape:
        profile = replace(profile, width=profile.height, height=profile.width)
    return profile
