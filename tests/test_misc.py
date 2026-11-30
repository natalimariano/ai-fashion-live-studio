from fashionlive.engines.elevenlabs import prepare_text_ptbr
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
