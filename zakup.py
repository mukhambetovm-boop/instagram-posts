"""Бот госзакупок: ищет новые лоты на goszakup.gov.kz и шлёт подборку в Telegram.

Режимы (аргумент командной строки):
  test   — проверка: приветствие в Telegram + проверка доступа к порталу
  daily  — ежедневная подборка лотов по фильтрам из zakup_filters.json
"""
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import urllib.error

TG = os.environ["ZAKUP_TG_TOKEN"]
CHAT = os.environ.get("ZAKUP_CHAT_ID") or open("tg_chat_id.txt").read().strip()
SEARCH = "https://goszakup.gov.kz/ru/search/lots"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130 Safari/537.36"}


def send(text):
    data = urllib.parse.urlencode({"chat_id": CHAT, "text": text[:4000],
                                   "parse_mode": "HTML", "disable_web_page_preview": "true"}).encode()
    urllib.request.urlopen(f"https://api.telegram.org/bot{TG}/sendMessage", data, timeout=30).read()


def fetch(params):
    url = SEARCH + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")


def parse(page):
    """Строки таблицы результатов: номер, название, заказчик, сумма, статус, ссылка."""
    lots = []
    for row in re.findall(r"<tr>(.*?)</tr>", page, re.S):
        cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()
                 for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        link = re.search(r'href="(/ru/announce/index/\d+[^"]*)"', row)
        if len(cells) >= 5 and link:
            lots.append({"cells": cells, "url": "https://goszakup.gov.kz" + html.unescape(link.group(1))})
    return lots


def test():
    try:
        page = fetch({"filter[name]": "рукав", "count_record": "10"})
        lots = parse(page)
        send(f"Проверка портала: доступ есть, найдено строк: {len(lots)}")
        print("OK", len(lots))
        for l in lots[:3]:
            print(l["cells"], l["url"])
    except Exception as e:
        print("ERR", repr(e))
    for u in ["https://ows.goszakup.gov.kz/v3", "https://goszakup.gov.kz/ru", "https://www.goszakup.gov.kz"]:
        try:
            r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=20)
            print("REACH", u, r.status)
        except urllib.error.HTTPError as e:
            print("REACH", u, "HTTP", e.code)
        except Exception as e:
            print("NOREACH", u, repr(e))


def daily():
    if not os.path.exists("zakup_filters.json"):
        print("нет фильтров"); return
    f = json.load(open("zakup_filters.json", encoding="utf-8"))
    seen_path = "zakup_seen.json"
    seen = set(json.load(open(seen_path))) if os.path.exists(seen_path) else set()
    out = []
    for kw in f["keywords"]:
        params = {"filter[name]": kw, "count_record": "50"}
        params.update(f.get("extra_params", {}))
        for lot in parse(fetch(params)):
            if lot["url"] in seen:
                continue
            seen.add(lot["url"])
            out.append((kw, lot))
    if out:
        msg = [f"📋 <b>Новые лоты: {len(out)}</b>"]
        for kw, lot in out[:25]:
            c = lot["cells"]
            msg.append(f"\n🔎 {html.escape(kw)}\n{html.escape(' · '.join(c[1:6]))}\n{lot['url']}")
        send("\n".join(msg))
    json.dump(sorted(seen), open(seen_path, "w"))
    print("new", len(out))


if __name__ == "__main__":
    {"test": test, "daily": daily}[sys.argv[1] if len(sys.argv) > 1 else "test"]()
