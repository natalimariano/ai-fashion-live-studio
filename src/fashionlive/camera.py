"""Câmera virtual sutil, no estilo de câmera de estúdio de live.

Regras do perfil REALISMO PRIORITÁRIO:
- parte dos planos fica parada (câmera em tripé);
- movimentos lentos, com aceleração suave (ease in/out);
- zoom máximo de ~6% e deriva máxima de ~1,5% do quadro;
- micro-tremor de baixa frequência, quase imperceptível (não é "shake" de efeito).
"""

from __future__ import annotations

import random

from .models import CameraMove, SegmentSource
from .profiles import RenderProfile


def choose_move(rng: random.Random, profile: RenderProfile, source: SegmentSource,
                duration: float, previous: CameraMove | None) -> CameraMove:
    shake = profile.handheld_shake
    if rng.random() < profile.camera_hold_ratio or duration < 3.5:
        return CameraMove("hold", shake=shake)

    options = ["push_in", "pull_out", "drift"]
    if source == SegmentSource.STILL_DETAIL:
        options = ["push_in", "drift"]  # foto de detalhe: aproximação lenta
    if previous and previous.kind in options and len(options) > 1:
        options.remove(previous.kind)    # não repetir o mesmo movimento em sequência
    kind = rng.choice(options)

    # Amplitude proporcional à duração: planos curtos quase não se movem.
    amp = min(1.0, duration / profile.max_segment)
    zoom = profile.max_zoom * amp * rng.uniform(0.5, 1.0)
    drift = profile.max_drift * amp * rng.uniform(0.4, 1.0)
    if kind == "push_in":
        return CameraMove(kind, 1.0, 1.0 + zoom, rng.choice([-1, 1]) * drift * 0.3, 0.0, shake)
    if kind == "pull_out":
        return CameraMove(kind, 1.0 + zoom, 1.0, rng.choice([-1, 1]) * drift * 0.3, 0.0, shake)
    return CameraMove("drift", 1.0 + profile.max_zoom * 0.5, 1.0 + profile.max_zoom * 0.5,
                      rng.choice([-1, 1]) * drift, rng.choice([-1, 1]) * drift * 0.4, shake)


def zoompan_filter(move: CameraMove, duration: float, profile: RenderProfile, seed: int = 0) -> str:
    """Gera um filtro ffmpeg (scale + zoompan) que aplica o movimento ao plano.

    A entrada é escalonada para cobrir o quadro de saída com margem, para que a
    deriva e o tremor nunca mostrem bordas.
    """
    W, H, fps = profile.width, profile.height, profile.fps
    frames = max(1, round(duration * fps))
    margin = 1.0 + max(move.zoom_from, move.zoom_to) - 1.0 + 2 * (abs(move.drift_x) + abs(move.drift_y)) + 4 * move.shake + 0.01
    cw, ch = _even(W * margin), _even(H * margin)

    # Progresso com ease in/out (cosseno), de 0 a 1 ao longo do plano.
    p = f"(0.5-0.5*cos(PI*min(on/{frames},1)))"
    base = margin  # zoom 1.0 do movimento == quadro de saída inteiro dentro da margem
    z = f"({base:.5f}*({move.zoom_from:.5f}+({move.zoom_to - move.zoom_from:.5f})*{p}))"

    # Tremor: soma de senos lentos e incomensuráveis (0,3–0,9 Hz), fase por semente.
    r = random.Random(seed)
    ph = [r.uniform(0, 6.283) for _ in range(4)]
    t = f"(on/{fps})"
    sx = f"({move.shake:.5f}*iw*(0.6*sin(2*PI*0.31*{t}+{ph[0]:.3f})+0.4*sin(2*PI*0.83*{t}+{ph[1]:.3f})))"
    sy = f"({move.shake:.5f}*ih*(0.6*sin(2*PI*0.27*{t}+{ph[2]:.3f})+0.4*sin(2*PI*0.71*{t}+{ph[3]:.3f})))"
    dx = f"({move.drift_x:.5f}*iw*({p}-0.5))"
    dy = f"({move.drift_y:.5f}*ih*({p}-0.5))"
    x = f"iw/2-(iw/zoom/2)+{dx}+{sx}"
    y = f"ih/2-(ih/zoom/2)+{dy}+{sy}"

    return (
        f"fps={fps},scale={cw}:{ch}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={cw}:{ch},"
        f"zoompan=z='{z}':x='{x}':y='{y}':d=1:s={W}x{H}:fps={fps}"
    )


def _even(v: float) -> int:
    v = int(round(v))
    return v + (v % 2)
