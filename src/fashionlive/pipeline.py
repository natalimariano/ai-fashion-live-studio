"""Orquestração: análise → voz → plano → renderização → QA → regeneração."""

from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass
from pathlib import Path

from .engines import EngineSet, build_engines
from .media import require_ffmpeg
from .models import LivePlan, QAReport, SegmentSource
from .planner import TimelinePlanner
from .profiles import RenderProfile, get_profile
from .project import Project, load_project
from .qa.inspector import QualityInspector
from .render.assembler import Assembler
from .script.binding import split_script
from .strategy import MaterialAssessment, Strategy, assess


class InsufficientMaterial(RuntimeError):
    def __init__(self, assessment: MaterialAssessment):
        self.assessment = assessment
        super().__init__("Material insuficiente para uma live realista:\n- " +
                         "\n- ".join(assessment.recommendations))


@dataclass
class Studio:
    project: Project
    profile: RenderProfile
    engines: EngineSet
    workdir: Path

    @classmethod
    def open(cls, manifest: str | Path, config: str | Path | None = None,
             profile: str | None = None, workdir: str | Path | None = None) -> "Studio":
        require_ffmpeg()
        cfg = tomllib.loads(Path(config).read_text(encoding="utf-8")) if config else {}
        project = load_project(manifest)
        prof = get_profile(profile or cfg.get("profile"), landscape=project.landscape)
        engines = build_engines(_resolve_paths(cfg.get("engines"), project.root))
        work = Path(workdir) if workdir else project.root / "saida"
        work.mkdir(parents=True, exist_ok=True)
        return cls(project, prof, engines, work)

    # ------------------------------------------------------------------
    def analyze(self) -> MaterialAssessment:
        return assess(self.project, self.profile, generative_available=self.engines.generative_available)

    def plan(self, *, force: bool = False, seed: int = 7) -> tuple[LivePlan, dict[int, Path]]:
        assessment = self.analyze()
        if assessment.strategy == Strategy.INSUFFICIENT and not force:
            raise InsufficientMaterial(assessment)

        default_product = self.project.products[0].id if len(self.project.products) == 1 else None
        beats = split_script(self.project.script_text, default_product)
        if not beats:
            raise ValueError("Roteiro vazio.")

        audio_dir = self.workdir / "voz"
        audio_dir.mkdir(exist_ok=True)
        audio: dict[int, Path] = {}
        durations: dict[int, float] = {}
        for b in beats:
            out = audio_dir / f"{b.index:03d}.wav"
            kwargs = {"voice": self.project.voice}
            if getattr(self.engines.tts, "name", "") == "local-file":
                kwargs["index"] = b.index
            res = self.engines.tts.synthesize(b.text, out, **kwargs)
            audio[b.index] = res.path
            durations[b.index] = res.duration

        planner = TimelinePlanner(self.project, self.profile, self.engines, assessment, seed=seed)
        plan = planner.plan(beats, durations)
        plan.save(self.workdir / "plano.json")
        (self.workdir / "voz" / "index.json").write_text(
            json.dumps({str(k): str(v) for k, v in audio.items()}), encoding="utf-8")
        return plan, audio

    def render(self, plan: LivePlan, audio: dict[int, Path], out_name: str = "live.mp4",
               progress=None) -> tuple[Path, QAReport]:
        asm = Assembler(self.project, self.profile, self.engines, self.workdir)
        narration = asm.build_narration(plan, audio)
        for i, seg in enumerate(plan.segments):
            asm.render_segment(plan, seg, narration)
            if progress:
                progress(i + 1, len(plan.segments), seg)
        final = asm.assemble(plan, narration, self.workdir / out_name)
        report = self.inspect(plan, final)
        plan.save(self.workdir / "plano.json")
        return final, report

    def inspect(self, plan: LivePlan, final: Path | None) -> QAReport:
        report = QualityInspector(self.project, self.profile).inspect(plan, final)
        for seg in plan.segments:
            if seg.id in report.segments_to_regenerate:
                seg.status = "failed_qa"
            elif seg.status == "rendered":
                seg.status = "approved"
        (self.workdir / "qa.json").write_text(report.to_json(), encoding="utf-8")
        return report

    def regenerate(self, plan: LivePlan, segment_ids: list[str], out_name: str = "live.mp4",
                   attempt: int = 1) -> tuple[Path, QAReport]:
        """Re-renderiza apenas os segmentos indicados e remonta a live."""
        audio_index = json.loads((self.workdir / "voz" / "index.json").read_text(encoding="utf-8"))
        audio = {int(k): Path(v) for k, v in audio_index.items()}
        asm = Assembler(self.project, self.profile, self.engines, self.workdir)
        narration = self.workdir / "narracao.wav"
        if not narration.exists():
            narration = asm.build_narration(plan, audio)
        import random

        from .camera import choose_move
        rng = random.Random(1000 + attempt)
        for seg in plan.segments:
            if seg.id not in segment_ids:
                continue
            seg.notes = [n for n in seg.notes if not n.startswith(("short_generation", "Falha"))]
            seg.camera = choose_move(rng, self.profile, seg.source, seg.duration, None)
            if seg.source in (SegmentSource.GENERATE_MOTION, SegmentSource.TALKING):
                seg.notes.append(f"regeneração #{attempt}")
            asm.render_segment(plan, seg, narration)
        final = asm.assemble(plan, narration, self.workdir / out_name)
        report = self.inspect(plan, final)
        plan.save(self.workdir / "plano.json")
        return final, report


PATH_OPTIONS = ("folder", "model", "recording")


def _resolve_paths(engines_cfg: dict | None, root: Path) -> dict | None:
    """Caminhos relativos na configuração (narração, voz, ambiente) partem da pasta do projeto."""
    if not engines_cfg:
        return engines_cfg
    out = {}
    for role, spec in engines_cfg.items():
        spec = dict(spec)
        for key in PATH_OPTIONS:
            if isinstance(spec.get(key), str) and spec[key] and not Path(spec[key]).expanduser().is_absolute():
                spec[key] = str(root / spec[key])
        out[role] = spec
    return out
