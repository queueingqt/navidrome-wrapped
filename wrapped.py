#!/usr/bin/env python3
"""navidrome-wrapped: year-in-music story cards from your Navidrome play history.

Reads Navidrome's SQLite database (read-only), writes HTML cards, and renders
them to 1080x1920 PNGs with headless Chrome/Chromium when one is available.
Standard library only.
"""
import argparse, datetime, html, os, shutil, sqlite3, subprocess, sys, tempfile

CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
    "chrome", "msedge",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]
DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]

CSS = """*{margin:0;box-sizing:border-box}
body{width:1080px;height:1920px;font-family:'Helvetica Neue',Helvetica,Arial,sans-serif;color:#fff;overflow:hidden;position:relative;padding:110px 90px}
.k{font-size:34px;letter-spacing:6px;text-transform:uppercase;font-weight:700;opacity:.85}
.big{font-weight:900;letter-spacing:-4px;line-height:.9}
.foot{position:absolute;bottom:90px;left:90px;right:90px;font-size:30px;letter-spacing:4px;text-transform:uppercase;font-weight:700;opacity:.7;display:flex;justify-content:space-between}
.row{display:flex;align-items:baseline;gap:34px;margin-top:46px}
.rk{font-size:120px;font-weight:900;width:110px;letter-spacing:-6px;flex:none}
.t{font-size:58px;font-weight:800;line-height:1.05}
.s{font-size:36px;opacity:.8;margin-top:8px}
.blob{position:absolute;border-radius:50%}"""


def find_chrome(explicit):
    for c in ([explicit] if explicit else []) + CHROME_CANDIDATES:
        p = c if os.path.isabs(c) and os.path.exists(c) else shutil.which(c)
        if p:
            return p
    return None


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("db", help="path to navidrome.db (copy it together with -wal/-shm if present)")
    ap.add_argument("-o", "--out", default="wrapped", help="output directory (default: ./wrapped)")
    ap.add_argument("-u", "--user", help="Navidrome user name (default: the only/first user)")
    ap.add_argument("--year", type=int, help="calendar year to cover (default: the current year)")
    ap.add_argument("--all", action="store_true", help="cover all time instead of a single year")
    ap.add_argument("--since", help="only plays on/after YYYY-MM-DD")
    ap.add_argument("--until", help="only plays on/before YYYY-MM-DD")
    ap.add_argument("--chrome", help="path to Chrome/Chromium (auto-detected otherwise)")
    ap.add_argument("--html-only", action="store_true", help="skip PNG rendering")
    ap.add_argument("--title", default="Navidrome Wrapped", help="footer text")
    return ap.parse_args()


def local_ts(d, end=False):
    dt = datetime.datetime.combine(datetime.date.fromisoformat(d), datetime.time.max if end else datetime.time.min)
    return int(dt.timestamp())


