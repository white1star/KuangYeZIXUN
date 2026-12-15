import json
from datetime import datetime, timedelta

from crawler import store
from site_build.builder import build

PAGES = ["index.html", "news.html", "policy.html", "prices.html", "search.html", "hot.html"]
ASSETS = ["style.css", "hot.css", "hot.js", "app.js", "vendor/echarts.min.js"]


def seed(db):
    conn = store.connect(db)
    store.init_db(conn)
    store.upsert_source(conn, "mnr", "自然资源部", "policy", "https://example.com/p", True)
    store.upsert_source(conn, "kyb", "中国矿业报", "news", "https://example.com/n", True)
    store.upsert_source(conn, "sina", "新浪期货行情", "price", "https://example.com/f", True)
    news = {"url": "https://e.com/n1", "title": "内蒙古发现大型萤石矿", "summary": "探矿成果显著" * 20,
            "source_key": "kyb", "published_at": "2026-09-16"}
    store.insert_article(conn, news, {"board": "news", "minerals": ["萤石"], "regions": ["内蒙古"],
                                      "types": ["新矿", "市场"]}, "un1", "tn1")
    policy = {"url": "https://e.com/p1", "title": "河北省自然资源厅发布绿色矿山名录", "summary": "政策摘要",
              "source_key": "mnr", "published_at": "2026-09-15"}
    store.insert_article(conn, policy, {"board": "policy", "minerals": ["铁矿"], "regions": ["河北"],
                                        "types": ["政策"]}, "up1", "tp1")
    days = [(datetime.now() - timedelta(days=delta)).strftime("%Y-%m-%d") for delta in (2, 1, 0)]
    store.upsert_prices(conn, [
        {"commodity": "铜", "price_type": "期货", "value": 71000 + i * 100, "unit": "元/吨",
         "change": None, "change_pct": None, "price_date": day, "source_key": "sina",
         "raw_label": "", "fetched_at": store.now_iso()}
        for i, day in enumerate(days)])
    run = store.start_crawl_run(conn, "mnr")
    store.finish_crawl_run(conn, run, "ok", 2, 2)
    store.upsert_marketing_copy(conn, {
        "short_uri": "AIUEY9XuiH", "author": "老张说矿",
        "description": "磷矿价格回暖，选矿设备更新正当时。\n欢迎咨询像素智能。",
        "published_at": "2026-09-16 10:30", "cover_url": "https://e.com/cover.jpg",
        "link": "https://weixin.qq.com/sph/AIUEY9XuiH", "fetched_at": store.now_iso()})
    conn.close()


def make_site(tmp_path):
    db = tmp_path / "t.db"
    seed(db)
    out = tmp_path / "dist"
    result = build(db_path=db, out_dir=out, feedback_email="")
    return out, result


def test_build_outputs_complete(tmp_path):
    out, result = make_site(tmp_path)
    for name in PAGES + ASSETS + ["search.json", "prices.json"]:
        assert (out / name).exists(), name
    assert result["counts"]["articles"] == 2
    assert "hot" in result["counts"]
    assert result["files"]["search.json"] > 0
    assert result["files"]["prices.json"] > 0
    assert result["files"]["hot.html"] > 0
    assert not (out / "copy.html").exists()
    assert not (out / "copy_internal.html").exists()
    assert not (out / "hot").exists()


def test_pages_use_relative_assets(tmp_path):
    out, _ = make_site(tmp_path)
    index = (out / "index.html").read_text(encoding="utf-8")
    prices = (out / "prices.html").read_text(encoding="utf-8")
    for page in PAGES:
        text = (out / page).read_text(encoding="utf-8")
        assert "/static/" not in text
        assert 'href="style.css' in text
    assert 'action="search.html"' in index
    assert 'href="search.html?q=' in index
    assert 'href="news.html"' in index
    assert 'href="hot.html"' in index
    assert 'src="vendor/echarts.min.js"' in prices
    assert 'src="app.js"' in prices
    hot = (out / "hot.html").read_text(encoding="utf-8")
    assert '<link rel="stylesheet" href="hot.css' in hot
    assert 'src="hot.js' in hot
    assert 'href="prices.html"' in hot


def test_index_contains_stats_and_feedback(tmp_path):
    out, _ = make_site(tmp_path)
    index = (out / "index.html").read_text(encoding="utf-8")
    assert "构建时间" in index
    assert "今日新增" in index
    assert index.count('class="card stat-card"') == 4
    assert index.count('class="card entry-card"') == 4
    assert "选矿热榜" in index
    assert 'href="hot.html"' in index
    assert "营销文案" not in index
    assert "文案" not in index
    assert "1/3" in index
    assert "mailto:" in index
    assert "3103631561@qq.com" not in index


def test_feedback_form_rendered_when_email_configured(tmp_path):
    db = tmp_path / "t.db"
    seed(db)
    out = tmp_path / "dist"
    build(db_path=db, out_dir=out, feedback_email="3103631561@qq.com")
    index = (out / "index.html").read_text(encoding="utf-8")
    assert "formsubmit.co" in index
    assert "MzEwMzYzMTU2MUBxcS5jb20=" in index
    assert "3103631561@qq.com" not in index
    assert 'id="feedback-dialog"' in index
    assert "mailto:" not in index


