"""Dependency-free SVG diagnostics for timestamp alignment."""

from __future__ import annotations

from collections.abc import Sequence

__all__ = ["render_svg"]

_X_START = 150
_WIDTH = 720
_BINS = 240
_SAMPLE_LIMIT = 480
_ZERO_Y = 310
_HALF_HEIGHT = 75


def render_svg(
    left: Sequence[int],
    right: Sequence[int],
    pairs: list[tuple[int, int]],
    tolerance_ns: int,
) -> str:
    """Render a standalone SVG without matching again or modifying the inputs.

    Inputs are nondecreasing integer nanosecond sequences and one-to-one
    zero-based index pairs, in any pair order. Residuals use the left timestamp
    and are plotted even if they exceed the supplied nonnegative tolerance.
    Sparse raster marks combine identical timestamps within a lane. Above 480
    total samples, at most 240 time bins retain the separate raster counts and
    the minimum and maximum observed residual. Geometry uses integer arithmetic.
    """
    if isinstance(tolerance_ns, bool) or not isinstance(tolerance_ns, int):
        raise TypeError("tolerance_ns must be an integer")
    if tolerance_ns < 0:
        raise ValueError("tolerance_ns must be nonnegative")

    streams = (left, right)
    nonempty = [stream for stream in streams if len(stream)]
    origin = min((stream[0] for stream in nonempty), default=0)
    span = max((stream[-1] - origin for stream in nonempty), default=0)
    dense = len(left) + len(right) > _SAMPLE_LIMIT

    def bucket(stamp: int) -> int:
        offset = stamp - origin
        return offset * _BINS // (span + 1) if dense else offset

    def time_x(offset: int) -> int:
        return _X_START + (_WIDTH * offset // span if span else _WIDTH // 2)

    def bin_bounds(key: int) -> tuple[int, int]:
        lower = (key * (span + 1) + _BINS - 1) // _BINS
        upper = ((key + 1) * (span + 1) - 1) // _BINS
        return lower, upper

    def mark_x(key: int) -> int:
        if not dense:
            return time_x(key)
        lower, upper = bin_bounds(key)
        return time_x((lower + upper) // 2)

    def where(key: int) -> str:
        if not dense:
            return f"t = {key} ns"
        lower, upper = bin_bounds(key)
        return f"t = {lower}…{upper} ns"

    raster: list[dict[int, list[int]]] = [{}, {}]
    for stream, counts in zip(streams, raster):
        for stamp in stream:
            counts.setdefault(bucket(stamp), [0, 0])[1] += 1

    points: list[tuple[int, int]] = []
    extents: dict[int, tuple[int, int, int]] = {}
    maximum = tolerance_ns
    for left_index, right_index in pairs:
        if not (0 <= left_index < len(left) and 0 <= right_index < len(right)):
            raise ValueError("pair index out of range")
        left_stamp, right_stamp = left[left_index], right[right_index]
        left_key = bucket(left_stamp)
        for counts, key in zip(raster, (left_key, bucket(right_stamp))):
            counts[key][0] += 1
            counts[key][1] -= 1
        residual = right_stamp - left_stamp
        maximum = max(maximum, abs(residual))
        if dense:
            low, high, count = extents.get(left_key, (residual, residual, 0))
            extents[left_key] = (min(low, residual), max(high, residual), count + 1)
        else:
            points.append((left_key, residual))

    def residual_y(value: int) -> int:
        rise = abs(value) * _HALF_HEIGHT // max(1, maximum)
        return _ZERO_Y - rise if value >= 0 else _ZERO_Y + rise

    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="920" height="464" '
        'viewBox="0 0 920 464" role="img" aria-labelledby="title desc">',
        '<title id="title">Timestamp alignment</title>',
        '<desc id="desc">Sample raster and signed right minus left residuals '
        'plotted at the left sample time, with zero and tolerance references.</desc>',
        '<rect width="920" height="464" fill="#fff"/>',
        '<g font-family="sans-serif" font-size="13" fill="#172534">',
    ]

    def text(x: int, y: int, label: str, attrs: str = "") -> None:
        svg.append(f'<text x="{x}" y="{y}"{attrs}>{label}</text>')

    text(24, 31, "Timestamp alignment", ' font-size="22" font-weight="bold"')
    text(24, 54, f"{len(left):,} left · {len(right):,} right · {len(pairs):,} pairs")
    text(24, 83, "Sample raster", ' font-weight="bold"')
    if dense:
        text(_X_START, 83, "Binned: marks show presence, not density; hover for counts.")
    else:
        text(_X_START, 83, "Coincident samples share a mark; hover for counts.")

    statuses = (("matched", "#007974"), ("unmatched", "#b75013"))
    for counts, (side, top) in zip(raster, (("Left", 108), ("Right", 152))):
        for status, (name, color) in enumerate(statuses):
            row = top + 20 * status
            text(24, row + 4, f"{side} {name}")
            svg.append(f'<path d="M{_X_START} {row}h{_WIDTH}" stroke="#e5e9ed"/>')
            svg.append(f'<g id="{side.lower()}-{name}" stroke="{color}" stroke-width="2">')
            for key, totals in sorted(counts.items()):
                if totals[status]:
                    svg.append(
                        f'<path d="M{mark_x(key)} {row - 6}v12"><title>'
                        f'{where(key)}: {totals[status]:,} {side.lower()} {name}'
                        '</title></path>'
                    )
            svg.append('</g>')

    text(24, 211, "Residual: right minus left (ns)", ' font-weight="bold"')
    tolerance = f"Dashed: ±{tolerance_ns:,} ns tolerance" if tolerance_ns else "Tolerance: 0 ns (zero line)"
    text(295, 211, tolerance)
    if dense:
        text(590, 211, "Dots / bars: observed bin min–max")
    svg.append(f'<rect x="{_X_START}" y="{_ZERO_Y - _HALF_HEIGHT}" width="{_WIDTH}" '
               f'height="{2 * _HALF_HEIGHT}" fill="#f6f8fa"/>')
    svg.append(f'<path id="zero" d="M{_X_START} {_ZERO_Y}h{_WIDTH}" stroke="#7c8995"/>')
    if tolerance_ns:
        for name, value in (("positive", tolerance_ns), ("negative", -tolerance_ns)):
            svg.append(f'<path id="tolerance-{name}" d="M{_X_START} {residual_y(value)}h{_WIDTH}" '
                       'stroke="#8d481d" stroke-dasharray="5 4"/>')
    axis_label = ' text-anchor="end"'
    text(_X_START - 8, _ZERO_Y + 4, "0", axis_label)
    if maximum:
        text(_X_START - 8, _ZERO_Y - _HALF_HEIGHT + 4, f"{maximum:+,}", axis_label)
        text(_X_START - 8, _ZERO_Y + _HALF_HEIGHT + 4, f"{-maximum:+,}", axis_label)

    svg.append('<g id="residuals" fill="#3f51a5" stroke="#3f51a5" stroke-width="2">')
    summaries = sorted(extents.items()) if dense else (
        (key, (value, value, 1)) for key, value in sorted(points)
    )
    for key, (low, high, count) in summaries:
        position = mark_x(key)
        title = f"{where(key)}: {low:+,} ns"
        if dense:
            title += f" to {high:+,} ns ({count:,} pairs)"
        top, bottom = residual_y(high), residual_y(low)
        if top == bottom:
            svg.append(f'<circle cx="{position}" cy="{top}" r="2.5">'
                       f'<title>{title}</title></circle>')
        else:
            svg.append(f'<path d="M{position} {top}v{bottom - top}" stroke-linecap="round">'
                       f'<title>{title}</title></path>')
    svg.append('</g>')
    if not pairs:
        text(_X_START + _WIDTH // 2, _ZERO_Y - 14, "No matched pairs", ' text-anchor="middle"')

    steps = min(4, span)
    ticks = (span * step // steps for step in range(steps + 1)) if steps else (0,)
    for offset in ticks:
        position = time_x(offset)
        svg.append(f'<path d="M{position} 385v5" stroke="#7c8995"/>')
        text(position, 409, f"{offset:,}", ' text-anchor="middle"')
    text(_X_START + _WIDTH // 2, 440, "Time since first sample (ns)" if nonempty else "No samples",
         ' text-anchor="middle"')
    svg.extend(("</g>", "</svg>"))
    return "\n".join(svg)
