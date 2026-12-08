# Doomsday ticket alert

Checks CGV and Trung tâm Chiếu phim Quốc gia about every minute (GitHub Actions, every 10 min × ~9 checks)
and sends an ntfy push when Avengers: Doomsday (Ngày Tận Thế) tickets go on sale.

- Alert channel: repo secret `NTFY_TOPIC`. Test: `NTFY_TOPIC=... python check.py --test-notify`
- Tests: `python -m unittest discover -s tests`
- Stop it: Actions tab → doomsday-check → "Disable workflow".
