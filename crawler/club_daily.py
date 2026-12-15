"""矿业俱乐部「价格 | M月D日金属、非金属矿产品报价」解析。

文章由 4 张 HTML 表组成（金属/贵金属/小金属、矿产品、非金属、萤石），
这里按表结构解析，不依赖文章排版顺序。价格区间取中值，涨跌保留原文。
"""
import html as html_lib
import re
from datetime import date, datetime, timedelta, timezone

import requests
from bs4 import BeautifulSoup

PLACES = (
    "内蒙古", "黑龙江", "上海", "北京", "天津", "重庆", "河北", "山西", "辽宁", "吉林",
    "江苏", "浙江", "安徽", "福建", "江西", "山东", "河南", "湖北", "湖南", "广东",
    "广西", "海南", "四川", "贵州", "云南", "西藏", "陕西", "甘肃", "青海", "宁夏",
    "新疆", "香港", "澳门", "台湾",
)

NUM_RANGE = re.compile(r"(-?\d+(?:\.\d+)?)\s*(?:[-~—至]\s*(-?\d+(?:\.\d+)?))?")
UNIT_RE = re.compile(r"[（(]([^()（）]*元/[^()（）]*)[)）]")
HAS_NUM = re.compile(r"-?\d+(?:\.\d+)?")

UNIT_ALIASES = {"元/t": "元/吨", "元/T": "元/吨", "元/ 克": "元/克"}


def _text(node) -> str:
    return re.sub(r"\s+", " ", (node.get_text(" ", strip=True) if node else "")).replace("\xa0", " ").strip()


