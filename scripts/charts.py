"""Render self-contained profile cards from aggregate GitHub counts."""

import datetime
from html import escape
import math


MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
WEEKDAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
WHITE, MUTED = "#f3f8ff", "#adc3d9"
MINT, BLUE, VIOLET = "#53ead4", "#66caff", "#b8a2ff"


def _date(day):
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


def _text(x, y, value, size, colour=WHITE, *, anchor="start", bold=False, mono=False):
    font = "DejaVu Sans Mono, monospace" if mono else "DejaVu Sans, sans-serif"
    return (f'<text x="{x}" y="{y:g}" text-anchor="{anchor}" font-family="{font}" '
            f'font-size="{size:g}" font-weight="{700 if bold else 400}" '
            f'fill="{colour}">{escape(value)}</text>')


def _count(count, limit):
    # Keep the exact integer in the description if a label needs compact notation.
    label = f"{count:,}"
    if len(label) <= limit:
        return label
    digits = str(count)
    if len(digits) > 15:
        return f"≈{digits[0]}.{digits[1:3]}e{len(digits)-1}"
    power = (len(digits)-1) // 3
    return f"≈{count / 1000**power:.3g}{' kMBT'[power]}"


def _number(x, y, count, size, space, colour=WHITE, anchor="middle"):
    label = _count(count, int(space / 5.5))
    size = min(size, space / (len(label) * 0.62))
    return _text(x, y, label, size, colour, anchor=anchor, bold=True, mono=True)


def _card(name, title, period, description, body):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="410" height="258" viewBox="0 0 410 258"
  role="img" aria-labelledby="{name}-title {name}-desc">
  <title id="{name}-title">{title}</title>
  <desc id="{name}-desc">{period}. {escape(description)}</desc>
  <defs>
    <radialGradient id="{name}-sky" cx="90%" cy="0%" r="80%">
      <stop stop-color="#122e48"/><stop offset="1" stop-color="#091625"/>
    </radialGradient>
    <linearGradient id="{name}-signal" x2="0" y2="1">
      <stop stop-color="{MINT}"/><stop offset="1" stop-color="{BLUE}"/>
    </linearGradient>
  </defs>
  <rect x=".5" y=".5" width="409" height="257" rx="15" fill="url(#{name}-sky)" stroke="#284561"/>
  {_text(22, 34, title, 20, bold=True)}
  {_text(23, 55, period, 12, MUTED, mono=True)}
  <g transform="translate(353 36) rotate(-23)" aria-hidden="true">
    <ellipse rx="37" ry="10" stroke="#487993" fill="none"/>
    <ellipse rx="24" ry="17" stroke="#355671" fill="none"/>
    <circle cx="23" cy="-7.8" r="2.6" fill="{MINT}"/>
    <circle cx="-24" r="2" fill="{VIOLET}"/>
    <path d="M0-10Q1-1 9 0Q1 1 0 10Q-1 1-9 0Q-1-1 0-10Z" fill="{BLUE}"/>
  </g>
  <path d="M22 72.5H388" stroke="#2b465f"/>
  {body}
