from __future__ import annotations


def price(x: float) -> str:
    if x >= 100:
        return f"${x:,.0f}"
    if x >= 1:
        return f"${x:,.2f}"
    return f"${x:.4f}"


def pct(x: float) -> str:
    if abs(x) < 0.05:
        x = 0.0
    return f"{x:+.1f}%"


def table(rows: list[tuple], gap: int = 3) -> str:
    """Aligned monospace table (goes inside a <pre> block, which Telegram always renders LTR)."""
    rows = [tuple(str(c) for c in r) for r in rows]
    ncol = max(len(r) for r in rows)
    widths = [max(len(r[i]) for r in rows if i < len(r)) for i in range(ncol)]
    lines = []
    for r in rows:
        cells = [r[i].ljust(widths[i]) for i in range(len(r))]
        lines.append((" " * gap).join(cells).rstrip())
    return "\n".join(lines)


def ratio(x: float) -> str:
    return f"{x:.5f}"
