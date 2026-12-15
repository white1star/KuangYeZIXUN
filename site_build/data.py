import json
from datetime import datetime, timedelta

from crawler import store
from crawler.copy.lead import TYPE_LABELS, assess
from site_build.search import province_of

SUMMARY_CHARS = 60
SERIES_DAYS = 90
LIST_DAYS = 7

PROVINCE_NAMES = (
    "内蒙古", "黑龙江", "北京", "天津", "上海", "重庆", "河北", "山西", "辽宁", "吉林",
    "江苏", "浙江", "安徽", "福建", "江西", "山东", "河南", "湖北", "湖南", "广东",
    "广西", "海南", "四川", "贵州", "云南", "西藏", "陕西", "甘肃", "青海", "宁夏", "新疆",
)

# 标题关键词补全矿种标签：只在原文未带任何矿种标签时兜底，保守匹配避免误标
MINERAL_HINTS = (
    ("煤炭", ("煤炭", "煤矿", "煤业", "煤价", "选煤", "洗煤", "焦煤", "动力煤", "无烟煤",
              "煤层气", "煤化工", "煤田", "原煤", "电煤")),
    ("铁矿石", ("铁矿石", "铁矿", "铁精粉", "铁精矿")),
    ("铜", ("铜矿", "铜价", "铜业", "铜精矿", "电解铜", "精炼铜", "铜加工", "铜箔", "铜材",
            "铜冶炼", "铜产业", "铜金属", "废铜")),
    ("金", ("黄金", "金矿", "金价", "黄金矿", "金精矿")),
    ("铝", ("铝土矿", "电解铝", "氧化铝", "铝价", "铝业", "铝锭", "铝加工")),
    ("锂", ("锂矿", "碳酸锂", "氢氧化锂", "锂电", "锂盐", "锂辉石", "盐湖提锂", "磷酸铁锂")),
    ("稀土", ("稀土",)),
    ("萤石", ("萤石", "氟石")),
    ("磷矿", ("磷矿", "磷化工", "黄磷")),
    ("铅锌", ("铅锌", "铅精矿", "锌精矿", "锌价", "铅价", "锌业", "铅业", "锌矿", "铅矿")),
    ("钨", ("钨矿", "钨精矿", "钨价", "钨业", "钨丝")),
    ("锡", ("锡矿", "锡价", "锡业", "锡精矿", "精锡")),
    ("钼", ("钼矿", "钼价", "钼精矿", "钼业")),
    ("锑", ("锑矿", "锑价", "锑业")),
    ("锰", ("锰矿", "锰价", "锰业", "电解锰")),
    ("镍", ("镍矿", "镍价", "镍业", "电解镍")),
    ("钴", ("钴矿", "钴价", "钴业")),
    ("银", ("白银", "银矿", "银价", "白银矿")),
    ("钾", ("钾盐", "钾肥", "氯化钾")),
    ("石墨", ("石墨",)),
    ("钛", ("钛矿", "钛白粉", "海绵钛")),
    ("镁", ("镁矿", "镁价", "镁业")),
    ("石英砂", ("石英砂", "石英石", "高纯石英")),
    ("石灰石", ("石灰石", "石灰岩")),
    ("砂石", ("砂石", "机制砂", "建筑用砂", "建筑石料")),
    ("重晶石", ("重晶石",)),
    ("石膏", ("石膏",)),
    ("滑石", ("滑石",)),
    ("云母", ("云母",)),
)

POLICY_TABS = ("全部", "新矿出让", "安全", "政策文件", "行业动态", "综合")


def derive_region(title: str, source_name: str) -> str:
    """从机关名称（优先）或标题补全省级地区，用于筛选。"""
    for text in (source_name or "", title or ""):
        for name in PROVINCE_NAMES:
            if name in text:
                return name
        if "唐山" in text:
            return "唐山"
    return ""


def derive_minerals(title: str) -> list:
    title = title or ""
    return [name for name, words in MINERAL_HINTS if any(w in title for w in words)]


def policy_category(a: dict) -> str:
    """政策台账互斥大类（与前端 policyCat 保持一致）。"""
    types = set(a.get("types") or [])
    if "新矿" in types:
        return "新矿出让"
    if "安全" in types:
        return "安全"
    if "政策" in types:
        return "政策文件"
    if types & {"市场", "企业", "技术", "价格"}:
        return "行业动态"
    return "综合"


