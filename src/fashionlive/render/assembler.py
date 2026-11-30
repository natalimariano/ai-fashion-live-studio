"""Montagem final com ffmpeg: segmentos, câmera virtual, áudio e metadados.

Transições: só cortes secos — é o que uma live real faz ao trocar de plano.
Nada de wipes, flashes ou zooms de transição.
"""

from __future__ import annotations

import shutil
import zlib
from dataclasses import dataclass
from pathlib import Path

from ..camera import zoompan_filter
from ..engines import EngineSet, VideoRequest
from ..media import probe, run
from ..models import LivePlan, Segment, SegmentSource
from ..profiles import RenderProfile
from ..project import Project


@dataclass
class RenderResult:
    video: Path
    narration: Path
    segments_dir: Path
    failed_segments: list[str]


class Assembler:
    def __init__(self, project: Project, profile: RenderProfile, engines: EngineSet, workdir: Path):
        self.project = project
        self.profile = profile
        self.engines = engines
        self.work = Path(workdir)
        self.seg_dir = self.work / "segments"
        self.tmp = self.work / "tmp"
        self.seg_dir.mkdir(parents=True, exist_ok=True)
        self.tmp.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------- áudio
    def build_narration(self, plan: LivePlan, beat_audio: dict[int, Path]) -> Path:
        """Coloca cada fala exatamente no início do seu primeiro segmento."""
        parts: list[Path] = []
        for beat in plan.beats:
            segs = [s for s in plan.segments if s.beat_index == beat.index]
            if not segs:
                continue
            span = sum(s.duration for s in segs)
            out = self.tmp / f"beat_{beat.index:03d}.wav"
            src = beat_audio.get(beat.index)
            if src is None:
                run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
                     "-t", f"{span:.3f}", "-c:a", "pcm_s16le", str(out)])
            else:
                run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af",
                     f"aresample=48000,apad,atrim=0:{span:.3f}", "-ac", "1", "-c:a", "pcm_s16le", str(out)])
            parts.append(out)
        narration = self.work / "narracao.wav"
        self._concat_audio(parts, narration)
        return narration

    def slice_audio(self, narration: Path, seg: Segment) -> Path:
        out = self.tmp / f"{seg.id}_fala.wav"
        run(["ffmpeg", "-y", "-v", "error", "-ss", f"{seg.start:.3f}", "-t", f"{seg.duration:.3f}",
             "-i", str(narration), "-c:a", "pcm_s16le", str(out)])
        return out

    # ------------------------------------------------------------- vídeo
    def render_segment(self, plan: LivePlan, seg: Segment, narration: Path) -> Path:
        out = self.seg_dir / f"{seg.id}.mp4"
        try:
            src = self._produce_source(seg, narration)
            self._finish(src, seg, out)
            seg.status = "rendered"
        except Exception as e:  # motor remoto falhou: não derrubar a live inteira
            seg.status = "failed_engine"
            seg.notes.append(f"Falha na renderização: {e}")
            self._placeholder(seg, out)
        seg.rendered_path = str(out)
        return out

    def _produce_source(self, seg: Segment, narration: Path) -> tuple[Path, float, bool]:
        """Retorna (arquivo de origem, ponto de entrada, é imagem)."""
        asset = self.project.asset(seg.asset_id) if seg.asset_id else None
        bg = self.project.background

        if seg.source == SegmentSource.TALKING:
            audio = self.slice_audio(narration, seg)
            res = self.engines.talking.animate(Path(seg.reference_image), audio,
                                               self.tmp / f"{seg.id}_talk.mp4", prompt=seg.generation_prompt)
            seg.notes.append(f"Gerado por {res.engine}")
            return res.path, 0.0, False

        if seg.source == SegmentSource.GENERATE_MOTION:
            req = VideoRequest(
                reference_image=Path(seg.reference_image), prompt=seg.generation_prompt,
                duration=seg.duration, scene_reference=Path(bg.path) if bg else None,
                aspect_ratio="9:16" if self.profile.height > self.profile.width else "16:9",
            )
            res = self.engines.video.generate(req, self.tmp / f"{seg.id}_gen.mp4")
            seg.notes.append(f"Gerado por {res.engine}")
            if res.duration + 0.05 < seg.duration:
                # A duração do segmento é fixa (a fala já está posicionada); o QA sinaliza.
                seg.notes.append(f"short_generation:{res.duration:.2f}")
            path = res.path
            if seg.needs_lipsync and self.engines.lipsync:
                path = self.engines.lipsync.sync(path, self.slice_audio(narration, seg),
                                                 self.tmp / f"{seg.id}_ls.mp4").path
            return path, 0.0, False

        if asset is None:
            if seg.source == SegmentSource.MISSING and bg is not None:
                # Plano neutro do cenário; o segmento continua reprovado no QA até haver material.
                return Path(bg.path), 0.0, not bg.is_motion
            raise RuntimeError("Segmento sem recurso visual")

        is_image = not asset.is_motion
        if seg.needs_lipsync and self.engines.lipsync and not is_image:
            cut = self.tmp / f"{seg.id}_cut.mp4"
            run(["ffmpeg", "-y", "-v", "error", "-ss", f"{seg.asset_in:.3f}", "-t", f"{seg.duration:.3f}",
                 "-i", asset.path, "-an", "-c:v", "libx264", "-crf", "16", "-preset", "fast", str(cut)])
            res = self.engines.lipsync.sync(cut, self.slice_audio(narration, seg), self.tmp / f"{seg.id}_ls.mp4")
            seg.notes.append(f"Lip sync por {res.engine}")
            return res.path, 0.0, False
        return Path(asset.path), seg.asset_in, is_image

    def _finish(self, src: tuple[Path, float, bool], seg: Segment, out: Path) -> None:
        path, t_in, is_image = src
        p = self.profile
        vf = zoompan_filter(seg.camera, seg.duration, p, seed=zlib.crc32(seg.id.encode()) & 0xFFFF)
        vf += ",setsar=1"
        if p.grain > 0:
            vf += f",noise=alls={p.grain:g}:allf=t"
        if p.color_filter:
            vf += f",{p.color_filter}"
        vf += ",format=yuv420p"
        inp = (["-loop", "1", "-framerate", str(p.fps), "-t", f"{seg.duration:.3f}", "-i", str(path)]
               if is_image else ["-ss", f"{t_in:.3f}", "-t", f"{seg.duration:.3f}", "-i", str(path)])
        run(["ffmpeg", "-y", "-v", "error", *inp, "-vf", vf + f",tpad=stop_mode=clone:stop_duration={seg.duration:.3f}",
             "-t", f"{seg.duration:.3f}", "-an", "-r", str(p.fps), "-c:v", "libx264", "-preset", "medium",
             "-crf", str(p.crf), "-g", str(p.fps * 2), str(out)])

    def _placeholder(self, seg: Segment, out: Path) -> None:
        p = self.profile
        bg = self.project.background
        if bg:
            self._finish((Path(bg.path), 0.0, not bg.is_motion), seg, out)
        else:
            run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                 f"color=c=0x202020:s={p.width}x{p.height}:r={p.fps}", "-t", f"{seg.duration:.3f}",
                 "-c:v", "libx264", "-crf", str(p.crf), "-pix_fmt", "yuv420p", str(out)])

    # ------------------------------------------------------------- final
    def assemble(self, plan: LivePlan, narration: Path, out: Path) -> Path:
        p = self.profile
        listing = self.tmp / "concat.txt"
        listing.write_text("".join(f"file '{Path(s.rendered_path).resolve()}'\n" for s in plan.segments))
        video_only = self.tmp / "video_only.mp4"
        run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(listing),
             "-c", "copy", str(video_only)])

        total = plan.total_duration
        amb = self.engines.ambience.ambience(total, self.tmp / "ambiente.wav")
        # Fala + ambiente discreto; ambiente cede levemente quando há fala (sidechain).
        af = (
            "[0:a]aresample=48000,aformat=channel_layouts=stereo,asplit=2[voz][sc];"
            "[1:a]aresample=48000,aformat=channel_layouts=stereo[amb];"
            "[amb][sc]sidechaincompress=threshold=0.02:ratio=3:attack=50:release=600[ambd];"
            f"[voz][ambd]amix=inputs=2:duration=first:normalize=0,"
            f"loudnorm=I={p.target_lufs}:TP=-1.5:LRA=11[a]"
        )
        out.parent.mkdir(parents=True, exist_ok=True)
        run(["ffmpeg", "-y", "-v", "error", "-i", str(narration), "-i", str(amb.path), "-i", str(video_only),
             "-filter_complex", af, "-map", "2:v", "-map", "[a]", "-c:v", "copy",
             "-c:a", "aac", "-b:a", p.audio_bitrate, "-ar", "48000", "-shortest",
             "-metadata", f"comment={plan.ai_disclosure}",
             "-metadata", f"description={plan.ai_disclosure}",
             "-metadata", f"title={plan.title}",
             "-movflags", "+faststart", str(out)])
        return out

    def _concat_audio(self, parts: list[Path], out: Path) -> None:
        listing = self.tmp / "audio_concat.txt"
        listing.write_text("".join(f"file '{p.resolve()}'\n" for p in parts))
        run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(listing),
             "-c:a", "pcm_s16le", str(out)])

    def cleanup(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)


def check_duration(path: Path) -> float:
    return probe(path).duration
