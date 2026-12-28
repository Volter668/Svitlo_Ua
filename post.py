import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

URL = "https://github.com/milkmann/gpv-zoe-zaporizhzhia/raw/main/data/Zaporizhzhiaoblenergo.json"
KYIV = ZoneInfo("Europe/Kyiv")
STATE = Path("state.json")
GROUPS = [f"{a}.{b}" for a in range(1, 7) for b in (1, 2)]


def hhmm(half):
    return f"{half // 2:02d}:{half % 2 * 30:02d}"


def intervals(hours, full, first, second):
    halves = []
    for h in range(1, 25):  # "1" = 00:00–01:00
        s = hours.get(str(h), "yes")
        halves += [s in (full, first), s in (full, second)]
    result, begin = [], None
    for i, off in enumerate(halves + [False]):
        if off and begin is None:
            begin = i
        elif not off and begin is not None:
            result.append(f"{hhmm(begin)}–{hhmm(i)}")
            begin = None
    return result


def build(groups):
    lines = []
    for g in GROUPS:
        hours = groups.get(f"GPV{g}")
        if not hours:
            lines.append(f"{g}: нет данных")
            continue
        off = intervals(hours, "no", "first", "second")
        maybe = intervals(hours, "maybe", "mfirst", "msecond")
        parts = []
        if off:
            parts.append("🔴 " + ", ".join(off))
        if maybe:
            parts.append("🟡 возможно " + ", ".join(maybe))
        lines.append(f"{g}: " + ("; ".join(parts) or "✅ без отключений"))
    return "\n\n".join(lines)


def send(text):
    body = urllib.parse.urlencode({"chat_id": os.environ["CHANNEL"], "text": text}).encode()
    api = f"https://api.telegram.org/bot{os.environ['BOT_TOKEN']}/sendMessage"
    urllib.request.urlopen(api, data=body, timeout=30)


def main():
    with urllib.request.urlopen(URL, timeout=30) as r:
        fact = json.load(r)["fact"]
    old = json.loads(STATE.read_text()) if STATE.exists() else {}
    today = datetime.now(KYIV).date()
    wanted = {today: "сегодня", today + timedelta(days=1): "завтра"}

    for ts, groups in sorted(fact["data"].items(), key=lambda x: int(x[0])):
        date = datetime.fromtimestamp(int(ts), KYIV).date()
        if date not in wanted:
            continue
        schedule = build(groups)
        previous = old.get(str(date))
        if previous == schedule:
            continue
        title = "Изменения в графике" if previous else "График отключений"
        send(f"⚡ {title} на {wanted[date]}, {date:%d.%m}\n\n{schedule}\n\n"
             f"Обновлено: {fact.get('update', 'неизвестно')}")
        old[str(date)] = schedule
        keep = {str(d) for d in wanted}
        STATE.write_text(json.dumps({k: v for k, v in old.items() if k in keep}, ensure_ascii=False))


if __name__ == "__main__":
    main()