def _decode(value, fallback):
    if not value:
        return list(fallback)
    try:
        data = json.loads(value)
    except (TypeError, ValueError):
        return list(fallback)
    return data if isinstance(data, list) else list(fallback)


def load_articles(conn) -> list:
    rows = conn.execute(
        "SELECT a.title, a.url, a.summary, a.published_at, a.fetched_at, a.board, a.minerals, a.regions, a.types, "
        "(SELECT s.name FROM sources s WHERE s.key=a.source_key) AS source_name, "
        "(SELECT c.member_count FROM article_clusters c WHERE c.id=a.cluster_id) AS member_count "
        "FROM articles a WHERE a.is_primary=1 "
        "ORDER BY CASE WHEN a.published_at='' THEN substr(a.fetched_at,1,10) "
        "ELSE a.published_at END DESC, a.id DESC").fetchall()
    items = []
    for row in rows:
        published = (row["published_at"] or "").strip() or (row["fetched_at"] or "")[:16]
        minerals = _decode(row["minerals"], [])
        regions = _decode(row["regions"], [])
        source_name = row["source_name"] or ""
        if not minerals:
            minerals = derive_minerals(row["title"])
        if not regions:
            region = derive_region(row["title"], source_name)
            if region:
                regions = [region]
        items.append({
            "title": row["title"],
            "url": row["url"],
            "published_at": published,
            "summary": (row["summary"] or "").strip(),
            "source_name": source_name,
            "board": row["board"],
            "minerals": minerals,
            "regions": regions,
            "types": _decode(row["types"], []),
            "member_count": int(row["member_count"] or 1),
        })
    return items


def search_items(articles, summary_chars=SUMMARY_CHARS) -> list:
    items = []
    for a in articles:
        summary = a["summary"]
        if len(summary) > summary_chars:
            summary = summary[:summary_chars]
        item = {
            "title": a["title"],
            "url": a["url"],
            "published_at": a["published_at"],
            "source_name": a["source_name"],
            "board": a["board"],
        }
        if summary:
            item["summary"] = summary
        if a["minerals"]:
            item["minerals"] = a["minerals"]
        if a["types"]:
            item["types"] = a["types"]
        if a["regions"]:
            item["regions"] = a["regions"]
        if a["member_count"] > 1:
            item["member_count"] = a["member_count"]
        items.append(item)
    return items


def load_marketing_copies(conn) -> list:
    rows = conn.execute(
        "SELECT short_uri, author, description, transcript, published_at, cover_url, link, fetched_at "
        "FROM marketing_copy ORDER BY published_at DESC, id DESC").fetchall()
    items = []
    for row in rows:
        short_uri = (row["short_uri"] or "").strip()
        link = (row["link"] or "").strip()
        if not link and short_uri and not short_uri.startswith("file:"):
            link = "https://weixin.qq.com/sph/" + short_uri
        items.append({
            "short_uri": short_uri,
            "author": (row["author"] or "").strip(),
            "description": (row["description"] or "").strip(),
            "transcript": (row["transcript"] or "").strip(),
            "published_at": (row["published_at"] or "").strip(),
            "cover_url": (row["cover_url"] or "").strip(),
            "link": link,
        })
    return items


def marketing_stats(conn) -> dict:
    day = datetime.now().strftime("%Y-%m-%d")
    total = conn.execute("SELECT COUNT(*) c FROM marketing_copy").fetchone()["c"]
    today = conn.execute(
        "SELECT COUNT(*) c FROM marketing_copy WHERE fetched_at LIKE ?", (day + "%",)).fetchone()["c"]
    return {"today": int(today), "total": int(total)}


COPY_PLATFORM_LABELS = {
    "douyin": "抖音",
    "sph": "视频号",
    "bilibili": "B站",
    "bilibili_search": "B站",
    "weibo": "微博",
    "zhihu": "知乎",
    "wechat": "公众号",
    "toutiao": "头条",
    "baidu_news": "百度",
    "competitor": "竞品",
}

COPY_METRIC_LABELS = {
    "douyin": (("liked", "赞"), ("comment", "评"), ("share", "转"), ("collect", "藏")),
    "sph": (("like", "赞"), ("fav", "藏"), ("forward", "转"), ("comment", "评")),
    "weibo": (("liked", "赞"), ("comment", "评"), ("shared", "转")),
    "zhihu": (("voteup", "赞同"), ("comment", "评")),
    "bilibili": (("view", "播放"), ("like", "赞"), ("coin", "币"), ("fav", "藏"),
                 ("reply", "评"), ("share", "转")),
    "bilibili_search": (("view", "播放"), ("like", "赞"), ("coin", "币"), ("fav", "藏"),
                        ("reply", "评"), ("share", "转")),
}

