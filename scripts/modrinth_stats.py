"""Fetches Modrinth stats for the projects in MODRINTH_PROJECTS, keeps a history in assets/modrinth-stats.csv,
and draws the badges and the stats graph (a dark and a light version, picked by the viewer's GitHub theme).

Modrinth's public API no longer reports page views, so only downloads and followers are tracked. The CSV keeps its
old "views" column (always 0) so older rows still read the same.
"""
import csv
import datetime
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.ticker  # noqa: E402,F401
import matplotlib.pyplot as plt  # noqa: E402
import requests  # noqa: E402

ASSETS = "assets"
CSV_FILE = os.path.join(ASSETS, "modrinth-stats.csv")
HEADERS = {"Accept": "application/json", "User-Agent": "Batmanos1/Batmanos1 (https://github.com/Batmanos1)"}

THEMES = {
    "dark": {"bg": "#0d1117", "panel": "#161b22", "grid": "#21262d", "text": "#e6edf3", "muted": "#8b949e",
             "line": "#1bd96a", "bar": "#30a46c", "follow": "#58a6ff"},
    "light": {"bg": "#ffffff", "panel": "#f6f8fa", "grid": "#d0d7de", "text": "#1f2328", "muted": "#59636e",
              "line": "#1a7f37", "bar": "#4ac26b", "follow": "#0969da"},
}


def fetch(project_ids):
    downloads = followers = 0
    versions = []
    ok = 0
    for pid in project_ids:
        try:
            r = requests.get(f"https://api.modrinth.com/v2/project/{pid}", headers=HEADERS, timeout=30)
            r.raise_for_status()
            project = r.json()
            if not isinstance(project, dict):
                raise ValueError("unexpected answer")
        except (requests.RequestException, ValueError) as exc:
            print(f"Skipping {pid}: {exc}", file=sys.stderr)
            continue
        version = "N/A"
        try:
            v = requests.get(f"https://api.modrinth.com/v2/project/{pid}/version", headers=HEADERS, timeout=30)
            data = v.json() if v.ok else []
            if isinstance(data, list) and data and isinstance(data[0], dict):
                version = str(data[0].get("version_number") or data[0].get("name") or "N/A")
        except (requests.RequestException, ValueError):
            pass
        downloads += int(project.get("downloads") or 0)
        followers += int(project.get("followers") or 0)
        versions.append(version)
        ok += 1
        print(f"Loaded {pid}: {project.get('downloads')} downloads, {project.get('followers')} followers, {version}")
    if not ok:
        raise RuntimeError("Could not read any project from the Modrinth API")
    return downloads, followers, ", ".join(dict.fromkeys(versions))


def badge(filename, label, value, color):
    value = str(value)
    lw = len(label) * 6.6 + 16
    vw = len(value) * 7.4 + 16
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{lw + vw:.0f}" height="22" role="img" aria-label="{label}: {value}">
  <title>{label}: {value}</title>
  <clipPath id="r"><rect width="{lw + vw:.0f}" height="22" rx="5"/></clipPath>
  <g clip-path="url(#r)">
    <rect width="{lw:.0f}" height="22" fill="#2b3137"/>
    <rect x="{lw:.0f}" width="{vw:.0f}" height="22" fill="{color}"/>
  </g>
  <g fill="#fff" text-anchor="middle" font-family="Segoe UI,Verdana,DejaVu Sans,sans-serif" font-size="11">
    <text x="{lw / 2:.1f}" y="15">{label}</text>
    <text x="{lw + vw / 2:.1f}" y="15" font-weight="bold">{value}</text>
  </g>
