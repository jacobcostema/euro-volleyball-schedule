# European Volleyball Schedule

Daily match schedule for professional volleyball in Italy, Poland, Turkey, France and the CEV club cups, with links to watch.

- `docs/` is the website (plain HTML, CSS and JavaScript), served by GitHub Pages.
- `scripts/collect.py` rebuilds `docs/data/matches.json`. It needs only Python 3.9+. Run `python3 scripts/collect.py`.
- `.github/workflows/update.yml` runs the collector twice a day.

If a source fails or returns far fewer matches than before, its previous matches are kept and the error is recorded under `sources` in the JSON.

Fixtures for the Italian women's league, CEV Cup and Challenge Cup come from Wikipedia (CC BY-SA 4.0). Germany is not covered because its league site refuses automated access.
