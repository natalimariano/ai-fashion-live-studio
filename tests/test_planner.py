from fashionlive.engines import build_engines
from fashionlive.models import ScriptBeat, SegmentSource
from fashionlive.planner import TimelinePlanner
from fashionlive.profiles import get_profile
from fashionlive.project import load_project
from fashionlive.script.binding import detect_topics, split_script
from fashionlive.strategy import assess


def _plan(manifest, engines_cfg=None, script=None):
    proj = load_project(manifest)
    prof = get_profile("rascunho")
    eng = build_engines(engines_cfg)
    a = assess(proj, prof, generative_available=eng.generative_available)
    beats = split_script(script or proj.script_text, "vestido-azul")
    return TimelinePlanner(proj, prof, eng, a).plan(beats), proj, prof


def test_no_source_window_reused_within_gap(example):
    plan, _, prof = _plan(example)
    used = [s for s in plan.segments if s.source == SegmentSource.ORIGINAL]
    for i, a in enumerate(used):
        for b in used[i + 1:]:
            if a.asset_id == b.asset_id and b.start - a.start < prof.min_reuse_gap:
                overlap = min(a.asset_in + a.duration, b.asset_in + b.duration) - max(a.asset_in, b.asset_in)
                assert overlap <= 0.01, (a.id, b.id)


def test_timeline_is_contiguous_and_covers_speech(example):
    plan, _, _ = _plan(example)
    t = 0.0
    for s in plan.segments:
        assert abs(s.start - t) < 0.01
        t += s.duration
    for b in plan.beats:
        span = sum(s.duration for s in plan.segments if s.beat_index == b.index)
        assert span >= b.est_duration


def test_camera_respects_profile_limits(example):
    plan, _, prof = _plan(example)
    for s in plan.segments:
        c = s.camera
        assert max(c.zoom_from, c.zoom_to) <= 1 + prof.max_zoom + 1e-6
        assert abs(c.drift_x) <= prof.max_drift + 1e-6 and abs(c.drift_y) <= prof.max_drift + 1e-6
    holds = sum(1 for s in plan.segments if s.camera.kind == "hold")
    assert holds >= 1  # parte dos planos fica parada, como câmera de estúdio


def test_back_mention_without_material_is_flagged_not_invented(example, fake_config):
    import tomllib
    cfg = tomllib.loads(fake_config.read_text())["engines"]
    plan, _, _ = _plan(example, cfg, script="Agora olhem as costas desse vestido, o decote nas costas é lindo.")
    seg = plan.segments[0]
    assert "costas" in seg.topics
    assert seg.source == SegmentSource.MISSING      # nem geração: não há foto de costas
    assert any("costas" in r.lower() or "back" in r for r in plan.recommendations)


def test_hybrid_uses_generation_and_talking(short_example, fake_config):
    import tomllib
    cfg = tomllib.loads(fake_config.read_text())["engines"]
    plan, _, _ = _plan(short_example, cfg)
    sources = {s.source for s in plan.segments}
    assert SegmentSource.TALKING in sources
    gen = [s for s in plan.segments if s.source == SegmentSource.GENERATE_MOTION]
    assert gen and all(s.reference_image and "same outfit" in s.generation_prompt for s in gen)
    assert all(s.duration <= 10.0 + 1e-6 for s in gen)


def test_detail_topics_prefer_detail_asset(example):
    plan, _, _ = _plan(example, script="Sintam o tecido, uma viscose com toque macio.")
    assert plan.segments[0].asset_id == "tecido"
