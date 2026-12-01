from fashionlive.script.ptbr import prepare_text_ptbr
from fashionlive.profiles import DEFAULT_PROFILE, get_profile


def test_default_profile_is_realismo_prioritario():
    assert DEFAULT_PROFILE.name == "realismo_prioritario"
    assert get_profile().name == "realismo_prioritario"
    assert DEFAULT_PROFILE.allowed_transitions == ("cut",)
    assert not DEFAULT_PROFILE.allow_pingpong and not DEFAULT_PROFILE.allow_mirror
    assert not DEFAULT_PROFILE.allow_invented_views


def test_landscape_swaps_dimensions():
    p = get_profile(landscape=True)
    assert (p.width, p.height) == (1920, 1080)


def test_ptbr_text_normalization():
    t = prepare_text_ptbr("Do P ao GG por R$ 189,90 em 3x.")
    assert "189 reais e 90 centavos" in t and "3 vezes" in t and "gê gê" in t


def test_free_config_uses_no_paid_engine(example, tmp_path):
    from pathlib import Path

    from fashionlive.pipeline import Studio

    proj_dir = Path(example).parent
    narr = proj_dir / "narracao"
    narr.mkdir()
    import subprocess
    for i in range(20):  # narração "gravada" sintética
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=f=220:d=2",
                        str(narr / f"{i:03d}.wav")], check=True)
    cfg = Path(__file__).resolve().parents[1] / "config.gratuito.toml"
    st = Studio.open(example, config=cfg, profile="rascunho", workdir=tmp_path / "out")
    assert st.engines.describe() == {"tts": "local-file", "video": "—", "talking": "—",
                                     "lipsync": "—", "ambience": "local-room-tone"}
    assert not st.engines.warnings
    plan, audio = st.plan()
    assert all(abs(d - 2.0) < 0.1 for d in [__import__("fashionlive.media", fromlist=["probe"]).probe(p).duration
                                             for p in audio.values()])


def test_piper_reports_missing_voice_clearly():
    import pytest

    from fashionlive.engines.base import EngineUnavailable, create
    with pytest.raises(EngineUnavailable, match="download_voices|piper-tts"):
        create("piper", model="nao_existe.onnx")
