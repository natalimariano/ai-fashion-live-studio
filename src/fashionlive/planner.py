"""Planejador da linha do tempo da live.

Para cada fala, escolhe o recurso visual que mostra o que está sendo dito,
respeitando as regras de realismo do perfil:
- nunca o mesmo trecho de vídeo duas vezes dentro de `min_reuse_gap`;
- nunca dois planos seguidos do mesmo recurso;
- sem loop ida-e-volta e sem espelhamento;
- vista que não existe no material real NÃO é inventada: vira aviso e pedido de material;
- quando falta material e há motor generativo, pede geração a partir de referência real.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from .camera import choose_move
from .engines import EngineSet
from .models import Asset, AssetKind, LivePlan, ScriptBeat, Segment, SegmentSource, View
from .profiles import RenderProfile
from .project import Project
from .script.binding import GENERAL, TOPIC_BY_NAME, score_asset
from .strategy import MaterialAssessment, Strategy

MATCH_THRESHOLD = 0.55

# Ações de apresentação por tópico, para motores de geração (inglês rende melhor).
ACTION_PROMPTS = {
    "caimento": "she turns slowly a quarter to the side and back, letting the garment drape and move naturally",
    "perfil": "she turns slowly to show her profile, then looks back at the camera",
    "costas": "she turns slowly to show the back of the garment, then turns back to face the camera",
    "manga": "she lifts one arm slightly and gently touches the sleeve to show it",
    "tecido": "she softly holds the fabric between her fingers near the waist to show the texture",
    "detalhe": "she points gently to a garment detail with one hand, natural relaxed gesture",
    "comprimento": "she takes one small step and smooths the garment with her hands to show its length",
    "decote": "she adjusts the neckline lightly with one hand and smiles",
    GENERAL: "she stands naturally, small weight shift, subtle hand gestures, friendly expression",
}
FIDELITY_PROMPT = (
    "Realistic handheld-free studio livestream shot inside a real clothing boutique, "
    "same woman, same face, same outfit exactly as in the reference image, identical colors, "
    "fabric and cut, natural daylight and soft practical lights, realistic shadows, shallow but "
    "natural depth of field, static camera at chest height, natural blinking and breathing. "
)


@dataclass
class _Usage:
    timeline: float
    t_in: float
    t_out: float


@dataclass
class _State:
    t: float = 0.0
    prev_asset: str | None = None
    prev_move = None
    usage: dict[str, list[_Usage]] = field(default_factory=dict)


class TimelinePlanner:
    def __init__(self, project: Project, profile: RenderProfile, engines: EngineSet,
                 assessment: MaterialAssessment, seed: int = 7):
        self.project = project
        self.profile = profile
        self.engines = engines
        self.assessment = assessment
        self.rng = random.Random(seed)
        self.visuals = [a for a in project.assets if a.kind in (AssetKind.VIDEO, AssetKind.IMAGE)]
        self.warnings: list[str] = []
        self.recommendations: list[str] = list(assessment.recommendations)

    # -------------------------------------------------------------- público
    def plan(self, beats: list[ScriptBeat], durations: dict[int, float] | None = None) -> LivePlan:
        st = _State()
        segments: list[Segment] = []
        for beat in beats:
            speech = (durations or {}).get(beat.index, beat.est_duration)
            total = speech + beat.pause_after
            segments.extend(self._plan_beat(beat, total, st))

        plan = LivePlan(
            title=self.project.title, profile=self.profile.name,
            strategy=self.assessment.strategy.value, target_duration=self.project.target_duration,
            width=self.profile.width, height=self.profile.height, fps=self.profile.fps,
            segments=segments, beats=beats,
            warnings=self.assessment.warnings + self.engines.warnings + self.warnings,
            recommendations=_dedupe(self.recommendations),
        )
        covered = plan.total_duration
        if covered < self.project.target_duration * 0.95:
            plan.warnings.append(
                f"O roteiro cobre {covered/60:.1f} min de {self.project.target_duration/60:.0f} min. "
                "Amplie o roteiro (mais produtos, interação, detalhes) — o sistema não repete falas "
                "para preencher tempo, porque isso denuncia a montagem."
            )
        return plan

    # ------------------------------------------------------------- interno
    def _plan_beat(self, beat: ScriptBeat, total: float, st: _State) -> list[Segment]:
        p = self.profile
        pieces = max(1, math.ceil(total / p.max_segment))
        ideal = total / pieces
        out: list[Segment] = []
        remaining = total
        while remaining > 0.05:
            want = min(remaining, ideal if remaining > ideal * 1.2 else remaining)
            seg = self._choose(beat, want, st, len(out))
            # Não deixar sobra menor que o mínimo: absorve no segmento atual se o recurso permitir.
            left = remaining - seg.duration
            if 0 < left < p.min_segment * 0.5 and seg.source != SegmentSource.ORIGINAL:
                seg.duration = round(seg.duration + left, 3)
            out.append(seg)
            remaining -= seg.duration
            st.t += seg.duration
        return out

    def _choose(self, beat: ScriptBeat, want: float, st: _State, n_in_beat: int) -> Segment:
        p = self.profile
        topics = beat.topics or [GENERAL]
        seg_id = f"s{beat.index:03d}_{n_in_beat}"
        has_lipsync = self.engines.lipsync is not None
        hybrid = self.assessment.strategy == Strategy.HYBRID_GENERATIVE

        # 1) Falas dirigidas à câmera (gerais, preço) com motor de avatar → apresentadora falando.
        if hybrid and self.engines.talking and set(topics) <= {GENERAL, "preco"} and n_in_beat == 0:
            ref = self._reference_for(topics, beat.product_id, need_face=True)
            if ref:
                return self._segment(seg_id, beat, want, SegmentSource.TALKING, None, st,
                                     reference=ref, score=0.9, topics=topics,
                                     prompt=FIDELITY_PROMPT + ACTION_PROMPTS[GENERAL])

        # 2) Melhor recurso real compatível e ainda não "gasto".
        best: tuple[float, Asset, float, float] | None = None
        for a in self.visuals:
            m = score_asset(a, topics, beat.product_id)
            if m.score <= 0:
                continue
            score = m.score
            if a.id == st.prev_asset:
                score -= 0.35                      # evita dois planos seguidos do mesmo recurso
            if "talking" in a.tags and not has_lipsync:
                score -= 0.3                       # boca mexendo fora de sincronia
            window = self._window(a, want, st)
            if window is None:
                continue
            t_in, length = window
            if a.is_motion and length < min(want, p.min_segment) - 0.01:
                score -= 0.2
            if a.is_motion and 0.05 < want - length < p.min_segment:
                score -= 0.25                      # deixaria um plano curto demais na sequência
            score += self.rng.uniform(0, 0.04)     # desempate natural
            if best is None or score > best[0]:
                best = (score, a, t_in, length)

        if best and best[0] >= MATCH_THRESHOLD:
            score, a, t_in, length = best
            src = SegmentSource.ORIGINAL if a.is_motion else SegmentSource.STILL_DETAIL
            dur = min(want, length) if a.is_motion else min(want, p.max_segment * 0.7)
            seg = self._segment(seg_id, beat, dur, src, a, st, t_in=t_in, score=score, topics=topics)
            seg.needs_lipsync = has_lipsync and "talking" in a.tags and p.require_lipsync_on_face
            return seg

        # 3) Sem recurso real adequado: gerar a partir de referência real, se possível.
        explicit_views = {v for t in topics if t in TOPIC_BY_NAME for v in TOPIC_BY_NAME[t].views}
        ref = self._reference_for(topics, beat.product_id)
        if hybrid and self.engines.video and ref:
            dur = min(want, 10.0)
            action = next((ACTION_PROMPTS[t] for t in topics if t in ACTION_PROMPTS), ACTION_PROMPTS[GENERAL])
            return self._segment(seg_id, beat, dur, SegmentSource.GENERATE_MOTION, None, st,
                                 reference=ref, score=0.75, topics=topics,
                                 prompt=FIDELITY_PROMPT + action)

        # 4) Nada compatível. Não inventar a vista: usar um plano neutro e sinalizar.
        fallback = best[1] if best else None
        t_in = best[2] if best else 0.0
        length = best[3] if best else want
        missing = [t for t in topics if t != GENERAL]
        msg = (f"Fala {beat.index} fala de {', '.join(missing) or 'tema geral'}, mas não há material "
               "real que mostre isso.")
        if explicit_views - self.assessment.views:
            self.recommendations.append(
                f"Envie material real da vista {', '.join(sorted(v.value for v in explicit_views))} "
                f"(mencionada na fala {beat.index}: \"{beat.text[:60]}…\") ou ajuste o roteiro."
            )
        self.warnings.append(msg)
        dur = min(want, length) if fallback and fallback.is_motion else want
        seg = self._segment(seg_id, beat, dur, SegmentSource.MISSING, fallback, st, t_in=t_in,
                            score=best[0] if best else 0.0, topics=topics)
        seg.notes.append(msg)
        return seg

    def _segment(self, seg_id, beat, dur, source, asset, st, *, t_in=0.0, reference=None,
                 score=0.0, topics=(), prompt="") -> Segment:
        move = choose_move(self.rng, self.profile, source, dur, st.prev_move)
        seg = Segment(
            id=seg_id, start=st.t, duration=round(dur, 3), beat_index=beat.index, source=source,
            asset_id=asset.id if asset else None, asset_in=round(t_in, 3), camera=move,
            reference_image=reference, generation_prompt=prompt, match_score=round(score, 3),
            topics=list(topics),
        )
        if asset is not None:
            st.usage.setdefault(asset.id, []).append(_Usage(st.t, t_in, t_in + dur))
        st.prev_asset = asset.id if asset else None
        st.prev_move = move
        return seg

    def _window(self, a: Asset, want: float, st: _State) -> tuple[float, float] | None:
        """Escolhe um trecho do recurso que não foi usado recentemente.

        Retorna (ponto de entrada, duração disponível) ou None se o recurso está esgotado.
        """
        p = self.profile
        uses = st.usage.get(a.id, [])
        if len(uses) >= p.max_reuse_per_asset * (max(1, int(a.duration // p.min_segment)) if a.is_motion else 1):
            return None
        recent = [u for u in uses if st.t - u.timeline < p.min_reuse_gap]
        if not a.is_motion:
            return (0.0, want) if not recent else None

        length = min(want, a.duration)
        step = 0.5
        candidates = [i * step for i in range(int(max(0.0, a.duration - length) / step) + 1)]
        self.rng.shuffle(candidates)
        best: tuple[float, float] | None = None
        for c in candidates:
            # Comprimento livre a partir de c até o próximo trecho usado recentemente.
            if any(u.t_in - 0.01 <= c < u.t_out for u in recent):
                continue  # ponto de entrada dentro de um trecho usado recentemente
            end = c + length
            next_used = min((u.t_in for u in recent if u.t_in > c), default=None)
            if next_used is not None and next_used < end:
                end = next_used
                if end - c < min(p.min_segment, length):
                    continue
            if best is None or end - c > best[1]:
                best = (c, end - c)
                if best[1] >= length - 0.01:
                    break
        return best

    def _reference_for(self, topics: list[str], product_id: str | None, need_face: bool = False) -> str | None:
        """Escolhe uma foto REAL compatível com a vista pedida (nunca inventa a vista)."""
        views = {v for t in topics if t in TOPIC_BY_NAME for v in TOPIC_BY_NAME[t].views}
        images = [a for a in self.project.assets if a.kind == AssetKind.IMAGE
                  and (not product_id or not a.product_id or a.product_id == product_id)]
        if need_face:
            images = [a for a in images if "face_visible" in a.tags] or [
                a for a in images if a.view == View.FRONT]
        if views:
            images = [a for a in images if a.view in views]
            return images[0].path if images else None
        images.sort(key=lambda a: (a.view != View.FRONT, "full_body" not in a.tags))
        if images:
            return images[0].path
        prod = self.project.product(product_id)
        return prod.reference_image if prod else None


def _dedupe(items: list[str]) -> list[str]:
    seen, out = set(), []
    for i in items:
        if i not in seen:
            seen.add(i)
            out.append(i)
    return out