COPY_HEAT_TIERS = ((90, "爆款", "hot"), (75, "高热", "warm"), (55, "升温", "up"), (0, "常规", "base"))


def _fmt_count(value) -> str:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return str(value or "")
    if num >= 100000000:
        text = f"{num / 100000000:.1f}".rstrip("0").rstrip(".")
        return text + "亿"
    if num >= 10000:
        text = f"{num / 10000:.1f}".rstrip("0").rstrip(".")
        return text + "万"
    return f"{int(num):,}" if num.is_integer() else f"{num:.1f}"


def _metric_text(platform: str, metrics: dict) -> str:
    labels = COPY_METRIC_LABELS.get(platform) or (("raw_heat", "热度"), ("hot_score", "站内热度"))
    parts = []
    for key, label in labels:
        value = metrics.get(key)
        if value in (None, ""):
            continue
        parts.append(f"{label} {_fmt_count(value)}")
    return " · ".join(parts)


def _heat_tier(score) -> str:
    score = int(score or 0)
    for threshold, label, _key in COPY_HEAT_TIERS:
        if score >= threshold:
            return label
    return "常规"


def _heat_key(score) -> str:
    score = int(score or 0)
    for threshold, _label, key in COPY_HEAT_TIERS:
        if score >= threshold:
            return key
    return "base"


def _copy_row(row) -> dict:
    try:
        metrics = json.loads(row["metrics"] or "{}")
    except (TypeError, ValueError):
        metrics = {}
    if not isinstance(metrics, dict):
        metrics = {}
    try:
        tags = json.loads(row["tags"] or "[]")
    except (TypeError, ValueError):
        tags = []
    platform = row["platform"] or ""
    title = (row["title"] or "").strip()
    body = (row["body"] or "").strip()
    body_kind = (row["body_kind"] or "").strip()
    is_own = bool(row["is_own"])
    has_heat = float(row["rank_score"] or 0) > 0
    lead = assess(title, body, has_heat)
    return {
        "id": row["id"],
        "key": f"{platform}:{row['external_id'] or row['id']}",
        "platform": platform,
        "platform_label": COPY_PLATFORM_LABELS.get(platform, platform or "其他"),
        "account": (row["account"] or "").strip(),
        "title": title,
        "excerpt": (row["excerpt"] or "").strip(),
        "body": body,
        "body_kind": body_kind,
        "url": (row["url"] or "").strip(),
        "cover_url": (row["cover_url"] or "").strip(),
        "published_at": (row["published_at"] or "").strip(),
        "heat_score": int(row["heat_score"] or 0),
        "heat_tier": _heat_tier(row["heat_score"]),
        "heat_key": _heat_key(row["heat_score"]),
        "rank_score": float(row["rank_score"] or 0),
        "platform_rank": row["platform_rank"],
        "platform_total": row["platform_total"],
        "metric_text": _metric_text(platform, metrics),
        "tags": tags if isinstance(tags, list) else [],
        "source_keyword": (row["source_keyword"] or "").strip(),
        "is_own": is_own,
        "lead_score": 0.0 if is_own else lead["lead_score"],
        "content_type": "own" if is_own else lead["content_type"],
        "content_type_label": "自有文案" if is_own else lead["content_type_label"],
        "ore_scope": "" if is_own else lead["ore_scope"],
        "ores": [] if is_own else lead["ores"],
        "lead_signals": [] if is_own else lead["lead_signals"],
        "is_lead": False if is_own else bool(lead["is_lead"]),
        "is_vertical": False if is_own else bool(lead["is_vertical"]),
        "is_short": body_kind == "caption",
    }


def _copy_rows(conn, sql, params=()) -> list:
    return [_copy_row(row) for row in conn.execute(sql, params).fetchall()]


COPY_USABLE_WHERE = (
    "COALESCE(is_own,0)=1 OR (body_kind<>'caption' AND length(COALESCE(body,''))>=60)"
)
COPY_RANK_WHERE = (
    "is_own=0 AND COALESCE(rank_score,0)>0 AND body_kind<>'caption' "
    "AND length(COALESCE(body,''))>=60"
)