</svg>
"""
    with open(os.path.join(ASSETS, filename), "w", encoding="utf-8") as f:
        f.write(svg)


def history():
    rows = []
    with open(CSV_FILE, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try:
                when = datetime.datetime.strptime((row.get("timestamp") or "").strip(), "%Y-%m-%d %H:%M")
                rows.append((when, int(row.get("downloads") or 0), int(row.get("followers") or 0)))
            except ValueError:
                continue
    rows.sort()
    return rows


def per_day(rows):
    """Downloads gained each day: the day's last total minus the previous day's last total."""
    last = {}
    for when, downloads, _ in rows:
        last[when.date()] = downloads
    days = sorted(last)
    out = []
    for prev, day in zip(days, days[1:]):
        out.append((datetime.datetime.combine(day, datetime.time(12)), max(0, last[day] - last[prev])))
    return out


def draw(rows, version, updated, theme_name):
    t = THEMES[theme_name]
    dates = [r[0] for r in rows]
    downloads = [r[1] for r in rows]
    followers = [r[2] for r in rows]
    daily = per_day(rows)

    plt.rcParams["font.family"] = "DejaVu Sans"
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(9, 5.4), dpi=150, sharex=True,
                                      gridspec_kw={"height_ratios": [3, 2]})
    fig.patch.set_facecolor(t["bg"])
    for ax in (top, bottom):
        ax.set_facecolor(t["panel"])
        ax.tick_params(colors=t["muted"], labelsize=8, length=0)
        ax.grid(axis="y", color=t["grid"], linewidth=0.8)
        ax.set_axisbelow(True)
        for spine in ax.spines.values():
            spine.set_visible(False)

    top.plot(dates, downloads, color=t["line"], linewidth=2.4, solid_capstyle="round")
    top.fill_between(dates, downloads, min(downloads), color=t["line"], alpha=0.15)
    top.scatter([dates[-1]], [downloads[-1]], color=t["line"], s=28, zorder=3)
    top.set_ylabel("Total downloads", color=t["muted"], fontsize=9)
    top.annotate(f"{downloads[-1]:,}", xy=(dates[-1], downloads[-1]), xytext=(8, 0), textcoords="offset points",
                 color=t["line"], fontsize=10, fontweight="bold", va="center")

    if daily:
        bottom.bar([d for d, _ in daily], [n for _, n in daily], width=0.7, color=t["bar"], alpha=0.85,
                   label="Downloads per day")
    bottom.set_ylabel("Per day", color=t["muted"], fontsize=9)
    bottom.yaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True, nbins=4))
    twin = bottom.twinx()
    twin.step(dates, followers, where="post", color=t["follow"], linewidth=2, label="Followers")
    twin.tick_params(colors=t["follow"], labelsize=8, length=0)
    twin.yaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True, nbins=4))
    twin.set_ylim(max(0, min(followers) - 1), max(followers) + 1)
    for spine in twin.spines.values():
        spine.set_visible(False)
    handles = bottom.get_legend_handles_labels()[0] + twin.get_legend_handles_labels()[0]
    if handles:
        legend = bottom.legend(handles=handles, loc="upper left", fontsize=8, frameon=False)
        for text in legend.get_texts():
            text.set_color(t["muted"])

    span = dates[-1] - dates[0] if len(dates) > 1 else datetime.timedelta(days=1)
    bottom.set_xlim(dates[0] - span * 0.02, dates[-1] + max(span * 0.12, datetime.timedelta(hours=8)))
    locator = mdates.AutoDateLocator(minticks=4, maxticks=8)
    bottom.xaxis.set_major_locator(locator)
    bottom.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))

    fig.text(0.02, 0.965, "WynNamic on Modrinth", color=t["text"], fontsize=13, fontweight="bold", va="top")
    fig.text(0.02, 0.915, f"Version {version}  ·  {downloads[-1]:,} downloads  ·  {followers[-1]:,} followers"
             f"  ·  updated {updated} UTC", color=t["muted"], fontsize=8.5, va="top")
    fig.tight_layout(rect=[0, 0, 1, 0.88])
    fig.savefig(os.path.join(ASSETS, f"modrinth-graph-{theme_name}.png"), facecolor=t["bg"])
    plt.close(fig)


def main():
    os.makedirs(ASSETS, exist_ok=True)
    projects = [p.strip() for p in os.environ.get("MODRINTH_PROJECTS", "").split(",") if p.strip()]
    if not projects:
        raise RuntimeError("MODRINTH_PROJECTS must name at least one project")
    downloads, followers, version = fetch(projects)

    badge("badge-downloads.svg", "Downloads", f"{downloads:,}", "#1a7f37")
    badge("badge-followers.svg", "Followers", f"{followers:,}", "#0969da")
    badge("badge-version.svg", "Version", version, "#8250df")

    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
    new_file = not os.path.isfile(CSV_FILE)
    with open(CSV_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if new_file:
            writer.writerow(["timestamp", "downloads", "views", "followers", "version"])
        writer.writerow([now, downloads, 0, followers, version])

    rows = history()
    if not rows:
        raise RuntimeError("The stats history has no usable rows")
    for theme in THEMES:
        draw(rows, version, now, theme)


if __name__ == "__main__":
    main()
