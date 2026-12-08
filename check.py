"""Alert via ntfy when Avengers: Doomsday tickets go on sale at CGV or NCC (Vietnam)."""
import gzip
import json
import os
import pathlib
import re
import sys
import time
import urllib.request

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/130 Safari/537.36"
CGV_URLS = [
    "https://www.cgv.vn/default/movies/coming-soon-1.html",
    "https://www.cgv.vn/default/movies/now-showing.html",
]
NCC_URL = "https://chieuphimquocgia.com.vn/movies"
LINKS = {
    "cgv": "https://www.cgv.vn/default/avengers-doomsday.html",
    "ncc": "https://chieuphimquocgia.com.vn/movies",
}
NAMES = {"cgv": "CGV", "ncc": "Trung tam Chieu phim Quoc gia"}
FAIL_LIMIT = 3
STATE_FILE = pathlib.Path(__file__).resolve().parent / "state.json"
NAME_RE = re.compile(r"NGÀY TẬN THẾ|DOOMSDAY", re.I)  # not "AVENGERS": avoids Endgame re-releases
NCC_FILM_RE = re.compile(r'\{"ProjectDate":"[^"]*"[^{}]*?"FilmName":"([^"]*)"')


def cgv_on_sale(html: str) -> bool:
    blocks = html.split("film-lists item")[1:]
    # match the main listing by URL, or any separate entry (early/fan screening) by title
    return any(("avengers-doomsday" in b or NAME_RE.search(b)) and "btn-booking" in b
               for b in blocks)


def ncc_on_sale(html: str) -> bool:
    text = html.replace("\\", "")
    return any(NAME_RE.search(name) for name in NCC_FILM_RE.findall(text))


def default_state() -> dict:
    return {"cgv": False, "ncc": False,
            "fails": {"cgv": 0, "ncc": 0},
            "broken_sent": {"cgv": False, "ncc": False}}


def _check(site, fetch, full):
    if site == "cgv":
        # now-showing only matters after release; check it on "full" passes to save data
        urls = CGV_URLS if full else CGV_URLS[:1]
        return any(cgv_on_sale(fetch(u)) for u in urls)
    return ncc_on_sale(fetch(NCC_URL))


def _send(notify, title, message, click) -> bool:
    try:
        notify(title, message, click)
        return True
    except Exception as e:  # offline: keep going, retry next pass
        print(f"notify failed, will retry: {e}")
        return False


def run_once(state: dict, fetch, notify, full: bool = True) -> dict:
    for site in ("cgv", "ncc"):
        if state[site]:
            continue
        try:
            on_sale = _check(site, fetch, full)
        except Exception as e:  # network error, block, timeout
            state["fails"][site] += 1
            print(f"{site}: fetch failed ({state['fails'][site]}): {e}")
            if state["fails"][site] >= FAIL_LIMIT and not state["broken_sent"][site]:
                state["broken_sent"][site] = _send(
                    notify, f"Doomsday checker broken: {NAMES[site]}",
                    f"Could not read {NAMES[site]} {FAIL_LIMIT} times in a row ({e}). "
                    "Check the site manually.", LINKS[site])
            continue
        state["fails"][site] = 0
        state["broken_sent"][site] = False
        print(f"{site}: on_sale={on_sale}")
        if on_sale:
            state[site] = _send(notify, f"DOOMSDAY TICKETS ON SALE at {NAMES[site]}!",
                                "Avengers: Ngay Tan The - ve da mo ban. Dat ngay!", LINKS[site])
    return state


def decode_body(raw: bytes, encoding) -> str:
    if encoding == "gzip":
        raw = gzip.decompress(raw)
    return raw.decode("utf-8", errors="ignore")


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept-Language": "vi,en;q=0.8", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=25) as r:
        body = decode_body(r.read(), r.headers.get("Content-Encoding"))
    if len(body) < 20000:  # block/challenge pages are tiny; real pages are 100KB+
        raise RuntimeError(f"suspiciously short page ({len(body)} bytes) from {url}")
    return body


def notify(title: str, message: str, click: str) -> None:
    topic = os.environ["NTFY_TOPIC"]
    req = urllib.request.Request(
        f"https://ntfy.sh/{topic}", data=message.encode("utf-8"), method="POST",
        headers={"Title": title, "Priority": "urgent", "Tags": "rotating_light", "Click": click})
    urllib.request.urlopen(req, timeout=20).read()
    print(f"notified: {title}")


def load_state() -> dict:
    if STATE_FILE.exists():
        return {**default_state(), **json.loads(STATE_FILE.read_text())}
    return default_state()


def main() -> None:
    if "--test-notify" in sys.argv:
        notify("Doomsday checker test", "If you see this, alerts work.", LINKS["cgv"])
        return
    run_seconds = int(os.environ.get("RUN_SECONDS", "540"))
    end = time.monotonic() + run_seconds
    state = load_state()
    n = 0
    while True:
        try:
            state = run_once(state, fetch, notify, full=(n % 5 == 0))
            STATE_FILE.write_text(json.dumps(state, indent=2) + "\n")
        except Exception as e:  # safety net: never let the loop die
            print(f"unexpected error, continuing: {e}")
        n += 1
        if (state["cgv"] and state["ncc"]) or time.monotonic() + 60 > end:
            break
        time.sleep(60)


if __name__ == "__main__":
    main()
