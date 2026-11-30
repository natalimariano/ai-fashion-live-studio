from fashionlive.models import View
from fashionlive.profiles import REALISMO_PRIORITARIO
from fashionlive.project import load_project
from fashionlive.strategy import Strategy, assess


def test_short_video_without_engines_is_not_looped_silently(short_example):
    proj = load_project(short_example)
    proj.target_duration = 3600
    r = assess(proj, REALISMO_PRIORITARIO, generative_available=False)
    assert r.strategy == Strategy.SOURCE_WITH_CAMERA
    assert any("repetição" in w for w in r.warnings)
    assert any("grave pelo menos" in rec for rec in r.recommendations)


def test_short_video_with_generative_engine_goes_hybrid(short_example):
    proj = load_project(short_example)
    proj.target_duration = 3600
    r = assess(proj, REALISMO_PRIORITARIO, generative_available=True)
    assert r.strategy == Strategy.HYBRID_GENERATIVE


def test_missing_front_is_insufficient(short_example):
    proj = load_project(short_example)
    for a in proj.assets:
        if a.view == View.FRONT:
            a.view = View.DETAIL
    r = assess(proj, REALISMO_PRIORITARIO, generative_available=True)
    assert r.strategy == Strategy.INSUFFICIENT
    assert any("FRENTE" in rec for rec in r.recommendations)


def test_back_view_is_requested_not_invented(example):
    r = assess(load_project(example), REALISMO_PRIORITARIO, generative_available=True)
    assert any("COSTAS" in rec for rec in r.recommendations)