def load_copy_rank(conn, limit=300, days=365) -> list:
    """公开页：选矿设备赛道的厂家营销文案，只取最近 N 天、按热度降序。"""
    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    rows = _copy_rows(
        conn,
        "SELECT * FROM copy_items WHERE is_own=0 "
        "AND body_kind<>'caption' AND length(COALESCE(body,''))>=60 "
        "AND COALESCE(NULLIF(published_at,''), fetched_at) >= ? "
        "ORDER BY COALESCE(rank_score,0) DESC, heat_score DESC, "
        "COALESCE(NULLIF(published_at,''), fetched_at) DESC, id DESC",
        (cutoff,),
    )
    items = [row for row in rows if row["is_vertical"]]
    return items[:int(limit)]


def load_copy_internal(conn, limit=600) -> list:
    """内部全文页：保留原文案正文，不对外构建。"""
    return _copy_rows(
        conn,
        f"SELECT * FROM copy_items WHERE COALESCE(body,'')<>'' AND ({COPY_USABLE_WHERE}) "
        "ORDER BY COALESCE(rank_score,0) DESC, COALESCE(NULLIF(published_at,''), fetched_at) DESC, "
        "id DESC LIMIT ?",
        (int(limit),),
    )


def load_copy_leads(conn, limit=2000) -> list:
    """获客可用：金属矿 + 光电/XRT/智能干选 + 有案例/痛点/指南的条目。

    不要求有互动热度：获客看的是内容能不能用，热度只作次级排序。
    """
    rows = _copy_rows(
        conn,
        "SELECT * FROM copy_items WHERE is_own=0 "
        "ORDER BY rank_score DESC, id DESC LIMIT ?",
        (int(limit),),
    )
    items = [item for item in rows if item["is_lead"]]
    items.sort(key=lambda item: (-item["lead_score"], -item["heat_score"]))
    return items


def lead_stats(items) -> dict:
    type_order = ["客户案例", "痛点钩子", "选型指南"]
    type_counts = {}
    ore_counts = {}
    for item in items:
        label = item["content_type_label"]
        type_counts[label] = type_counts.get(label, 0) + 1
        for ore in item["ores"]:
            ore_counts[ore] = ore_counts.get(ore, 0) + 1
    return {
        "count": len(items),
        "types": [{"label": label, "count": type_counts[label]}
                  for label in type_order if type_counts.get(label)],
        "ores": [{"label": label, "count": count}
                 for label, count in sorted(ore_counts.items(), key=lambda pair: (-pair[1], pair[0]))],
    }


def copy_platform_counts(items) -> list:
    counts: dict = {}
    for item in items:
        counts[item["platform"]] = counts.get(item["platform"], 0) + 1
    return [
        {"key": key, "label": COPY_PLATFORM_LABELS.get(key, key), "count": count}
        for key, count in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    ]


def copy_rank_stats(conn) -> dict:
    day = datetime.now().strftime("%Y-%m-%d")
    usable = COPY_RANK_WHERE
    row = conn.execute(
        "SELECT COUNT(*) total, "
        f"SUM(CASE WHEN {usable} THEN 1 ELSE 0 END) ranked, "
        "SUM(CASE WHEN is_own=1 THEN 1 ELSE 0 END) own, "
        "SUM(CASE WHEN fetched_at LIKE ? THEN 1 ELSE 0 END) today, "
        "MAX(fetched_at) updated "
        "FROM copy_items", (day + "%",)).fetchone()
    platforms = conn.execute(
        f"SELECT COUNT(DISTINCT platform) c FROM copy_items WHERE {usable}").fetchone()["c"]
    return {
        "total": int(row["total"] or 0),
        "ranked": int(row["ranked"] or 0),
        "own": int(row["own"] or 0),
        "today": int(row["today"] or 0),
        "platforms": int(platforms or 0),
        "updated": (row["updated"] or "")[:16],
    }


def today_stats(conn) -> dict:
    day = datetime.now().strftime("%Y-%m-%d")
    rows = conn.execute(
        "SELECT board, COUNT(*) c FROM articles WHERE fetched_at LIKE ? AND is_primary=1 GROUP BY board",
        (day + "%",)).fetchall()
    by_board = {r["board"]: r["c"] for r in rows}
    return {"total": sum(by_board.values()), "by_board": by_board}


def source_health(conn) -> tuple:
    rows = conn.execute(
        "SELECT s.key, r.status FROM sources s LEFT JOIN crawl_runs r ON r.id = "
        "(SELECT MAX(id) FROM crawl_runs WHERE source_key=s.key)").fetchall()
    ok = sum(1 for r in rows if r["status"] == "ok")
    return ok, len(rows)


