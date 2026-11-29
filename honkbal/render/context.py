from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from markupsafe import Markup

import honkbal.render.labels as _labels
from honkbal.clock import AMSTERDAM, Clock
from honkbal.config.teams import normalize_team
from honkbal.models import Game, PostseasonData
from honkbal.render.filters import should_render, uitzondering_code
from honkbal.render.labels import date_header_label, postseason_label, special_label
from honkbal.render.logos import channel_logo_html, display_name, logo_html
from honkbal.season import ActiveSeason
from honkbal.tv_guide import TvLookup


@dataclass(frozen=True)
class RowContext:
    away_slug: str
    home_slug: str
    time_label: str
    away_logo: Markup
    home_logo: Markup
    away_name: str
    home_name: str
    postseason_descr: str | None
    postseason_record: str | None
    is_postseason_row: bool
    enrichment_score: float | None = None
    enrichment_label: str | None = None
    enrichment_reasons: tuple[str, ...] = ()
    enrichment_percentile: int | None = None  # data-interest (SPEC §6.9)
    start_epoch: int | None = None  # starttijd in epoch-seconden; dedup live-sectie (SPEC §6.8)
    tv_html: Markup = Markup("")  # zenderlogo tv-gids, leeg zonder match (SPEC §3.3)


@dataclass(frozen=True)
class DayBlock:
    header_label: str
    special: tuple[str, str] | None
    date_ams: date
    rows: list[RowContext] = field(default_factory=list)


@dataclass(frozen=True)
class PageContext:
    page: str
    default_tab: str
    countdown: tuple[str, bool] | None
    days: list[DayBlock]
    total_rows: int
    has_postseason_footnote: bool
    is_empty: bool


def default_tab(
    *, season: ActiveSeason, clock: Clock, games: list[Game] | None = None,
) -> str:
    """Standaardtab voor index.html (SPEC §5.1).

    `alles` vanaf `ps`/`einde`, en ook al zodra het reguliere seizoen voorbij is: na `reg`
    staat er in de (al op nu − grace gefilterde) gameslijst geen wedstrijd vóór de
    `ps`-datum meer. Zo vult de gap tussen de laatste reguliere dag en de eerste
    postseasondag niet langer een lege avond-tab.
    """
    now = clock.now()
    w = season.windows
    if (w.ps is not None and now >= w.ps) or now >= w.einde:
        return "alles"
    if games is not None and now >= w.reg and w.ps is not None:
        ps_date = w.ps.date()
        if not any(g.date_ams < ps_date for g in games):
            return "alles"
    return "avond"


def build_page_context(
    games: list[Game],
    *,
    page: str,
    team_slug_q: str | None,
    season: ActiveSeason,
    postseason: PostseasonData | None,
    clock: Clock,
    img_dir: Path,
    asset_version: str,
    tv_lookup: TvLookup | None = None,
) -> PageContext:
    filtered = [
        g for g in games
        if should_render(g, page=page, team_slug_q=team_slug_q, season=season)
    ]

    days: list[DayBlock] = []
    has_ps_footnote = False
    w = season.windows

    for day_date, day_games in itertools.groupby(filtered, key=lambda g: g.date_ams):
        day_list = list(day_games)
        first = day_list[0]
        uf = uitzondering_code(first)
        is_uitz = uf in w.uitzondering
        header = date_header_label(day_date, clock=clock)
        special = special_label(
            first.date_et, first.date_ams, season=season, is_uitzondering=is_uitz
        )

        rows: list[RowContext] = []
        for g in day_list:
            time_label = g.time_ams.strftime("%H:%M") if g.time_ams is not None else "TBD"
            start_epoch = None
            if g.time_ams is not None:
                start_epoch = int(
                    datetime.combine(g.date_ams, g.time_ams, tzinfo=AMSTERDAM).timestamp()
                )

            away_logo = logo_html(g.away, img_dir=img_dir, asset_version=asset_version)
            home_logo = logo_html(g.home, img_dir=img_dir, asset_version=asset_version)
            away_nm = display_name(g.away)
            home_nm = display_name(g.home)

            # postseason_label retourneert de serie-stand al geformatteerd ("(x-y)") of None.
            ps_descr, ps_standing = postseason_label(g, season=season, postseason=postseason)
            is_ps_row = w.ps is not None and w.ps.date() <= g.date_et < w.new.date()

            if ps_descr is not None and "*" in ps_descr:
                has_ps_footnote = True

            away_slug = normalize_team(g.away)
            home_slug = normalize_team(g.home)

            tv_html = Markup("")
            if tv_lookup and start_epoch is not None:
                tv = tv_lookup.get((start_epoch, away_slug, home_slug))
                if tv is not None:
                    tv_html = channel_logo_html(
                        tv.channel,
                        img_dir=img_dir,
                        asset_version=asset_version,
                        nl_commentary=tv.nl_commentary,
                    )

            rows.append(RowContext(
                away_slug=away_slug,
                home_slug=home_slug,
                time_label=time_label,
                away_logo=away_logo,
                home_logo=home_logo,
                away_name=away_nm,
                home_name=home_nm,
                postseason_descr=ps_descr,
                postseason_record=ps_standing,
                is_postseason_row=is_ps_row,
                enrichment_score=g.enrichment.score if g.enrichment is not None else None,
                enrichment_label=g.enrichment.label if g.enrichment is not None else None,
                enrichment_reasons=g.enrichment.reasons if g.enrichment is not None else (),
                enrichment_percentile=(
                    g.enrichment.percentile if g.enrichment is not None else None
                ),
                start_epoch=start_epoch,
                tv_html=tv_html,
            ))

        days.append(DayBlock(
            header_label=header,
            special=special,
            date_ams=day_date,
            rows=rows,
        ))

    total = sum(len(d.rows) for d in days)
    tab = default_tab(season=season, clock=clock, games=games)
    ctd = _labels.countdown(season=season, clock=clock)

    return PageContext(
        page=page,
        default_tab=tab,
        countdown=ctd,
        days=days,
        total_rows=total,
        has_postseason_footnote=has_ps_footnote,
        is_empty=(total == 0),
    )
