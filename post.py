import html
import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

URL = "https://www.zoe.com.ua/outage/"
KYIV = ZoneInfo("Europe/Kyiv")
STATE = Path("state.json")
GROUPS = [f"{a}.{b}" for a in range(1, 7) for b in (1, 2)]
MONTHS = ["СІЧНЯ", "ЛЮТОГО", "БЕРЕЗНЯ", "КВІТНЯ", "ТРАВНЯ", "ЧЕРВНЯ",
          "ЛИПНЯ", "СЕРПНЯ", "ВЕРЕСНЯ", "ЖОВТНЯ", "ЛИСТОПАДА", "ГРУДНЯ"]
HEADING = re.compile(
    r"(?:ГПВ НА (\d{1,2}) ([А-ЯІЇЄ]+)|(\d{1,2}) ([А-ЯІЇЄ]+) ПО ЗАПОРІЗЬКІЙ ОБЛАСТІ ДІЯТИМУТЬ ГПВ)")
TIME = r"\d{1,2}:\d{2}\s*[–—-]\s*\d{1,2}:\d{2}"
LINE = re.compile(rf"(?<![\d.])([1-6]\.[12])\s*:?\s*({TIME}(?:\s*[,;]\s*{TIME})*)")


def download():
    request = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=30) as r:
        page = r.read().decode("utf-8", "replace")
    page = re.sub(r"(?s)<(script|style).*?</\1>", " ", page)
    text = html.unescape(re.sub(r"<[^>]+>", " ", page))
    return re.sub(r"\s+", " ", text)


def parse(text, today):
    """Повертає {дата: (графік, час оновлення)}. Перший блок на сторінці найновіший."""
    heads = list(HEADING.finditer(text))
    if not heads:
        raise RuntimeError("На сторінці не знайдено жодного графіка")
    result = {}
    for i, m in enumerate(heads):
        day, month = m.group(1) or m.group(3), m.group(2) or m.group(4)
        if month not in MONTHS:
            continue
        number = MONTHS.index(month) + 1
        year = today.year + (today.month == 12 and number == 1)
        date = today.replace(year=year, month=number, day=int(day))
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        block = text[m.start():end]
        groups = {}
        for g, times in LINE.findall(block):
            groups.setdefault(g, re.findall(TIME, times))
        if date in result or not groups:
            continue
        updated = re.search(r"оновлено (\d{1,2}:\d{2})", block)
        result[date] = (build(groups), updated.group(1) if updated else "невідомо")
    return result


def build(groups):
    lines = []
    for g in GROUPS:
        times = [re.sub(r"\s*[–—-]\s*", "–", t) for t in groups.get(g, [])]
        lines.append(f"{g}: " + ("🔴 " + ", ".join(times) if times else "на сайті часу не вказано"))
    return "\n\n".join(lines)


def send(text):
    body = urllib.parse.urlencode({"chat_id": os.environ["CHANNEL"], "text": text}).encode()
    api = f"https://api.telegram.org/bot{os.environ['BOT_TOKEN']}/sendMessage"
    urllib.request.urlopen(api, data=body, timeout=30)


def main():
    today = datetime.now(KYIV).date()
    schedules = parse(download(), today)
    old = json.loads(STATE.read_text()) if STATE.exists() else {}
    wanted = {today: "сьогодні", today + timedelta(days=1): "завтра"}

    for date, label in wanted.items():
        if date not in schedules:
            continue
        schedule, updated = schedules[date]
        previous = old.get(str(date))
        if previous == schedule:
            continue
        title = "Зміни в графіку" if previous else "Графік відключень"
        send(f"⚡ {title} на {label}, {date:%d.%m}\n\n{schedule}\n\nОновлено: {updated}")
        old[str(date)] = schedule
        keep = {str(d) for d in wanted}
        STATE.write_text(json.dumps({k: v for k, v in old.items() if k in keep}, ensure_ascii=False))


if __name__ == "__main__":
    main()
