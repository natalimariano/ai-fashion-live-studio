"""Linha de comando: `fashionlive <comando> projeto.toml [opções]`."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from .engines.base import available
from .models import LivePlan
from .pipeline import InsufficientMaterial, Studio


def _studio(a) -> Studio:
    return Studio.open(a.manifest, config=a.config, profile=a.profile, workdir=a.out)


def cmd_analyze(a) -> int:
    st = _studio(a)
    r = st.analyze()
    print(f"Perfil: {st.profile.name}  ({st.profile.width}x{st.profile.height} @ {st.profile.fps} fps)")
    print(f"Motores: {st.engines.describe()}")
    for w in st.engines.warnings:
        print(f"  ! {w}")
    print(f"Vídeo original: {r.video_seconds:.1f} s | vistas: {sorted(v.value for v in r.views)}")
    print(f"Detalhes: {'sim' if r.has_detail else 'não'} | cenário de referência: "
          f"{'sim' if r.has_background else 'não'} | rosto em vídeo: {'sim' if r.has_face_video else 'não'}")
    print(f"Cobertura sem repetição perceptível: ~{r.max_unique_seconds/60:.1f} min "
          f"de {st.project.target_duration/60:.0f} min")
    print(f"Estratégia: {r.strategy.value}")
    for w in r.warnings:
        print(f"  ! {w}")
    if r.recommendations:
        print("Recomendações:")
        for rec in r.recommendations:
            print(f"  - {rec}")
    return 0


def _print_plan(plan: LivePlan) -> None:
    c = Counter(s.source.value for s in plan.segments)
    print(f"Plano: {len(plan.segments)} segmentos, {plan.total_duration/60:.1f} min "
          f"({plan.strategy}) — origens: {dict(c)}")
    for w in plan.warnings:
        print(f"  ! {w}")
    if plan.recommendations:
        print("Recomendações:")
        for r in plan.recommendations:
            print(f"  - {r}")


def cmd_plan(a) -> int:
    st = _studio(a)
    try:
        plan, _ = st.plan(force=a.force, seed=a.seed)
    except InsufficientMaterial as e:
        print(e, file=sys.stderr)
        return 2
    _print_plan(plan)
    print(f"Plano salvo em {st.workdir / 'plano.json'}")
    return 0


def _print_qa(report) -> None:
    print(f"QA: {'APROVADO' if report.passed else 'REPROVADO'} — verificações: {', '.join(report.checks_run)}")
    for u in report.checks_unavailable:
        print(f"  (não disponível) {u}")
    by = Counter((i.kind, i.severity) for i in report.issues)
    for (kind, sev), n in sorted(by.items()):
        print(f"  {sev:7s} {kind:12s} × {n}")
    if report.segments_to_regenerate:
        print("Segmentos para regenerar: " + ", ".join(report.segments_to_regenerate))


def cmd_render(a) -> int:
    st = _studio(a)
    try:
        plan, audio = st.plan(force=a.force, seed=a.seed)
    except InsufficientMaterial as e:
        print(e, file=sys.stderr)
        return 2
    _print_plan(plan)

    def progress(i, n, seg):
        print(f"\r  renderizando {i}/{n} ({seg.source.value:10s})", end="", flush=True)

    final, report = st.render(plan, audio, progress=progress)
    print(f"\nVídeo: {final}")
    _print_qa(report)
    print(f"Relatório: {st.workdir / 'qa.json'}")
    return 0 if report.passed else 1


def cmd_regenerate(a) -> int:
    st = _studio(a)
    plan = LivePlan.load(st.workdir / "plano.json")
    ids = a.segments.split(",") if a.segments else json.loads(
        (st.workdir / "qa.json").read_text(encoding="utf-8"))["segments_to_regenerate"]
    if not ids:
        print("Nenhum segmento para regenerar.")
        return 0
    final, report = st.regenerate(plan, ids, attempt=a.attempt)
    print(f"Regenerados: {', '.join(ids)}\nVídeo: {final}")
    _print_qa(report)
    return 0 if report.passed else 1


def cmd_engines(a) -> int:
    print("Motores registrados: " + ", ".join(available()))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="fashionlive", description="AI Fashion Live Studio")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("manifest", help="projeto.toml")
        p.add_argument("--config", help="configuração de motores (TOML)")
        p.add_argument("--profile", help="perfil de renderização (padrão: realismo_prioritario)")
        p.add_argument("--out", help="pasta de saída (padrão: <projeto>/saida)")

    for name, fn in (("analyze", cmd_analyze), ("plan", cmd_plan), ("render", cmd_render),
                     ("regenerate", cmd_regenerate)):
        p = sub.add_parser(name)
        common(p)
        p.set_defaults(fn=fn)
        if name in ("plan", "render"):
            p.add_argument("--force", action="store_true", help="prosseguir mesmo com material insuficiente")
            p.add_argument("--seed", type=int, default=7)
        if name == "regenerate":
            p.add_argument("--segments", help="ids separados por vírgula (padrão: os reprovados no QA)")
            p.add_argument("--attempt", type=int, default=1)
    p = sub.add_parser("engines")
    p.set_defaults(fn=cmd_engines)

    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