def main():
    a = parse_args()
    if not os.path.isfile(a.db):
        sys.exit(f"database not found: {a.db}")
    # Work on a private copy so the live database (and its WAL) is never touched.
    tmp = tempfile.mkdtemp(prefix="nd-wrapped-")
    try:
        for suf in ("", "-wal", "-shm"):
            if os.path.exists(a.db + suf):
                shutil.copy(a.db + suf, os.path.join(tmp, "navidrome.db" + suf))
        con = sqlite3.connect(os.path.join(tmp, "navidrome.db"))
        q = lambda s, p=(): con.execute(s, p).fetchall()
        try:
            users = q("select id, user_name from user order by user_name")
            q("select 1 from scrobbles limit 1")
        except sqlite3.Error as e:
            sys.exit(f"this does not look like a Navidrome database with play history: {e}")
        if a.user:
            sel = [u for u in users if u[1] == a.user]
            if not sel:
                sys.exit(f"no user {a.user!r}; users: {', '.join(u[1] for u in users)}")
        else:
            sel = users[:1]
            if len(users) > 1:
                print(f"note: {len(users)} users, using {sel[0][1]!r} (pick with --user)", file=sys.stderr)
        uid = sel[0][0]

        lo, hi = 0, 2**62
        if a.year is None and not (a.all or a.since or a.until):
            a.year = datetime.date.today().year
        if a.year:
            lo, hi = local_ts(f"{a.year}-01-01"), local_ts(f"{a.year}-12-31", True)
        if a.since: lo = local_ts(a.since)
        if a.until: hi = local_ts(a.until, True)
        W = "s.user_id=? and s.submission_time between ? and ?"
        P = (uid, lo, hi)
        L = "'unixepoch','localtime'"

        n = q(f"select count(*) from scrobbles s where {W}", P)[0][0]
        if not n:
            sys.exit("no plays in that range (try --year, --all, or check the date options)")
        mins = round((q(f"select sum(m.duration) from scrobbles s join media_file m on m.id=s.media_file_id where {W}", P)[0][0] or 0) / 60)
        songs = q(f"select m.title, m.artist, count(*) c from scrobbles s join media_file m on m.id=s.media_file_id where {W} group by s.media_file_id order by c desc, m.title limit 5", P)
        artists = q(f"""select a.name, count(*) c from (select distinct s.rowid r, x.artist_id from scrobbles s
            join media_file_artists x on x.media_file_id=s.media_file_id where {W} and x.role in ('artist','albumartist')) t
            join artist a on a.id=t.artist_id group by a.id order by c desc limit 5""", P)
        nart = q(f"select count(distinct x.artist_id) from scrobbles s join media_file_artists x on x.media_file_id=s.media_file_id where {W} and x.role in ('artist','albumartist')", P)[0][0]
        albums = q(f"select m.album, m.album_artist, count(*) c from scrobbles s join media_file m on m.id=s.media_file_id where {W} group by m.album_id order by c desc limit 5", P)
        hrs = dict(q(f"select cast(strftime('%H',submission_time,{L}) as int), count(*) from scrobbles s where {W} group by 1", P))
        dows = dict(q(f"select cast(strftime('%w',submission_time,{L}) as int), count(*) from scrobbles s where {W} group by 1", P))
        days = q(f"select count(distinct date(submission_time,{L})) from scrobbles s where {W}", P)[0][0]
        bd = q(f"select date(submission_time,{L}) d, count(*) c from scrobbles s where {W} group by d order by c desc limit 1", P)[0]
        usongs = q(f"select count(distinct media_file_id) from scrobbles s where {W}", P)[0][0]
        stars = q("select count(*) from annotation where user_id=? and item_type='media_file' and starred=1", (uid,))[0][0]
        first, last = q(f"select date(min(submission_time),{L}), date(max(submission_time),{L}) from scrobbles s where {W}", P)[0]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    peak = max(hrs, key=hrs.get)
    topdow = max(dows, key=dows.get)
    fd = lambda s: datetime.date.fromisoformat(s)
    label = str(a.year) if a.year else (first[:4] if first[:4] == last[:4] else f"{first[:4]}–{last[:4]}")
    hr = lambda h: f"{(h % 12) or 12} {'AM' if h < 12 else 'PM'}"
    persona = "Night Owl" if peak < 5 else "Early Bird" if peak < 12 else "Afternoon Regular" if peak < 17 else "Evening Listener"
    e = html.escape
    os.makedirs(a.out, exist_ok=True)

    def page(name, bg, body, blobs=""):
        with open(f"{a.out}/{name}.html", "w", encoding="utf-8") as f:
            f.write(f"<!doctype html><meta charset=utf-8><style>{CSS}body{{background:{bg}}}</style><body>{blobs}{body}"
                    f"<div class=foot><span>{e(a.title)}</span><span>{e(label)}</span></div>")

    rows = lambda lst, fmt: "".join(
        f"<div class=row><div class=rk>{i+1}</div><div><div class=t>{e(fmt(x)[0])}</div><div class=s>{e(fmt(x)[1])}</div></div></div>"
        for i, x in enumerate(lst))

    page("1-intro", "linear-gradient(160deg,#1d0b4d,#7a1fa2 55%,#ff5e8a)",
         f"""<div class=k style="margin-top:120px">Your {e(label)} in music</div>
<div class=big style="font-size:300px;margin-top:80px">{mins:,}</div><div style="font-size:84px;font-weight:800;margin-top:20px">minutes listened</div>
<div style="font-size:42px;margin-top:70px;line-height:1.35;opacity:.9">{n:,} plays · {usongs:,} different songs · {nart} artists<br>across {days} days, since {fd(first).strftime('%B')} {fd(first).day}</div>""",
         '<div class=blob style="width:900px;height:900px;right:-300px;bottom:-250px;background:#ffb347;opacity:.35"></div>')
    page("2-top-songs", "linear-gradient(160deg,#0b3d2e,#139b6a 60%,#c6ff6b)",
         "<div class=k>Your top songs</div>" + rows(songs, lambda x: (x[0], f"{x[1]} · {x[2]} plays")))
    page("3-top-artists", "linear-gradient(160deg,#4d0b1d,#d12f3c 60%,#ffcf5e)",
         "<div class=k>Your top artists</div>" + rows(artists, lambda x: (x[0], f"{x[1]} plays")))
    page("4-top-albums", "linear-gradient(160deg,#0b1d4d,#2a5bd7 60%,#6be3ff)",
         "<div class=k>Your top albums</div>" + rows(albums, lambda x: (x[0], f"{x[1]} · {x[2]} plays")))
    mx = max(hrs.values())
    bars = "".join(
        f'<div style="flex:1;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;gap:10px">'
        f'<div style="width:100%;height:{max(6, int(hrs.get(h, 0) / mx * 520))}px;background:{"#fff" if h == peak else "rgba(255,255,255,.4)"};border-radius:8px 8px 0 0"></div>'
        f'<div style="font-size:22px;opacity:.7;height:26px">{h if h % 6 == 0 else ""}</div></div>' for h in range(24))
    page("5-listening-clock", "linear-gradient(160deg,#2b1055,#7597de 70%,#ffd6a5)",
         f"""<div class=k>Your listening clock</div>
<div class=big style="font-size:170px;margin-top:70px">{persona}</div>
<div style="font-size:48px;margin-top:40px;opacity:.9">You peaked around {hr(peak)}, and {DAYS[topdow]}s were your day ({dows[topdow]} plays).</div>
<div style="display:flex;gap:6px;height:580px;align-items:flex-end;margin-top:90px">{bars}</div>""")
    bdate = fd(bd[0])
    page("6-summary", "linear-gradient(160deg,#111,#3a3a3a 60%,#b8860b)",
         f"""<div class=k>Wrapped in a nutshell</div>
<div style="margin-top:90px;display:grid;grid-template-columns:1fr 1fr;gap:70px 40px">
<div><div class=s>Top song</div><div class=t>{e(songs[0][0])}</div></div>
<div><div class=s>Top artist</div><div class=t>{e(artists[0][0])}</div></div>
<div><div class=s>Top album</div><div class=t>{e(albums[0][0])}</div></div>
<div><div class=s>Biggest day</div><div class=t>{bdate.strftime('%B')} {bdate.day}</div><div class=s>{bd[1]} plays</div></div>
<div><div class=s>Minutes</div><div class=t>{mins:,}</div></div>
<div><div class=s>Starred songs</div><div class=t>{stars}</div></div></div>""")

    print(f"{n:,} plays, {fd(first)} to {fd(last)}; wrote HTML cards to {a.out}/")
    if a.html_only:
        return
    chrome = find_chrome(a.chrome)
    if not chrome:
        print("No Chrome/Chromium found: open the .html files in a browser, or pass --chrome.", file=sys.stderr)
        return
    for f in sorted(os.listdir(a.out)):
        if f.endswith(".html"):
            src = os.path.abspath(os.path.join(a.out, f))
            png = os.path.abspath(os.path.join(a.out, f[:-5] + ".png"))
            with tempfile.TemporaryDirectory() as prof:
                r = subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                                    f"--user-data-dir={prof}", "--window-size=1080,1920",
                                    f"--screenshot={png}", "file://" + src], capture_output=True)
            print(("ok   " if os.path.exists(png) else "FAIL ") + png)


if __name__ == "__main__":
    main()