</svg>
"""


def _mix(period, total, restricted):
    other = total - restricted
    parts = [("Private & internal", restricted, MINT), ("Other", other, VIOLET)]
    # The full ring is neutral for an empty period. Both populated segments
    # share the same radius and meet without gutters or rounded end caps.
    base = "url(#mix-signal)" if restricted > other else VIOLET
    if not restricted:
        base = BLUE if total else "#284158"
    ring = [f'<circle cx="102" cy="165" r="58" stroke="{base}" stroke-width="15" fill="none"/>']
    if restricted and other:
        # Draw the smaller arc so the major segment remains visible even
        # when both endpoints round to the same subpixel.
        clockwise = restricted <= other
        part = "url(#mix-signal)" if clockwise else VIOLET
        angle = math.tau * (min(restricted, other) / total) * (1 if clockwise else -1)
        x, y = 102 + 58 * math.sin(angle), 165 - 58 * math.cos(angle)
        ring.append(f'<path d="M102 107A58 58 0 0 {int(clockwise)} {x:.8f} {y:.8f}" '
                    f'stroke="{part}" stroke-width="15" fill="none"/>')
    ring.extend([
        _number(102, 168, total, 31, 94),
        _text(102, 187, "TOTAL", 11, MUTED, anchor="middle", mono=True),
    ])
    if not restricted:
        # GitHub can omit the private count when the account hides it.
        ring.append(_text(193, 157, "Reported activity", 16, bold=True))
        ring.append(_text(193, 181, "No private count shown", 13, MUTED))
        desc = f"Reported total {total:,}. No private count shown."
        return _card("mix", "Contribution mix", period, desc, "\n  ".join(ring))
    ring.append('<path d="M200 165.5H386" stroke="#2b465f"/>')
    for i, (label, count, colour) in enumerate(parts):
        y = 116 + 69 * i
        ring.append(f'<rect x="200" y="{y-9}" width="9" height="9" rx="2" fill="{colour}"/>')
        ring.append(_text(217, y, label, 13))
        ring.append(_number(199, y+30, count, 23, 123, colour, "start"))
        share = 100 * count / total
        pct = f"{share:.1f}".removesuffix(".0") + "%"
        if 0 < count < total:
            pct = "<0.1%" if pct == "0%" else ">99.9%" if pct == "100%" else pct
        ring.append(_text(386, y+29, pct, 13, MUTED, anchor="end", mono=True))
    desc = f"Total {total:,}. Private and internal {restricted:,}. Other {other:,}."
    return _card("mix", "Contribution mix", period, desc, "\n  ".join(ring))


def _rhythm(period, weekdays, active):
    total, peak = sum(weekdays), max(weekdays)
    activity = f"{active:,} active day" + ("" if active == 1 else "s")
    noun = "contribution" if total == 1 else "contributions"
    bars = [
        _text(23, 99, activity, 13, MINT, bold=True),
        _text(387, 99, f"{_count(total, 17)} {noun}", 12, MUTED, anchor="end"),
        '<path d="M23 136.5H387M23 177.5H387" stroke="#294259" stroke-dasharray="2 5"/>',
        '<path d="M23 218.5H387" stroke="#48647d"/>',
    ]
    for i, (day, count) in enumerate(zip(WEEKDAYS, weekdays)):
        x = 49 + 52 * i
        height = 82 * count / peak if peak else 0
        top = 218 - height
        if count:
            ink = "url(#rhythm-signal)" if count == peak else BLUE
            radius = min(height / 2, 4)
            bars.append(f'<rect x="{x-13}" y="{top:.5f}" width="26" height="{height:.5f}" '
                        f'rx="{radius:.5f}" fill="{ink}"/>')
        bars.append(_number(x, top-8, count, 14, 47, WHITE if count else MUTED))
        bars.append(_text(x, 239, day[:3], 12, MUTED, anchor="middle", mono=True))
    counts = ", ".join(f"{day} {n:,}" for day, n in zip(WEEKDAYS, weekdays))
    desc = f"{activity}. {total:,} {noun} by weekday. {counts}."
    return _card("rhythm", "Weekly rhythm", period, desc, "\n  ".join(bars))


def _validate_days(days):
    if not days:
        raise ValueError("a dated contribution window is required")
    previous = None
    for day, count in days:
        if type(day) is not datetime.date or type(count) is not int or count < 0:
            raise ValueError("expected calendar dates and nonnegative integer counts")
        if previous is not None and (day - previous).days != 1:
            raise ValueError("expected consecutive dates, oldest first")
        previous = day


def _period(days):
    return f"{_date(days[0][0])} – {_date(days[-1][0])}"


def render(days: list[tuple[datetime.date, int]], restricted: int) -> dict[str, str]:
    """Return UTF-8-ready SVG strings, aggregating the complete inclusive window."""
    _validate_days(days)
    weekdays = [0] * 7
    active = 0
    for day, count in days:
        weekdays[day.weekday()] += count
        active += count > 0
    total = sum(weekdays)
    if type(restricted) is not int or not 0 <= restricted <= total:
        raise ValueError("restricted count outside the contribution total")
    period = _period(days)
    return {"mix.svg": _mix(period, total, restricted),
            "rhythm.svg": _rhythm(period, weekdays, active)}


# Small line drawings use the same local coordinate system, centred at (0, 0).
_WORK = {
    "commits": ("Commits", MINT, '<circle r="4.3"/><path d="M-10 0H-4.3M4.3 0H10"/>'),
    "prs": ("Pull requests", BLUE,
            '<circle cx="-6" cy="-6" r="2"/><circle cx="-6" cy="6" r="2"/>'
            '<circle cx="6" cy="6" r="2"/><path d="M-6-4V4M6 4V-2Q6-6 2-6H0M3-9L0-6 3-3"/>'),
    "issues": ("Issues", VIOLET, '<circle r="8"/><circle r="1.5" fill="currentColor"/>'),
    "reviews": ("Reviews", BLUE, '<path d="M-8-7H8V5H0L-5 9V5H-8ZM-4-1L-1 2 4-3"/>'),
    "repositories": ("Repositories created", MINT,
                     '<path d="M-7 6V-5Q-7-8-4-8H6V3H-4Q-7 3-7 6Q-7 8-4 8H6V3M-3-3H2M-.5-5.5V-.5"/>'),
}


def _work(period, counts):
    if (not isinstance(counts, dict) or counts.keys() != _WORK.keys()
            or any(type(n) is not int or n < 0 for n in counts.values())):
        raise ValueError("expected five nonnegative GitHub work counts")
    peak = max(counts.values())
    rows = []
    summary = []
    for i, (key, (label, colour, icon)) in enumerate(_WORK.items()):
        value = counts[key]
        y = 98 + 33 * i
        summary.append(f"{label} {value:,}")
        rows.append(f'<g transform="translate(34 {y})" aria-hidden="true" color="{colour}" '
                    'stroke="currentColor" stroke-width="1.65" stroke-linecap="round" '
                    f'stroke-linejoin="round" fill="none">{icon}</g>')
        rows.append(_text(57, y+5, label, 13.5, WHITE if value else MUTED))
        rows.append(f'<rect x="215" y="{y-3}" width="102" height="6" rx="3" fill="#21384e"/>')
        if value:
            width = 102 * value / peak
            rows.append(f'<rect x="215" y="{y-3}" width="{width:.5f}" height="6" rx="3" fill="{colour}"/>')
        rows.append(_number(386, y+6, value, 17, 61, colour if value else MUTED, "end"))
    desc = "Counts reported by GitHub. " + ". ".join(summary) + "."
    return _card("work", "Visible work", period, desc, "\n  ".join(rows))


def _pulse(window):
    values = [n for _, n in window]
    total, peak = sum(values), max(values)
    active = sum(n > 0 for n in values)
    activity = f"{active} active day" + ("" if active == 1 else "s")
    noun = "contribution" if total == 1 else "contributions"
    size = len(values)
    title = f"Last {size} days" if size > 1 else "Last day"
    step = 364 / size
    body = [
        '<defs><linearGradient id="pulse-light" gradientUnits="userSpaceOnUse" y1="126" y2="214" x2="0">'
        f'<stop stop-color="{MINT}" stop-opacity=".36"/>'
        f'<stop offset="1" stop-color="{BLUE}" stop-opacity=".025"/></linearGradient></defs>',
        _text(23, 99, f"{_count(total, 8)} {noun}", 12, WHITE, bold=True),
        _text(236, 99, activity, 12, MINT, anchor="middle"),
        _text(387, 99, "Peak " + _count(peak, 7), 12, VIOLET, anchor="end"),
        '<path d="M23 126.5H387M23 170.5H387" stroke="#294259" stroke-dasharray="2 5"/>',
        '<path d="M23 214.5H387" stroke="#48647d"/>',
    ]
    weekly = []
    for i in range(0, size, 7):
        week = i // 7 + 1
        block = values[i:i+7]
        weekly.append(f"Week {week} {sum(block):,}")
        left = 23 + step * i
        if i:
            body.append(f'<path d="M{left:g} 116V215" stroke="#254058" stroke-dasharray="2 4"/>')
        if len(block) == 7:
            body.append(_text(left + step * 3.5, 238, f"Week {week}", 12, MUTED,
                              anchor="middle", mono=True))
    if peak:
        # A horizontal tangent at each daily point keeps the curve between
        # the two measured values. The baseline represents exactly zero.
        points = [(23 + (i + .5) * step, 214 - 88 * n / peak) for i, n in enumerate(values)]
        path = f"M{points[0][0]:g} {points[0][1]:g}"
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            mid = (x0 + x1) / 2
            path += f"C{mid:g} {y0:g} {mid:g} {y1:g} {x1:g} {y1:g}"
        body.append(f'<path d="{path}V214H{points[0][0]:g}Z" fill="url(#pulse-light)"/>')
        # A horizontal path has no height for an object-bounds gradient.
        stroke = MINT if min(values) == peak else "url(#pulse-signal)"
        body.append(f'<path d="{path}" fill="none" stroke="{stroke}" stroke-width="2.4"/>')
        for (x, y), count in zip(points, values):
            if count:
                colour = MINT if count == peak else BLUE
                body.append(f'<circle cx="{x:g}" cy="{y:g}" r="6" fill="{colour}" opacity=".16"/>')
                body.append(f'<circle cx="{x:g}" cy="{y:g}" r="3" fill="{colour}" stroke="#091625"/>')
    else:
        body.append(_text(205, 158, "No contributions shown", 13, MUTED, anchor="middle"))
    desc = f"Daily contributions. {total:,} {noun}, {activity}, daily peak {peak:,}. "
    return _card("pulse", title, _period(window), desc + ". ".join(weekly) + ".", "\n  ".join(body))


def more(days: list[tuple[datetime.date, int]], counts: dict[str, int]) -> dict[str, str]:
    """Use reported categories independently of the calendar's anonymous activity."""
    _validate_days(days)
    return {"work.svg": _work(_period(days), counts), "pulse.svg": _pulse(days[-28:])}