def last_fetch_time(conn) -> str:
    row = conn.execute(
        "SELECT MAX(finished_at) t FROM crawl_runs WHERE id IN "
        "(SELECT MAX(id) FROM crawl_runs GROUP BY source_key)").fetchone()
    return (row["t"] or "") if row else ""


def policy_meta(articles) -> dict:
    names = set()
    regions = set()
    for a in articles:
        if a["board"] != "policy":
            continue
        if a["source_name"]:
            names.add(a["source_name"])
        for region in a["regions"]:
            regions.add(region)
    return {"sources": sorted(names), "regions": sorted(regions)}


def _change_pct(row) -> float:
    if row["change_pct"] is not None:
        return float(row["change_pct"])
    change = row["change"]
    value = row["value"]
    if change is not None and value is not None and (value - change) > 0:
        return round(change / (value - change) * 100, 2)
    return None


SPREAD_MAX_RATIO = 1.5


def _safe_spread(lo, hi, spec):
    """市场价差只在"同一品种同一规格"可信时给出。

    1) 规格没写或不详（`-`）：不同市场可能报的根本不是同一个东西（废铜普料 vs 光亮铜线），
       不给价差；
    2) 价差超过最低价的 50%：说明源站把不同口径（品位/单位/计价基准）混在一个品名下
       （实测钼酸铵 99% 同规格从 2.3 万到 39 万），也不能当地区价差。
    """
    spec = (spec or "").strip()
    if not spec or spec == "-":
        return None
    if lo is None or hi is None or lo <= 0 or hi < lo:
        return None
    if hi / lo > SPREAD_MAX_RATIO:
        return None
    return round(hi - lo, 2)


def _series(conn, cutoff) -> dict:
    """按 (品种, 类型, 市场, 规格) 分组出曲线。

    绝不把不同口径拼成一条线：过去"全部类型"是按日期取最后写入的那条，
    会出现同一天在期货价和现货价之间来回跳的假曲线。
    """
    rows = conn.execute(
        "SELECT commodity, price_type, market, spec, price_date, value, unit, "
        "ROW_NUMBER() OVER (PARTITION BY commodity, price_type, market, spec, price_date "
        "ORDER BY fetched_at DESC, id DESC) rn "
        "FROM prices WHERE price_date>=?", (cutoff,)).fetchall()
    groups: dict = {}
    for r in rows:
        if r["rn"] != 1:
            continue
        key = (r["commodity"], r["price_type"], r["market"], r["spec"])
        groups.setdefault(key, []).append([r["price_date"], r["value"], r["unit"]])
    for key in groups:
        groups[key].sort(key=lambda p: p[0])
    return groups