def _clean_spec(value: str) -> str:
    s = (value or "").replace("\xa0", " ").strip()
    if s in ("/", "／", "-", "—", "－"):
        return ""
    s = re.sub(r"\s*#\s*", "#", s)
    s = re.sub(r"(?<=[A-Za-z])\s+(?=\d)", "", s)
    s = re.sub(r"(?<=\d)\s+(?=[A-Za-z])", "", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def _unit(value: str) -> str:
    u = re.sub(r"\s+", "", value or "")
    u = u.replace("／", "/")
    for old, new in UNIT_ALIASES.items():
        u = u.replace(old, new)
    u = re.sub(r"/t$", "/吨", u, flags=re.I)
    return u


def _price(text: str, default_unit: str):
    text = (text or "").replace(",", "").replace("，", "")
    m = NUM_RANGE.search(text)
    if not m:
        return None
    lo = float(m.group(1))
    hi = float(m.group(2)) if m.group(2) else lo
    if lo <= 0 or hi < lo:
        return None
    unit = _unit(text[m.end():]) or default_unit
    return round((lo + hi) / 2, 4), unit


def _change(text: str):
    m = HAS_NUM.search((text or "").replace(",", ""))
    return float(m.group(0)) if m else None


def _take_place(text: str):
    for place in PLACES:
        if place in (text or ""):
            return place, (text or "").replace(place, "").strip()
    return "", (text or "").strip()


def _expand(table):
    """展开 rowspan/colspan，得到规整的二维表。"""
    spans = {}
    grid = []
    for tr in table.select("tr"):
        cells = iter(tr.select("td,th"))
        row = []
        col = 0
        while True:
            if col in spans:
                value, left = spans[col]
                row.append(value)
                if left <= 1:
                    del spans[col]
                else:
                    spans[col] = (value, left - 1)
                col += 1
                continue
            try:
                cell = next(cells)
            except StopIteration:
                while col in spans:
                    value, left = spans[col]
                    row.append(value)
                    if left <= 1:
                        del spans[col]
                    else:
                        spans[col] = (value, left - 1)
                    col += 1
                break
            value = _text(cell)
            row.append(value)
            rowspan = int(cell.get("rowspan", 1) or 1)
            colspan = int(cell.get("colspan", 1) or 1)
            if rowspan > 1:
                spans[col] = (value, rowspan - 1)
            for _ in range(1, colspan):
                row.append(value)
                col += 1
            col += 1
        if row:
            grid.append(row)
    return grid


def _price_date(soup, page: str):
    title_node = soup.select_one("#activity-name") or soup.select_one("meta[property='og:title']")
    title = ""
    if title_node is not None:
        title = (title_node.get("content") if title_node.name == "meta"
                 else title_node.get_text(" ", strip=True)) or ""
    if not title and soup.title is not None:
        title = soup.title.get_text(" ", strip=True) or ""
    ct = re.search(r'var ct\s*=\s*"(\d+)"', page or "")
    if ct:
        now = datetime.fromtimestamp(int(ct.group(1)), tz=timezone(timedelta(hours=8)))
    else:
        now = datetime.now(tz=timezone(timedelta(hours=8)))
    m = re.search(r"(\d{1,2})月(\d{1,2})日", title)
    if not m:
        return now.date().isoformat()
    month, day = int(m.group(1)), int(m.group(2))
    try:
        d = now.date().replace(year=now.year, month=month, day=day)
    except ValueError:
        return now.date().isoformat()
    if d > now.date() + timedelta(days=1):
        try:
            d = d.replace(year=d.year - 1)
        except ValueError:
            pass
    return d.isoformat()


def _row(commodity, spec, origin, price_text, change_text, default_unit,
         cfg, price_date, basis=""):
    parsed = _price(price_text, default_unit)
    if not parsed:
        return None
    value, unit = parsed
    spec = _clean_spec(spec)
    origin = (origin or "").strip()
    market = ""
    if origin:
        place, rest = _take_place(origin)
        if place:
            market = place
            origin = "" if not rest else rest
    if spec:
        place, rest = _take_place(spec)
        if place:
            market = market or place
            spec = rest.strip()
    if not unit:
        unit = default_unit
    if not unit:
        return None
    return {
        "commodity": (commodity or "").strip(),
        "price_type": cfg.get("price_type", "现货"),
        "value": value,
        "unit": unit,
        "change": _change(change_text) if change_text is not None else None,
        "change_pct": None,
        "price_date": price_date,
        "source_key": cfg["key"],
        "raw_label": " ".join(x for x in (commodity, spec, origin, price_text) if x)[:120],
        "market": market,
        "origin": origin,
        "spec": spec,
        "basis": basis,
        "contract": "",
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def _looks_like_place(value: str) -> bool:
    text = (value or "").strip()
    return bool(text) and len(text) <= 6 and any(text == p or text.startswith(p) for p in PLACES)


def parse(text: str, cfg: dict) -> list:
    page = text or ""
    if "js_content" not in page and not page.lstrip().startswith("<"):
        return []
    # 新浪镜像会把部分表格单元格包在 <!--article_adlist[...]article_adlist--> 里，
    # BeautifulSoup 会把注释内容丢掉；解析前先还原成普通表格。
    if "article_adlist[" in page:
        page = re.sub(r"<!--article_adlist\[", "", page)
        page = re.sub(r"\]article_adlist-->", "", page)
    soup = BeautifulSoup(page, "lxml")
    content = soup.select_one("#js_content") or soup.select_one("#artibody") or soup
    price_date = _price_date(soup, page)
    out = []
    tables = content.select("table") or soup.select("table")
    for table in tables:
        rows = _expand(table)
        if not rows:
            continue
        default_unit = ""
        kind = ""
        for row in rows:
            joined = " ".join(row)
            if not joined.strip():
                continue
            if len(set(row)) == 1:
                heading = row[0].strip()
                # “非金属报价”里也包含“金属报价”，必须先判断非金属
                if "非金属报价" in heading or heading == "萤石":
                    kind = "nonmetal"
                elif "矿产品报价" in heading:
                    kind = "ore"
                elif "金属报价" in heading:
                    kind = "metal"
                continue
            if row[0] in ("品名", "属性"):
                m = UNIT_RE.search(joined)
                if m:
                    default_unit = _unit(m.group(1))
                continue
            if kind == "metal":
                if len(row) < 3:
                    continue
                if len(row) >= 4 and row[0] == row[1]:
                    name, spec, price_text, change_text = row[0], "", row[2], row[3]
                elif len(row) >= 4:
                    name, spec, price_text, change_text = row[0], row[1], row[2], row[3]
                else:
                    name, spec, price_text, change_text = row[0], "", row[1], row[2]
                item = _row(name, spec, "", price_text, change_text,
                            default_unit, cfg, price_date)
            elif kind == "ore":
                if len(row) >= 4:
                    name, spec, origin, price_text = row[0], row[1], row[2], row[3]
                elif len(row) == 3:
                    name, price_text = row[0], row[2]
                    if _looks_like_place(row[1]):
                        spec, origin = "", row[1]
                    else:
                        spec, origin = row[1], ""
                elif len(row) == 2:
                    name, spec, origin, price_text = row[0], "", "", row[1]
                else:
                    continue
                item = _row(name, spec, origin, price_text, None,
                            default_unit, cfg, price_date,
                            basis="FOB" if "FOB" in joined else "")
            elif kind == "nonmetal":
                if len(row) < 4:
                    continue
                spec = row[1] if len(row) > 1 else ""
                origin = row[2] if len(row) > 2 else ""
                price_text = row[3] if len(row) > 3 else ""
                remark = row[4] if len(row) > 4 else ""
                basis = remark if remark in ("出厂价", "市场价") else ""
                item = _row(row[0], spec, origin, price_text, None,
                            default_unit or "元/吨", cfg, price_date, basis=basis)
            else:
                continue
            if item and item["commodity"]:
                out.append(item)

    exclude = {str(x).strip() for x in (cfg.get("exclude_commodities") or [])}
    seen = set()
    uniq = []
    for item in out:
        if item["commodity"] in exclude:
            continue
        key = (item["commodity"], item["market"], item["origin"],
               item["spec"], item["basis"], item["unit"])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(item)
    return uniq


SINA_SEARCH = "https://search.sina.com.cn/api/news"
SINA_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def _strip_tags(value: str) -> str:
    text = re.sub(r"<[^>]+>", "", value or "")
    return re.sub(r"\s+", " ", html_lib.unescape(text)).strip()


def discover_sina(conf: dict, timeout: int = 25):
    """从新浪搜索找当天（或最近）的矿业俱乐部日报镜像。

    搜狗微信搜索会封机房/批量请求；矿业俱乐部日报每天同步到新浪（表格结构完整），
    所以这里改用新浪站内搜索 API 发现文章，解析仍复用 club_daily.parse。
    """
    query = conf.get("sina_query") or conf.get("query") or "金属、非金属矿产品报价"
    pattern = re.compile(conf.get("sina_title_regex") or conf.get("title_regex") or
                         r"^价格\s*\|\s*(\d{1,2})月(\d{1,2})日金属、非金属矿产品报价$")
    max_age = int(conf.get("max_age_days", 9))
    today = date.today()
    best = None
    for page in (1, 2, 3):
        resp = requests.get(SINA_SEARCH, params={
            "q": query, "tp": "news", "sort": "0", "page": page,
            "size": 50, "from": "search_",
        }, timeout=timeout, headers={
            "User-Agent": SINA_UA,
            "Referer": "https://search.sina.com.cn/",
        })
        resp.raise_for_status()
        items = ((resp.json().get("data") or {}).get("list")) or []
        if not items:
            break
        for it in items:
            title = _strip_tags(it.get("title") or "")
            m = pattern.search(title)
            if not m:
                continue
            month, day = int(m.group(1)), int(m.group(2))
            try:
                day_date = date(today.year, month, day)
            except ValueError:
                continue
            if day_date > today + timedelta(days=1):
                day_date = day_date.replace(year=day_date.year - 1)
            age = (today - day_date).days
            if age > max_age or age < -1:
                continue
            url = (it.get("url") or "").split("?from=")[0].strip()
            if not url.startswith("http"):
                continue
            stamp = str(it.get("ctime") or "")
            score = (day_date.isoformat(), stamp)
            if best is None or score > best[0]:
                best = (score, url, title)
    if best is None:
        raise RuntimeError("新浪搜索里没有找到矿业俱乐部矿产品报价文章")
    return best[1], best[2]
