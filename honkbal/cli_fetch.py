from __future__ import annotations

import os
import sys
from pathlib import Path

from honkbal.clock import Clock
from honkbal.fetch.espn_postseason import fetch_postseason
from honkbal.fetch.playoff_odds import fetch_playoff_odds
from honkbal.fetch.schedule import fetch_schedule
from honkbal.fetch.standings import fetch_standings
from honkbal.fetch.tv_guide import fetch_tv_guide
from honkbal.season import ConfigError, select_active_season


def cmd_fetch(args, *, clock: Clock) -> int:
    if os.environ.get("HONKBAL_NO_FETCH") == "1":
        print("[skip] HONKBAL_NO_FETCH=1 — fetch overgeslagen, bestaande cache behouden")
        return 0

    data_dir = Path(args.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)

    try:
        season = select_active_season(clock)
    except ConfigError as exc:
        print(f"[FOUT] config-validatie mislukt: {exc}", file=sys.stderr)
        return 2

    res = fetch_schedule(clock, data_dir=data_dir)
    if not res.ok:
        print(
            f"[waarschuwing] schedule-fetch onder drempel (count={res.success_count}); "
            "last-known-good behouden",
            file=sys.stderr,
        )

    if season.windows.ps is None or clock.now() < season.windows.ps:
        standings = fetch_standings(clock, data_dir=data_dir)
        if not standings.ok:
            print(
                "[waarschuwing] standings-fetch mislukt; enrichment gebruikt bestaande cache "
                "of valt terug op basisregels",
                file=sys.stderr,
            )
        odds = fetch_playoff_odds(clock, data_dir=data_dir)
        if not odds.ok:
            print(
                "[waarschuwing] playoff-odds-fetch mislukt; enrichment gebruikt bestaande cache "
                "of valt terug op basisregels",
                file=sys.stderr,
            )
    else:
        print("[info] postseason — standings/playoff-odds-fetch voor enrichment overgeslagen")

    # Tv-gids loopt bewust dóór de postseason heen (uitzendingen gaan door), anders dan de
    # pre-ps-gate van standings/odds.
    if season.windows.showfrom <= clock.now() < season.windows.einde:
        tv = fetch_tv_guide(clock, data_dir=data_dir)
        if not tv.ok:
            print(
                "[waarschuwing] tv-gids-fetch mislukt; bestaande cache behouden",
                file=sys.stderr,
            )
    else:
        print("[info] buiten seizoensvenster — tv-gids-fetch overgeslagen")

    if season.windows.ps is not None and clock.now() >= season.windows.ps:
        ps = fetch_postseason(clock, data_dir=data_dir)
        if not ps.ok:
            print(
                "[waarschuwing] ESPN-postseason-fetch mislukt; date-derived labels gebruikt",
                file=sys.stderr,
            )
    else:
        print("[info] vóór postseason — ESPN-postseason-fetch overgeslagen")

    return 0