def prices_payload(conn, days=SERIES_DAYS) -> dict:
    today = datetime.now().strftime("%Y-%m-%d")
    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    list_cutoff = (datetime.now() - timedelta(days=LIST_DAYS - 1)).strftime("%Y-%m-%d")
    groups = _series(conn, cutoff)

    type_map: dict = {}
    market_map: dict = {}
    series: dict = {}
    for (commodity, price_type, market, spec), points in sorted(groups.items()):
        type_map.setdefault(commodity, [])
        if price_type not in type_map[commodity]:
            type_map[commodity].append(price_type)
        if market:
            market_map.setdefault(commodity, {}).setdefault(price_type, [])
            if market not in market_map[commodity][price_type]:
                market_map[commodity][price_type].append(market)
        label = price_type + (f"·{market}" if market else "")
        # 图例要短：规格只在短牌号时带上，长描述截断
        short_spec = spec if len(spec) <= 12 else (spec[:10] + "…")
        series.setdefault(commodity, []).append({
            "key": f"{price_type}|{market}|{spec}",
            "price_type": price_type,
            "market": market,
            "spec": spec,
            "label": label + (f" {short_spec}" if spec else ""),
            "points": [list(p) for p in points],
        })

    # 主曲线必须和下方「最新报价」表同口径——用户就是拿两者对比的。
    # 旧逻辑按硬编码市场名排序（"全国"在主市场表、"江苏有色"不在），会把日报里
    # 一条陈旧的"全国 102722 元/吨（无规格）"选成默认线，而报价表显示的是长江
    # 有色 20% ~3 万，于是"曲线和报价对不上"。这里改为直接取最新报价的口径。
    auth_rows = conn.execute(
        "SELECT p.commodity, p.price_type, p.market, p.spec FROM prices p JOIN "
        "(SELECT id, ROW_NUMBER() OVER (PARTITION BY commodity, price_type, market, spec "
        "ORDER BY price_date DESC, fetched_at DESC, id DESC) rn FROM prices) r "
        "ON r.id=p.id WHERE r.rn=1 AND p.price_date>=? "
        "ORDER BY p.price_date DESC, p.commodity, p.market", (list_cutoff,)).fetchall()
    authoritative = {}
    for r in auth_rows:
        authoritative.setdefault(
            (r["commodity"], r["price_type"]), (r["market"], r["spec"]))

    for commodity, entries in series.items():
        has_main = False
        for entry in entries:
            auth = authoritative.get((commodity, entry["price_type"]))
            entry["main"] = bool(auth and (entry["market"], entry["spec"]) == auth)
            has_main = has_main or entry["main"]
        if not has_main:
            # 该品种在报价窗口内没有有效报价：兜底选数据点最多、日期最新的线，
            # 并排除"全国+无规格+非元计价"这类日报混进来的脏线。
            def _rank(e):
                last = e["points"][-1] if e["points"] else []
                unit = last[2] if len(last) >= 3 else ""
                dirty = (e["market"] == "全国" and not e["spec"]
                         and unit not in ("元/吨", "元/克"))
                return (not dirty, len(e["points"]), last[0] if last else "")
            max(entries, key=_rank)["main"] = True

    latest = []
    rows = conn.execute(
        "SELECT p.*, (SELECT s.name FROM sources s WHERE s.key=p.source_key) AS source_name "
        "FROM prices p JOIN "
        "(SELECT id, ROW_NUMBER() OVER (PARTITION BY commodity, price_type, market, spec "
        "ORDER BY price_date DESC, fetched_at DESC, id DESC) rn FROM prices) r "
        "ON r.id=p.id WHERE r.rn=1 "
        "ORDER BY p.price_date DESC, p.commodity, p.market").fetchall()
    for row in rows:
        quote_date = row["price_date"]
        if not quote_date or quote_date < list_cutoff:
            continue
        carried = bool(quote_date and quote_date < today)
        latest.append({
            "commodity": row["commodity"],
            "price_type": row["price_type"],
            "market": row["market"],
            "origin": row["origin"],
            "spec": row["spec"],
            "basis": row["basis"],
            "contract": row["contract"],
            "value": row["value"],
            "unit": row["unit"],
            "change": row["change"],
            "change_pct": row["change_pct"],
            "pct": _change_pct(row),
            "price_date": quote_date,
            "quote_date": quote_date,
            "carried": carried,
            "source": row["source_name"] or row["source_key"] or "",
        })

    # 同品种同口径同规格下各市场的价差：只比"同一天真实报过价"的市场，
    # 沿用昨收的点不参与，否则一个没更新的市场会把价差拉大。
    spread: dict = {}
    fresh_date: dict = {}
    for item in latest:
        key = (item["commodity"], item["price_type"], item["spec"])
        if not item["carried"]:
            fresh_date[key] = max(fresh_date.get(key, ""), item["quote_date"])
    for item in latest:
        key = (item["commodity"], item["price_type"], item["spec"])
        if item["carried"]:
            continue
        lo, hi = spread.get(key, (None, None))
        value = item["value"]
        spread[key] = (value if lo is None else min(lo, value),
                        value if hi is None else max(hi, value))
    for item in latest:
        key = (item["commodity"], item["price_type"], item["spec"])
        lo, hi = spread.get(key, (None, None))
        item["market_low"] = lo
        item["market_high"] = hi
        item["market_spread"] = _safe_spread(lo, hi, item["spec"])
        item["market_fresh_date"] = fresh_date.get(key, "")
        spec = (item["spec"] or "").strip()
        origin = (item["origin"] or "").strip()
        # 规格 = 牌号/品位/等级（1#、A00、PB粉 62%）；产地/品牌单独展示，不混进规格
        item["spec_label"] = spec if (spec and spec != "-") else origin
        item["brief_spec"] = item["spec_label"]
        item["has_origin"] = bool(origin) and bool(spec) and spec != "-"
        item["province"] = province_of(item["market"])

    markets = sorted({m for by_type in market_map.values()
                      for lst in by_type.values() for m in lst if m})
    return {
        "generated_at": store.now_iso(),
        "days": int(days),
        "commodities": sorted(type_map.keys()),
        "type_map": type_map,
        "market_map": market_map,
        "markets": markets,
        "series": series,
        "latest": latest,
    }
