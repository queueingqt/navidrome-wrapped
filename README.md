# navidrome-wrapped

Year-in-music story cards (1080×1920, Spotify-Wrapped style) generated from your own
[Navidrome](https://www.navidrome.org) play history. Everything runs locally; nothing is uploaded.

Cards: minutes listened, top songs, top artists, top albums, listening clock, summary.

## Requirements

- Python 3.8+ (standard library only)
- Google Chrome or Chromium, for PNG output (without it you still get the HTML cards)
- Your Navidrome `navidrome.db` (in the server's data folder). Navidrome 0.55+, which records play history in the `scrobbles` table.

## Usage

Copy the database to the machine you'll run this on. If `navidrome.db-wal` and `navidrome.db-shm`
sit next to it, copy those too, since recent plays can live only in the WAL.

```sh
python3 wrapped.py /path/to/navidrome.db              # the current year
python3 wrapped.py navidrome.db --year 2025           # another year
python3 wrapped.py navidrome.db --all --user alice -o out
```

| Option | Meaning |
|---|---|
| `-o, --out DIR` | output directory (default `./wrapped`) |
| `-u, --user NAME` | Navidrome user (default: first user) |
| `--year N` | calendar year to cover (default: the current year) |
| `--all` | all time instead of one year |
| `--since D`, `--until D` | custom range (`YYYY-MM-DD`, your local time zone); replaces the year default |
| `--chrome PATH` | Chrome/Chromium binary if auto-detection fails |
| `--html-only` | skip PNG rendering |
| `--title TEXT` | footer text (default "Navidrome Wrapped") |

The tool works on a temporary copy of the database and never writes to the original.

## Notes

- Navidrome only has play history from when it started recording plays (version 0.55), so older listening is not counted.
- Plays are counted per scrobble; artist totals count a play for every credited artist on a track.
- Cards have no album art and no genre data. Customise the look by editing the CSS and gradients in `wrapped.py`.

## License

MIT
