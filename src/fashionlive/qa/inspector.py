"""Controle de qualidade antes da entrega.

Verificações objetivas e baratas (numpy + ffmpeg). Elas não substituem revisão
humana, mas pegam os defeitos mais comuns de montagem e geração: cenário que
muda, roupa que muda de cor, repetição visível, cortes bruscos, segmentos
instáveis, áudio fora do padrão e dessincronia.

Verificações que exigem modelos dedicados (identidade facial, mãos) ficam em
`checks_unavailable` até um verificador ser plugado (ver `IdentityChecker`).
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

import numpy as np

from ..media import audio_stats, probe, read_frame
from ..models import LivePlan, QAIssue, QAReport, Segment, SegmentSource
from ..profiles import RenderProfile
from ..project import Project

SIZE = (96, 170)  # amostragem reduzida (vertical); suficiente para estatísticas


class IdentityChecker(Protocol):
    """Interface para um verificador de identidade (ex.: InsightFace/ArcFace)."""
    def similarity(self, reference_image: Path, frame: np.ndarray) -> float | None: ...


# ---------------------------------------------------------------- métricas
def rgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    c = np.where(rgb > 0.04045, ((rgb + 0.055) / 1.055) ** 2.4, rgb / 12.92)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = c @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    L = 116 * f[..., 1] - 16
    a = 500 * (f[..., 0] - f[..., 1])
    b = 200 * (f[..., 1] - f[..., 2])
    return np.stack([L, a, b], axis=-1)


def center_color(frame: np.ndarray) -> np.ndarray:
    h, w, _ = frame.shape
    crop = frame[int(h * 0.3): int(h * 0.75), int(w * 0.3): int(w * 0.7)]
    return np.median(rgb_to_lab(crop).reshape(-1, 3), axis=0)


def delta_e(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(a - b))


def border_region(frame: np.ndarray) -> np.ndarray:
    """Bordas do quadro: onde está o cenário (a modelo costuma ocupar o centro)."""
    h, w, _ = frame.shape
    top = frame[: int(h * 0.18)].reshape(-1, 3)
    left = frame[:, : int(w * 0.15)].reshape(-1, 3)
    right = frame[:, int(w * 0.85):].reshape(-1, 3)
    return np.concatenate([top, left, right])


def hist_similarity(a: np.ndarray, b: np.ndarray, bins: int = 12) -> float:
    sims = []
    for ch in range(3):
        ha, _ = np.histogram(a[:, ch], bins=bins, range=(0, 1))
        hb, _ = np.histogram(b[:, ch], bins=bins, range=(0, 1))
        ha = ha / max(ha.sum(), 1)
        hb = hb / max(hb.sum(), 1)
        sims.append(np.minimum(ha, hb).sum())
    return float(np.mean(sims))


def structure_similarity(a: np.ndarray, b: np.ndarray) -> float:
    ga, gb = a.mean(axis=-1), b.mean(axis=-1)
    ga, gb = ga - ga.mean(), gb - gb.mean()
    den = np.sqrt((ga ** 2).sum() * (gb ** 2).sum())
    return float((ga * gb).sum() / den) if den > 1e-9 else 1.0


def scene_similarity(frame: np.ndarray, reference: np.ndarray) -> float:
    h, w, _ = frame.shape
    top_f, top_r = frame[: int(h * 0.18)], reference[: int(h * 0.18)]
    color = hist_similarity(border_region(frame), border_region(reference))
    struct = max(0.0, structure_similarity(top_f, top_r))
    return 0.6 * color + 0.4 * struct


def dhash(frame: np.ndarray, size: int = 17) -> np.ndarray:
    """Hash perceptual da região central (onde está a modelo), 16×16 bits.

    Numa live com câmera fixa o cenário é sempre igual; o que denuncia repetição é
    a mesma pose/movimento reaparecer, por isso o hash olha o centro do quadro.
    """
    h0, w0, _ = frame.shape
    frame = frame[int(h0 * 0.15): int(h0 * 0.9), int(w0 * 0.2): int(w0 * 0.8)]
    g = frame.mean(axis=-1)
    h, w = g.shape
    ys = np.linspace(0, h - 1, size - 1).astype(int)
    xs = np.linspace(0, w - 1, size).astype(int)
    small = g[np.ix_(ys, xs)]
    return (small[:, 1:] > small[:, :-1]).flatten()


def luma(frame: np.ndarray) -> float:
    return float((frame @ np.array([0.2126, 0.7152, 0.0722])).mean())


# ---------------------------------------------------------------- inspetor
class QualityInspector:
    def __init__(self, project: Project, profile: RenderProfile,
                 identity_checker: IdentityChecker | None = None):
        self.project = project
        self.profile = profile
        self.identity = identity_checker
        bg = project.background
        self.bg_frame = read_frame(bg.path, min(1.0, bg.duration / 2), SIZE) if bg else None
        self._ref_colors: dict[str, np.ndarray] = {}
        for prod in project.products:
            if prod.reference_image:
                self._ref_colors[prod.id] = center_color(read_frame(prod.reference_image, 0, SIZE))

    def inspect(self, plan: LivePlan, final_video: Path | None = None) -> QAReport:
        p = self.profile
        issues: list[QAIssue] = []
        run = ["coerencia_roteiro_visual", "sincronia", "estabilidade_temporal", "cortes", "repeticao"]
        unavailable = []
        if self.bg_frame is not None:
            run.append("consistencia_cenario")
        else:
            unavailable.append("consistencia_cenario (envie um plano do cenário vazio: kind='background')")
        if self._ref_colors:
            run.append("fidelidade_cor_produto")
        else:
            unavailable.append("fidelidade_cor_produto (defina reference_image do produto)")
        if self.identity is None:
            unavailable.append("identidade_facial (plugar IdentityChecker, ex.: InsightFace)")
            unavailable.append("maos_e_deformacoes (requer detector de pose/mãos)")
        else:
            run.append("identidade_facial")

        hashes: list[tuple[Segment, list[np.ndarray]]] = []
        prev_last: np.ndarray | None = None
        prev_seg: Segment | None = None

        for seg in plan.segments:
            if not seg.rendered_path or not Path(seg.rendered_path).exists():
                issues.append(QAIssue(seg.id, "render", "fail", "Segmento não renderizado."))
                prev_last = None
                continue
            path = Path(seg.rendered_path)
            beat_product = next((b.product_id for b in plan.beats if b.index == seg.beat_index), None)

            # Coerência roteiro ↔ visual e falhas de motor
            if seg.source == SegmentSource.MISSING:
                issues.append(QAIssue(seg.id, "coherence", "fail",
                                      "A fala descreve algo que o visual não mostra: " + "; ".join(seg.notes)))
            if seg.status == "failed_engine":
                issues.append(QAIssue(seg.id, "engine", "fail", "; ".join(seg.notes)))

            # Sincronia: duração renderizada == planejada
            real = probe(path).duration
            if abs(real - seg.duration) > p.qa_sync_tolerance:
                issues.append(QAIssue(seg.id, "sync", "fail",
                                      f"Duração {real:.2f}s ≠ planejada {seg.duration:.2f}s", real - seg.duration))
            for n in seg.notes:
                if n.startswith("short_generation:"):
                    issues.append(QAIssue(seg.id, "sync", "fail",
                                          f"Vídeo gerado mais curto ({n.split(':')[1]}s) que a fala; "
                                          "o final ficou congelado. Regenerar com duração maior."))

            n = 6 if seg.duration >= 3 else 3
            frames = [read_frame(path, seg.duration * (i + 0.5) / n, SIZE) for i in range(n)]
            first = read_frame(path, 0.02, SIZE)
            last = read_frame(path, max(0.0, seg.duration - 0.1), SIZE)

            # Cenário (planos de detalhe não mostram o cenário)
            is_detail = seg.source == SegmentSource.STILL_DETAIL or "tecido" in seg.topics
            if self.bg_frame is not None and not is_detail:
                sim = float(np.median([scene_similarity(f, self.bg_frame) for f in frames]))
                if sim < p.qa_scene_min_similarity:
                    sev = "fail" if seg.source in (SegmentSource.GENERATE_MOTION, SegmentSource.TALKING) else "warning"
                    issues.append(QAIssue(seg.id, "scene", sev,
                                          f"Cenário difere da referência (similaridade {sim:.2f})", sim))

            # Produto: cor fiel à referência e estável dentro do segmento
            ref = self._ref_colors.get(beat_product or "") if beat_product else (
                next(iter(self._ref_colors.values())) if len(self._ref_colors) == 1 else None)
            if ref is not None:
                colors = [center_color(f) for f in frames]
                de = float(np.median([delta_e(c, ref) for c in colors]))
                if de > p.qa_product_max_delta_e:
                    sev = "fail" if seg.source in (SegmentSource.GENERATE_MOTION, SegmentSource.TALKING) else "warning"
                    issues.append(QAIssue(seg.id, "product", sev,
                                          f"Cor da peça difere da referência (ΔE {de:.1f})", de))
                drift = max(delta_e(colors[0], c) for c in colors)
                if drift > p.qa_product_max_delta_e and seg.source != SegmentSource.STILL_DETAIL:
                    issues.append(QAIssue(seg.id, "product", "fail",
                                          f"Cor/textura da peça muda dentro do segmento (ΔE {drift:.1f})", drift))

            # Estabilidade temporal (cintilação, deformações súbitas)
            diffs = [float(np.abs(a - b).mean()) for a, b in zip(frames, frames[1:])]
            if len(diffs) >= 3:
                med = float(np.median(diffs))
                spike = max(diffs)
                if spike > 0.12 and spike > 3 * max(med, 0.01):
                    issues.append(QAIssue(seg.id, "distortion", "warning",
                                          f"Variação súbita dentro do segmento ({spike:.2f}); revisar.", spike))

            # Identidade (se houver verificador plugado)
            if self.identity and seg.reference_image:
                sims = [s for s in (self.identity.similarity(Path(seg.reference_image), f) for f in frames) if s is not None]
                if sims and min(sims) < p.qa_identity_min_similarity:
                    issues.append(QAIssue(seg.id, "identity", "fail",
                                          f"Rosto difere da referência ({min(sims):.2f})", min(sims)))

            # Corte com o segmento anterior
            is_still = seg.source == SegmentSource.STILL_DETAIL
            if prev_last is not None and not is_still and prev_seg.source != SegmentSource.STILL_DETAIL:
                jump = abs(luma(first) - luma(prev_last))
                if jump > p.qa_cut_max_luma_jump:
                    issues.append(QAIssue(seg.id, "cut", "warning",
                                          f"Corte brusco de exposição após {prev_seg.id} (Δluma {jump:.2f})", jump))

            # Repetição perceptível
            hs = [dhash(f) for f in frames[:: max(1, n // 3)]]
            for other, ohs in hashes:
                if seg.start - other.start > p.qa_repetition_window:
                    continue
                dist = np.mean([np.count_nonzero(a != b) for a, b in zip(hs, ohs)])
                overlap = (min(other.asset_in + other.duration, seg.asset_in + seg.duration)
                           - max(other.asset_in, seg.asset_in))
                same_window = (other.asset_id == seg.asset_id and seg.asset_id is not None
                               and seg.source == SegmentSource.ORIGINAL
                               and overlap > 0.5 * min(other.duration, seg.duration))
                if dist <= 12 and same_window:
                    issues.append(QAIssue(seg.id, "repetition", "fail",
                                          f"Mesmo trecho de {other.id} a {seg.start - other.start:.0f}s de distância"))
                    break
                if dist <= 6 and SegmentSource.STILL_DETAIL not in (other.source, seg.source):
                    issues.append(QAIssue(seg.id, "repetition", "warning",
                                          f"Muito parecido com {other.id} ({seg.start - other.start:.0f}s antes)"))
                    break
            hashes.append((seg, hs))
            prev_last, prev_seg = last, seg

        if final_video:
            issues.extend(self._audio_checks(final_video, plan))
            run.append("audio")

        failed = any(i.severity == "fail" for i in issues)
        return QAReport(passed=not failed, issues=issues, checks_run=run, checks_unavailable=unavailable)

    def _audio_checks(self, video: Path, plan: LivePlan) -> list[QAIssue]:
        p = self.profile
        out: list[QAIssue] = []
        info = probe(video)
        if not info.has_audio:
            return [QAIssue(None, "audio", "fail", "Vídeo final sem áudio.")]
        if abs(info.duration - plan.total_duration) > 0.5:
            out.append(QAIssue(None, "sync", "fail",
                               f"Duração final {info.duration:.1f}s ≠ plano {plan.total_duration:.1f}s"))
        st = audio_stats(video)
        if st["lufs"] is not None and abs(st["lufs"] - p.target_lufs) > 2.0:
            out.append(QAIssue(None, "audio", "warning",
                               f"Loudness {st['lufs']:.1f} LUFS (alvo {p.target_lufs})", st["lufs"]))
        if st["true_peak"] is not None and st["true_peak"] > -1.0:
            out.append(QAIssue(None, "audio", "warning", f"Pico {st['true_peak']:.1f} dBFS (risco de clipping)"))
        for s, e in st["silences"]:
            if e - s > p.max_silence:
                out.append(QAIssue(None, "audio", "warning",
                                   f"Silêncio absoluto de {e - s:.1f}s em {s:.1f}s (ambiente ausente?)"))
        return out

