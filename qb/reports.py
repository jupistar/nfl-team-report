"""MHR text, with independent ranking for every comparison or late-quarter split."""
from common import nfl_common as nfl
from qb.stats import METRICS, SNAPS_PER_TEAM_GAME, Stats, display_order


FIGURE_SPACE = chr(0x2007)  # Digit-width padding survives HTML whitespace collapse.


def cell(value, digits, signed):
    if value is None:
        return "—"
    number = nfl.format_number(value, digits)
    if number.startswith("-"):
        return "−" + number[1:]
    return ("+" if signed else "") + number


def ranked(stats, metric):
    # Compute each rate from regulation totals, before rounding for display.
    scores = [(metric(qb.quarters[0]), qb) for qb in stats]
    scores.sort(key=display_order)
    return scores


def table(stats, title, metric, digits, signed=False, summary=False):
    header = ["Q1", "Q2", "Q3", "Q4", "Overall"]
    if summary:
        header.extend(("G", "GS", "Snaps"))
    rows = [header + ["QB"]]
    previous = None
    rank = 0
    for index, (overall, qb) in enumerate(ranked(stats, metric), 1):
        if overall != previous:
            rank = index
            previous = overall
        position = "—" if overall is None else f"{rank}."
        values = [cell(metric(s), digits, signed) for s in qb.quarters[1:]]
        values.append(cell(overall, digits, signed))
        if summary:
            values.extend((str(len(qb.games)), str(qb.starts), str(qb.snaps)))
        rows.append(values + [f"{position} {qb.label}"])

    # Pad each numeric column to its own width, keeping signs next to digits.
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]) - 1)]
    lines = [title]
    for row in rows:
        fields = [row[i].rjust(width, FIGURE_SPACE) for i, width in enumerate(widths)]
        lines.append(" | ".join(fields + [row[-1]]))
    return "\n".join(lines)


def build_report(stats, season, week, summary, span=None):
    span = span or (f"Weeks 1–{week}" if summary and week > 1 else f"Week {week}")
    sections = []
    if summary:
        games = sum(len(qb.games) for qb in stats)
        starts = sum(qb.starts for qb in stats)
        limits = {qb.min_snaps for qb in stats}
        cutoff = f" ({next(iter(limits))} snaps)" if len(limits) == 1 else ""
        sections.append(f"{season} NFL quarterback stats  |  {span}\n"
                        f"{len(stats)} qualifying QBs  |  {starts} starts  |  {games - starts} relief appearances\n"
                        f"Minimum {SNAPS_PER_TEAM_GAME} offensive snaps per team game{cutoff}.\n"
                        "G = games with offensive snaps. GS = starts. Stats include relief plays.")
    sections.append("Overall covers Q1–Q4. Each table ranks its own metric before rounding.")
    for title, metric, digits, signed, _ in METRICS if summary else METRICS[:-1]:
        sections.append(table(stats, title, metric, digits, signed, summary))
    sources = "play-by-play, starters, rosters and PFR snap counts" if summary else "play-by-play and starters"
    sections.append(f"Source: nflverse, {season} {span} {sources}.\n")
    if any(qb.inferred for qb in stats):
        sections[-1] += ("* At least one start inferred from the first recorded dropback.\n"
                         if summary else "* Starter inferred from the first recorded dropback.\n")
    return "\n\n".join(sections)



def aligned(rows):
    widths = [max(len(c) for c in col) for col in zip(*rows)]
    return "\n".join(" | ".join(value.rjust(width, FIGURE_SPACE) if i < len(row) - 1 else value
                                for i, (value, width) in enumerate(zip(row, widths)))
                     for row in rows)


def ranked_split(players, metric, quarter, late):
    scores = []
    for qb in players:
        s = qb.late[quarter] if late else qb.quarters[quarter]
        scores.append((metric(s), qb))
    scores.sort(key=display_order)
    previous = rank = None
    for i, (value, qb) in enumerate(scores, 1):
        if value != previous:
            rank = i
        previous = value
        yield ("—" if value is None else str(rank)), value, qb