def test_feedback_mailto_without_email(tmp_path):
    out, _ = make_site(tmp_path)
    index = (out / "index.html").read_text(encoding="utf-8")
    assert "mailto:" in index
    assert "formsubmit.co" not in index


def test_news_contains_seed_title(tmp_path):
    out, _ = make_site(tmp_path)
    news = (out / "news.html").read_text(encoding="utf-8")
    assert "内蒙古发现大型萤石矿" in news
    for tab in ("全部", "新矿山", "市场", "技术", "企业", "安全"):
        assert f'data-type="{tab}"' in news
    assert 'id="feed"' in news


def test_policy_contains_filters_and_seed(tmp_path):
    out, _ = make_site(tmp_path)
    policy = (out / "policy.html").read_text(encoding="utf-8")
    assert "河北省自然资源厅发布绿色矿山名录" in policy
    # 只有一个 AI 搜索框，不再有左侧分面
    assert 'id="pq"' in policy
    assert 'id="facet-panel"' not in policy
    assert 'api/ask' in policy
    payload = json.loads((out / "policy.json").read_text(encoding="utf-8"))
    assert payload["count"] == 1
    item = payload["items"][0]
    assert item["source_name"] == "自然资源部"
    assert item["regions"] == ["河北"]


def test_search_json_items(tmp_path):
    out, result = make_site(tmp_path)
    payload = json.loads((out / "search.json").read_text(encoding="utf-8"))
    assert payload["count"] == 2
    assert len(payload["items"]) == 2
    item = payload["items"][0]
    assert item["title"] == "内蒙古发现大型萤石矿"
    assert item["url"] == "https://e.com/n1"
    assert item["board"] == "news"
    assert item["source_name"] == "中国矿业报"
    assert item["minerals"] == ["萤石"]
    assert "新矿" in item["types"]
    assert len(item["summary"]) <= 60
    assert result["files"]["search.json"] == (out / "search.json").stat().st_size


def test_copy_module_removed_from_site(tmp_path):
    out, result = make_site(tmp_path)
    # 种子数据里仍有文案数据，但静态站不再生成文案页，也不出现在首页/导航
    assert not (out / "copy.html").exists()
    assert not (out / "copy_internal.html").exists()
    assert "copy.html" not in result["files"]
    assert "copies" not in result["counts"]
    index = (out / "index.html").read_text(encoding="utf-8")
    assert "营销文案" not in index
    assert "文案" not in index
    assert "磷矿价格回暖" not in index
    assert 'class="card entry-card" href="hot.html" data-kind="hot"' in index
    for page in PAGES:
        text = (out / page).read_text(encoding="utf-8")
        assert 'href="copy.html"' not in text
        assert "文案保留原文" not in text


def test_nav_and_home_use_hot_link(tmp_path):
    out, _ = make_site(tmp_path)
    for page in PAGES:
        text = (out / page).read_text(encoding="utf-8")
        assert 'href="hot.html"' in text
    hot = (out / "hot.html").read_text(encoding="utf-8")
    assert 'href="hot.html" class="active"' in hot
    index = (out / "index.html").read_text(encoding="utf-8")
    assert "选矿热榜" in index
    assert "今日 <b>0</b> 条 · 覆盖 <b>0</b> 个平台" in index


def test_build_has_no_internal_copy_flag():
    import inspect
    assert "internal" not in inspect.signature(build).parameters


def test_search_json_unaffected_by_marketing_copy(tmp_path):
    out, _ = make_site(tmp_path)
    text = (out / "search.json").read_text(encoding="utf-8")
    payload = json.loads(text)
    assert payload["count"] == 2
    assert "磷矿价格回暖" not in text


def test_prices_json_series_and_latest(tmp_path):
    out, _ = make_site(tmp_path)
    payload = json.loads((out / "prices.json").read_text(encoding="utf-8"))
    assert payload["commodities"] == ["铜"]
    assert payload["type_map"]["铜"] == ["期货"]
    futures = payload["series"]["铜"]
    assert len(futures) == 1
    entry = futures[0]
    assert entry["price_type"] == "期货"
    assert entry["main"] is True
    assert len(entry["points"]) == 3
    assert all(len(point) == 3 for point in entry["points"])
    latest = payload["latest"][0]
    assert latest["commodity"] == "铜"
    assert latest["value"] == 71200
    assert latest["unit"] == "元/吨"


def test_hot_page_built_inside_site_shell(tmp_path):
    out, result = make_site(tmp_path)
    assert (out / "hot.css").exists()
    assert (out / "hot.js").exists()
    assert not (out / "hot").exists()
    html = (out / "hot.html").read_text(encoding="utf-8")
    assert "选矿热榜" in html
    assert "今天大家在聊" in html
    assert "热议话题" in html
    assert "政策法规" not in html
    assert '<link rel="stylesheet" href="hot.css' in html
    assert 'src="hot.js' in html
    assert '<header class="site-head">' in html
    assert 'href="hot.html" class="active"' in html
    assert "hot" in result["counts"]