def yearly(days: list[tuple[datetime.date, int]]) -> str:
    """Plot the latest twelve calendar months through the final supplied date."""
    _validate_days(days)
    last = days[-1][0]
    first_month = last.year * 12 + last.month - 1 - 11
    monthly = [None] * 12
    active = 0
    start = None
    for day, count in days:
        index = day.year * 12 + day.month - 1 - first_month
        if index < 0:
            continue
        start = start or day
        monthly[index] = (monthly[index] or 0) + count
        active += count > 0
    period = f"{_date(start)} – {_date(last)}"
    total = sum(n for n in monthly if n is not None)
    peak = max(n for n in monthly if n is not None)
    active_label = "active day" if active == 1 else "active days"
    desc = [f"{period}. Total {total:,}. {active} {active_label}."]
    plot = [
        _text(24, 36, "Monthly contributions", 23, bold=True),
        _text(25, 62, period, 18, MUTED, mono=True),
        _number(465, 37, total, 27, 140, MINT),
        _text(465, 62, "total", 17, MUTED, anchor="middle"),
        _number(625, 37, active, 27, 120, VIOLET),
        _text(625, 62, active_label, 17, MUTED, anchor="middle"),
        '<path d="M24 82.5H804M545.5 22V62" stroke="#2b465f"/>',
        '<path d="M24 119.5H804M24 166.5H804" stroke="#294259" stroke-dasharray="2 5"/>',
        '<path d="M24 214.5H804" stroke="#48647d"/>',
    ]
    for i, count in enumerate(monthly):
        x = 51 + 66 * i
        year, month = divmod(first_month + i, 12)
        name = MONTHS[month]
        plot.append(_text(x, 244, name, 20, MUTED, anchor="middle", mono=True))
        if i:
            plot.append(f'<path d="M{x-33} 99V214" stroke="#20364d" stroke-dasharray="2 6"/>')
        if count is None:
            # A shortened source window is different from a measured zero.
            desc.append(f"{name} {year} unavailable.")
            plot.append(_text(x, 203, "—", 18, MUTED, anchor="middle"))
            continue
        desc.append(f"{name} {year} {count:,}.")
        height = 94 * count / peak if peak else 0
        top = 214 - height
        if count:
            plot.append(f'<rect x="{x-17}" y="{top:.5f}" width="34" height="{height:.5f}" '
                        f'rx="{min(5, height/2):.5f}" fill="url(#year-bar)"/>')
        plot.append(_number(x, top-10, count, 20, 59, WHITE if count else MUTED))
    body = "\n  ".join(plot)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="828" height="266" viewBox="0 0 828 266"
  role="img" aria-labelledby="year-title year-desc">
  <title id="year-title">Monthly contributions</title>
  <desc id="year-desc">{' '.join(desc)}</desc>
  <defs>
    <radialGradient id="year-sky" cx="92%" cy="0%" r="80%">
      <stop stop-color="#122e48"/><stop offset="1" stop-color="#091625"/>
    </radialGradient>
    <linearGradient id="year-bar" x2="0" y2="1">
      <stop stop-color="{MINT}"/><stop offset="1" stop-color="{BLUE}"/>
    </linearGradient>
  </defs>
  <rect x=".5" y=".5" width="827" height="265" rx="15" fill="url(#year-sky)" stroke="#284561"/>
  <g transform="translate(756 41) rotate(-23)" aria-hidden="true">
    <ellipse rx="48" ry="12" stroke="#487993" fill="none"/>
    <ellipse rx="32" ry="21" stroke="#355671" fill="none"/>
    <circle cx="32" cy="-9" r="3" fill="{MINT}"/>
    <circle cx="-32" r="2.5" fill="{VIOLET}"/>
    <path d="M0-13Q1-1 12 0Q1 1 0 13Q-1 1-12 0Q-1-1 0-13Z" fill="{BLUE}"/>
  </g>
  {body}
</svg>
"""
