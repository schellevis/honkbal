from __future__ import annotations

RAW_SEASONS: dict[int, dict[str, str | list[str]]] = {
    2024: {
        "reg": "29-03-2024", "showfrom": "01-01-2024", "einde": "04-11-2024",
        "ps": "01-10-2024", "wc": "01-10-2024", "ds": "05-10-2024",
        "cs": "13-10-2024", "ws": "25-10-2024",
        "new": "01-01-2025", "newreg": "27-03-2025", "hide": "01-02-2025",
    },
    2025: {
        "reg": "27-03-2025", "showfrom": "27-03-2025", "einde": "01-11-2025",
        "allstargame": "15-07-2025",
        "ps": "29-09-2025", "wc": "29-09-2025", "ds": "03-10-2025",
        "cs": "12-10-2025", "ws": "24-10-2025",
        "new": "01-01-2026", "newreg": "26-03-2026", "hide": "01-02-2026",
        "uitzondering": ["1803DodgersCubs", "1903DodgersCubs"],
    },
    2026: {
        "reg": "25-03-2026", "showfrom": "26-03-2026", "einde": "15-11-2026",
        "allstargame": "14-07-2026",
        # Postseason 2026 zoals door MLB aangekondigd (10-08-2026):
        # Wild Card 29-09 t/m 01-10, DS 03-10 t/m 10-10, NLCS vanaf 11-10 (ALCS 12-10),
        # World Series 23-10, evt. game 7 op 31-10. `cs` = vroegste CS-dag, zodat de
        # fase-labels (SPEC §5.x) vanaf 11-10 CS tonen i.p.v. DS.
        "ps": "29-09-2026", "wc": "29-09-2026", "ds": "03-10-2026",
        "cs": "11-10-2026", "ws": "23-10-2026",
        "new": "01-01-2027", "hide": "01-02-2027",
        # MLB 2027-kalender (16-07-2026): Opening Night 24 maart, Opening Day 25 maart.
        # https://www.mlb.com/news/mlb-2027-schedule-released
        "newreg": "24-03-2027",
    },
    2027: {
        # Officiële MLB-kalender, aangekondigd 16-07-2026:
        # https://www.mlb.com/news/mlb-2027-schedule-released
        # Opening Night 24 maart; traditionele Opening Day 25 maart.
        "reg": "24-03-2027", "showfrom": "24-03-2027",
        "allstargame": "13-07-2027",
        # Regulier seizoen eindigt 26 september. Postseason-datums zijn nog onbekend:
        # ps/wc/ds/cs/ws bewust weggelaten; aanvullen na officiële aankondiging.
        # einde is onze interne rolloverdatum, geen officiële MLB-wedstrijddatum.
        "einde": "15-11-2027", "new": "01-01-2028", "hide": "01-02-2028",
        # newreg ontbreekt zolang de start van 2028 onbekend is.
    },
}