def late_report(players, year, span, summary):
    scope = (f"Includes relief appearances. Minimum {SNAPS_PER_TEAM_GAME} offensive snaps per team game."
             if summary else "Starting QBs only.")
    sections = [f"{year} NFL quarterback stats  |  {span}  |  Final 7:30 of Q2 and Q4\n"
                f"{scope} All scores. Plays starting at 7:30 through 0:00.\n"
                "N = QB plays for EPA and success, attempts + sacks for ANY/A, modeled passes for CPOE."]
    for title, metric, digits, signed, count in METRICS:
        rows = [["Q2", "N", "Rank", "Q4", "N", "Rank", "QB"]]
        ranks = {}
        for q in (2, 4):
            for rank, score, qb in ranked_split(players, metric, q, True):
                ranks.setdefault(qb.player_id, []).extend(
                    (cell(score, digits, signed), str(count(qb.late[q])), rank))
        for qb in sorted(players, key=lambda x: x.label):
            rows.append(ranks[qb.player_id] + [qb.label])
        sections.append(title + "\n" + aligned(rows))
    source = "Source: nflverse play-by-play and starters"
    source += ", rosters and PFR snap counts." if summary else "."
    if any(qb.inferred for qb in players):
        source += "\n* At least one start inferred from the first recorded dropback."
    sections.append(source + "\n")
    return "\n\n".join(sections)


def comparison(seasons, span, query):
    ids = {}
    for year, players in seasons:
        for qb in players:
            if query.casefold() in (qb.player_id.casefold(), qb.name.casefold()):
                ids[qb.player_id] = qb.name
    if not ids:
        nfl.fail(f"No qualifying QB named {query} in these windows. Use a full name or GSIS ID.")
    if len(ids) != 1:
        nfl.fail(f"Ambiguous name {query}. Specify a GSIS ID.")
    player_id, name = next(iter(ids.items()))
    sections = [f"{name}  |  {span}  |  Regular season\n"
                "Ranks use unrounded values among qualifying QBs in each season and split.\n"
                f"Minimum {SNAPS_PER_TEAM_GAME} offensive snaps per team game. Includes relief. Overall covers Q1–Q4.\n"
                "Late Q2 and Q4 cover 7:30 through 0:00 at any score. "
                "N = QB plays, attempts + sacks for ANY/A, modeled passes for CPOE."]
    participation = [["Year", "G", "GS", "Snaps", "Min", "QBs", "Team"]]
    for year, players in seasons:
        target = next((qb for qb in players if qb.player_id == player_id), None)
        if target is None:
            participation.append([str(year), "—", "—", "—", "—", str(len(players)), "No qualifying season"])
        else:
            participation.append([str(year), str(len(target.games)), str(target.starts),
                                  str(target.snaps), str(target.min_snaps), str(len(players)),
                                  target.team + ("*" if target.inferred else "")])
    sections.append(aligned(participation))
    splits = [(0, False, "Overall"), (1, False, "Q1"), (2, False, "Q2"), (3, False, "Q3"),
              (4, False, "Q4"), (2, True, "Late Q2"), (4, True, "Late Q4")]
    for title, metric, digits, signed, count in METRICS:
        header = []
        for year, _ in seasons:
            header.extend([str(year), "Rank", "N"])
        rows = [header + ["Split"]]
        for q, late, label in splits:
            fields = []
            for year, players in seasons:
                for rank, value, qb in ranked_split(players, metric, q, late):
                    if qb.player_id == player_id:
                        s = qb.late[q] if late else qb.quarters[q]
                        fields.extend([cell(value, digits, signed), rank, str(count(s))])
                        break
                else:
                    fields.extend(["—", "—", "—"])
            rows.append(fields + [label])
        sections.append(title + "\n" + aligned(rows))
    sections.append("Source: nflverse play-by-play, starters, rosters and PFR snap counts.\n"
                    "* At least one start inferred from the first recorded dropback.\n")
    return name, "\n\n".join(sections)


def diagnostics(stats):
    print()
    print(table(stats, "PASSER RATING", Stats.rating, 1), end="\n\n")
    print("Regulation totals | C/A | Yards | TD | INT | Sacks-Yards | Rating")
    for _, qb in ranked(stats, Stats.rating):
        s = qb.quarters[0]
        print(f"{qb.team} {qb.name} | {s.completions}/{s.attempts} | {s.yards} | "
              f"{s.touchdowns} | {s.picks} | {s.sacks}-{s.lost} | "
              f"{cell(s.rating(), 1, False)}")
