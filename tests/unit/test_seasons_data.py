from honkbal.config.seasons import RAW_SEASONS


def test_seasons_have_required_keys():
    required = {"reg", "showfrom", "einde", "new", "hide"}
    for year in RAW_SEASONS:
        assert required <= set(RAW_SEASONS[year]), f"jaar {year} mist velden"


def test_2026_block_values():
    s = RAW_SEASONS[2026]
    assert s["reg"] == "25-03-2026"
    # aangekondigde postseason 2026 (MLB, 10-08-2026)
    assert s["ps"] == "29-09-2026"
    assert s["wc"] == "29-09-2026"
    assert s["ds"] == "03-10-2026"
    assert s["cs"] == "11-10-2026"
    assert s["ws"] == "23-10-2026"
    # MLB Opening Night 2027 (24 maart), aangekondigd op 16-07-2026.
    assert s["newreg"] == "24-03-2027"


def test_2027_known_dates_without_speculative_postseason():
    from honkbal.season import load_windows

    w = load_windows(2027)
    assert (w.reg.month, w.reg.day) == (3, 24)
    assert w.showfrom == w.reg
    assert (w.allstargame.month, w.allstargame.day) == (7, 13)
    assert all(getattr(w, key) is None for key in ("ps", "wc", "ds", "cs", "ws", "newreg"))
