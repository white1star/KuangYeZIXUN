"""文案热度：先把各平台互动量换算成同平台百分位，再乘平台权重。

不直接拿点赞数跨平台比：抖音 1 万赞和知乎 1 万赞不是一回事。
同平台内用百分位，跨平台用权重，页面上同时保留原始互动数据。
"""
import json
import re
from datetime import datetime, timedelta

PLATFORM_LABELS = {
    "douyin": "抖音",
    "sph": "视频号",
    "bilibili_search": "B站",
    "bilibili": "B站",
    "weibo": "微博",
    "zhihu": "知乎",
    "wechat": "公众号",
    "toutiao": "头条",
    "baidu_news": "百度",
    "competitor": "竞品",
}

PLATFORM_WEIGHTS = {
    "douyin": 1.0,
    "sph": 1.0,
    "bilibili_search": 0.9,
    "bilibili": 0.9,
    "weibo": 0.8,
    "zhihu": 0.7,
    "wechat": 0.65,
    "toutiao": 0.6,
    "baidu_news": 0.55,
    "competitor": 0.6,
}

_COUNT_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*([万亿wWkK]?)\s*\+?\s*$")


def parse_count(value) -> float:
    """把 1234 / '1.2万' / '3.4w' / '1,234' 统一成数值。"""
    if value is None or value == "":
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", "")
    m = _COUNT_RE.match(text)
    if not m:
        # "4282" 这类混在文案里的数字，能转就转
        try:
            return float(text)
        except ValueError:
            return 0.0
    num = float(m.group(1))
    unit = m.group(2).lower()
    if unit in ("万", "w"):
        num *= 10000
    elif unit == "亿":
        num *= 100000000
    elif unit == "k":
        num *= 1000
    return num


def engagement_for(platform: str, metrics: dict) -> float | None:
    """按平台把互动指标合成一个可排序的原始热度值。"""
    m = metrics or {}
    if platform == "douyin":
        return (parse_count(m.get("liked")) + 3 * parse_count(m.get("comment"))
                + 5 * parse_count(m.get("share")) + 2 * parse_count(m.get("collect")))
    if platform == "sph":
        return (parse_count(m.get("like")) + 3 * parse_count(m.get("fav"))
                + 5 * parse_count(m.get("forward")) + 3 * parse_count(m.get("comment")))
    if platform in ("bilibili", "bilibili_search"):
        if any(k in m for k in ("view", "like", "coin", "fav", "reply", "share", "danmaku")):
            return (0.1 * parse_count(m.get("view")) + parse_count(m.get("like"))
                    + 2 * parse_count(m.get("coin")) + 3 * parse_count(m.get("fav"))
                    + 3 * parse_count(m.get("reply")) + 4 * parse_count(m.get("share"))
                    + 0.5 * parse_count(m.get("danmaku")))
        return parse_count(m.get("raw_heat")) or None
    if platform == "weibo":
        return (parse_count(m.get("liked")) + 3 * parse_count(m.get("comment"))
                + 5 * parse_count(m.get("shared")))
    if platform == "zhihu":
        return parse_count(m.get("voteup")) + 3 * parse_count(m.get("comment"))
    raw = parse_count(m.get("raw_heat"))
    return raw or None


def recompute_heat(conn, days: int = 730) -> dict:
    """重算近 N 天热度。无互动数据的条目保持 heat_score=NULL。

    默认两年：社媒搜索会带出不少旧的高赞内容，按 90 天算会把大部分可参考文案丢掉。
    """
    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    conn.execute(
        "UPDATE copy_items SET heat_score=NULL, rank_score=0, "
        "platform_rank=NULL, platform_total=NULL")
    rows = conn.execute(
        "SELECT id, platform, engagement FROM copy_items "
        "WHERE engagement IS NOT NULL AND engagement>0 "
        "AND COALESCE(NULLIF(published_at,''), fetched_at)>=?",
        (cutoff,),
    ).fetchall()
    groups: dict = {}
    for row in rows:
        groups.setdefault(row["platform"], []).append(row)
    updated = 0
    for platform, items in groups.items():
        items.sort(key=lambda r: float(r["engagement"] or 0), reverse=True)
        total = len(items)
        weight = PLATFORM_WEIGHTS.get(platform, 0.6)
        updates = []
        for rank, row in enumerate(items, 1):
            percentile = 1.0 if total == 1 else 1.0 - (rank - 1) / (total - 1)
            # 同平台最后一名也给 1 分：有互动数据就该进榜，只是排在后面
            heat = max(1, int(round(percentile * 100)))
            updates.append((heat, round(heat * weight, 2), rank, total, row["id"]))
        conn.executemany(
            "UPDATE copy_items SET heat_score=?, rank_score=?, platform_rank=?, "
            "platform_total=? WHERE id=?", updates)
        updated += total
    conn.commit()
    return {"ranked": updated, "platforms": {k: len(v) for k, v in groups.items()},
            "days": days}


def metrics_json(**kwargs) -> str:
    return json.dumps({k: v for k, v in kwargs.items() if v not in (None, "")},
                      ensure_ascii=False)
