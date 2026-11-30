import json

from conftest import FakeLipSync, FakeTalking, FakeVideo
from fashionlive.media import probe
from fashionlive.models import LivePlan, SegmentSource
from fashionlive.pipeline import Studio


def test_end_to_end_local(example, tmp_path):
    st = Studio.open(example, profile="rascunho", workdir=tmp_path / "out")
    plan, audio = st.plan()
    final, report = st.render(plan, audio)
    info = probe(final)
    assert info.has_audio and info.has_video
    assert abs(info.duration - plan.total_duration) < 0.5
    assert (info.width, info.height) == (540, 960)
    qa = json.loads((tmp_path / "out" / "qa.json").read_text())
    assert "consistencia_cenario" in qa["checks_run"]
    assert any("identidade_facial" in c for c in qa["checks_unavailable"])
    # segmentos sem material real compatível são reprovados, não escondidos
    missing = [s.id for s in plan.segments if s.source == SegmentSource.MISSING]
    assert set(missing) <= set(report.segments_to_regenerate)


def test_disclosure_metadata(example, tmp_path):
    import subprocess
    st = Studio.open(example, profile="rascunho", workdir=tmp_path / "out")
    plan, audio = st.plan()
    final, _ = st.render(plan, audio)
    tags = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags", "-of", "json", str(final)],
                          capture_output=True, text=True).stdout
    assert "inteligência artificial" in json.loads(tags)["format"]["tags"]["comment"]


def test_hybrid_render_and_regenerate(short_example, fake_config, tmp_path):
    FakeVideo.calls.clear(); FakeTalking.calls.clear(); FakeLipSync.calls.clear()
    st = Studio.open(short_example, config=fake_config, workdir=tmp_path / "out")
    plan, audio = st.plan()
    final, report = st.render(plan, audio)
    assert FakeTalking.calls and FakeVideo.calls
    assert abs(probe(final).duration - plan.total_duration) < 0.5

    target = plan.segments[1].id
    saved = LivePlan.load(tmp_path / "out" / "plano.json")
    before = len(FakeVideo.calls) + len(FakeTalking.calls)
    final2, _ = st.regenerate(saved, [target], attempt=2)
    after = len(FakeVideo.calls) + len(FakeTalking.calls)
    regenerated = next(s for s in saved.segments if s.id == target)
    if regenerated.source in (SegmentSource.GENERATE_MOTION, SegmentSource.TALKING):
        assert after == before + 1  # só o segmento pedido voltou ao motor
    assert abs(probe(final2).duration - saved.total_duration) < 0.5
