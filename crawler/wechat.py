"""微信文章通道：搜狗发现 → 真实链接 → 正文按行。

公众号没有公开的文章列表，搜狗微信是唯一稳定的入口；
一天一次抓取，量很小，不会触发验证码。
"""
import html as html_lib
import json
import os
import re
import shutil
import subprocess
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

from crawler.fetch import DEFAULT_UA, fetch
from crawler.parse import ParsedItem

BASE = "https://weixin.sogou.com"
ITEM_RE = re.compile(r'<li id="sogou_vr_11002601_box_\d+".*?</li>', re.S)
TITLE_RE = re.compile(r'<h3>\s*<a[^>]*href="(/link\?url=[^"]+)"[^>]*>(.*?)</a>', re.S)
ACCOUNT_RE = re.compile(r'<span class="all-time-y2">(.*?)</span>')
TIME_RE = re.compile(r"timeConvert\('(\d+)'\)")
CONTENT_URL_RE = re.compile(r"content_url:\s*'([^']+)'")


def _clean(s):
    s = html_lib.unescape(re.sub(r"<[^>]+>", "", s or ""))
    return re.sub(r"\s+", " ", s).strip()


def search_items(page):
    out = []
    for block in ITEM_RE.findall(page or ""):
        m = TITLE_RE.search(block)
        if not m:
            continue
        acc = ACCOUNT_RE.search(block)
        ts = TIME_RE.search(block)
        out.append({
            "href": m.group(1),
            "title": _clean(m.group(2)),
            "account": _clean(acc.group(1)) if acc else "",
            "ts": int(ts.group(1)) if ts else 0,
        })
    return out


def pick(items, account="", keyword="", max_age_days=7, today=None, keywords=None):
    """挑一篇符合公众号/关键词的最新文章。"""
    today = today or date.today()
    wanted = [k for k in (keywords or ([keyword] if keyword else [])) if k]
    best = None
    for it in items:
        if account and it["account"] != account:
            continue
        if wanted and not any(k in it["title"] for k in wanted):
            continue
        if keyword and keyword not in it["title"]:
            continue
        if it["ts"]:
            age = (today - date.fromtimestamp(it["ts"])).days
            if age > max_age_days:
                continue
        if best is None or it["ts"] > best["ts"]:
            best = it
    return best


def content_url(page):
    """分享页 convert_appmsg_link 里的真实文章地址（还原 HTML 转义）。"""
    m = CONTENT_URL_RE.search(page or "")
    if not m:
        return ""
    url = (m.group(1).replace("\\x26amp;", "&")
           .replace("&amp;", "&").replace("\\x26", "&"))
    return url if url.startswith("http") else ""


def follow_share(sess, url, timeout=25):
    """微信分享页没有正文，转到 content_url 指向的真实文章。"""
    r = fetch(url, session=sess, timeout=timeout, retries=1)
    text = r.text or ""
    if r.ok and ('id="js_content"' in text or "rich_media_content" in text):
        return url
    return content_url(text) or url


def resolve(sess, href, timeout=25):
    """搜狗跳转链接 → mp.weixin.qq.com 真实文章链接。"""
    r = fetch(BASE + href, referer=BASE + "/weixin", session=sess, timeout=timeout, retries=1)
    if not r.ok:
        raise RuntimeError(f"搜狗跳转失败：{r.error or r.status}")
    url = "".join(re.findall(r"url \+= '(.*?)'", r.text)).replace("@", "")
    if not url:
        m = re.search(r'window\.location\.href\s*=\s*"([^"]+)"', r.text)
        url = m.group(1) if m else ""
    if not url.startswith("http"):
        raise RuntimeError("没拿到微信文章真实链接")
    return follow_share(sess, url, timeout)


def _unescape_url(value: str) -> str:
    return (value.replace(r"\x26amp;", "&").replace("&amp;", "&")
            .replace(r"\x26", "&").replace(r"\x3d", "="))


def _stable_url(page: str) -> str:
    """尽量取稳定的原文地址，避免 Sogou 签名链接每次抓取都变。

    优先级：转载原文 > 带 sn 的公众号永久链接 > 空。
    """
    reprint = re.search(r"reprint_url\s*:\s*['\"]([^'\"]+)['\"]", page or "")
    if reprint:
        url = _unescape_url(reprint.group(1))
        if url.startswith("http"):
            return url
    biz = re.search(r'var biz\s*=\s*"([^"]*)"', page or "")
    mid = re.search(r'var mid\s*=\s*"([^"]*)"', page or "")
    idx = re.search(r'var idx\s*=\s*"([^"]*)"', page or "")
    sn = re.search(r'var sn\s*=\s*"([^"]*)"', page or "")
    if biz and mid and idx and sn and sn.group(1):
        return ("https://mp.weixin.qq.com/s?__biz=" + quote(biz.group(1), safe="") +
                "&mid=" + quote(mid.group(1), safe="") +
                "&idx=" + quote(idx.group(1), safe="") +
                "&sn=" + quote(sn.group(1), safe=""))
    return ""


def parse_article(page: str, fallback_url: str, summary_max_chars: int = 200) -> ParsedItem:
    """把一篇公众号文章解析成单条新闻。

    与列表页不同，这里直接取 WeChat 文章页的标题/正文/发布时间。
    链接优先用稳定的原文地址；没有稳定地址时才退回抓取时的签名链接，
    并追加固定 wxkey，保证同一篇文章重复抓取时 URL 哈希不变。
    """
    soup = BeautifulSoup(page or "", "lxml")
    title_node = soup.select_one("#activity-name") or soup.select_one("meta[property='og:title']")
    if title_node is None:
        raise RuntimeError("微信文章没有找到标题")
    title = (title_node.get("content") if title_node.name == "meta"
             else title_node.get_text(" ", strip=True)) or ""
    title = re.sub(r"\s+", " ", title).strip()
    if not title:
        raise RuntimeError("微信文章标题为空")

    content = soup.select_one("#js_content")
    if content is None:
        raise RuntimeError("微信文章没有找到正文 js_content")
    summary = re.sub(r"\s+", " ", content.get_text(" ", strip=True)).strip()
    if summary_max_chars and len(summary) > summary_max_chars:
        summary = summary[: max(0, summary_max_chars - 1)].rstrip() + "…"

    published = ""
    ct = re.search(r'var ct\s*=\s*"(\d+)"', page or "")
    if ct:
        dt = datetime.fromtimestamp(int(ct.group(1)), tz=timezone(timedelta(hours=8)))
        published = dt.strftime("%Y-%m-%d %H:%M")
    else:
        pub_node = soup.select_one("#publish_time")
        if pub_node is not None:
            published = pub_node.get_text(" ", strip=True)

    stable = _stable_url(page)
    url = stable or fallback_url
    if not stable and url:
        biz = re.search(r'var biz\s*=\s*"([^"]*)"', page or "")
        mid = re.search(r'var mid\s*=\s*"([^"]*)"', page or "")
        idx = re.search(r'var idx\s*=\s*"([^"]*)"', page or "")
        if biz and mid and idx:
            key = f"{biz.group(1)}-{mid.group(1)}-{idx.group(1)}"
            sep = "&" if "?" in url else "?"
            url = url + sep + "wxkey=" + quote(key, safe="")
    return ParsedItem(title=title, url=url, published_at=published, summary=summary)


def article_lines(page):
    """正文（js_content）→ 行。"""
    m = re.search(r'id="js_content"[^>]*>(.*?)(?:</div>\s*</div>|<script)', page or "", re.S)
    if not m:
        raise RuntimeError("微信正文没找到 js_content")
    raw = m.group(1)
    raw = re.sub(r"<br\s*/?>", "\n", raw)
    raw = re.sub(r"</(p|section|li|blockquote|h\d|div)>", "\n", raw)
    text = html_lib.unescape(re.sub(r"<[^>]+>", "", raw))
    text = text.replace("\u200b", "").replace("\xa0", " ")
    return [ln.strip() for ln in text.splitlines() if ln.strip()]


def curl_get(url, timeout=25):
    """搜狗会按 requests 的 TLS 指纹拦（返回「已关闭」），curl 能过。"""
    exe = shutil.which("curl")
    if not exe and os.path.exists("/usr/bin/curl"):
        exe = "/usr/bin/curl"
    if not exe:
        return ""
    try:
        out = subprocess.run(
            [exe, "-sL", "--max-time", str(timeout), "-A", DEFAULT_UA, url],
            capture_output=True, timeout=timeout + 10)
        return out.stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return ""


def _from_url_file(path):
    """本机今天发现并推过来的文章 URL；现场搜狗失败时兜底。

    只认今天写入的文件：签名链接会过期，昨天的文件今天再用必然解析失败。
    """
    if not path or not os.path.exists(path):
        return None
    try:
        data = json.loads(open(path, encoding="utf-8").read())
        url = (data.get("url") or "").strip()
        found = data.get("found_at") or ""
        if not url.startswith("http"):
            return None
        if found and datetime.strptime(found[:10], "%Y-%m-%d").date() != date.today():
            return None
        return url, data.get("title") or "每日矿石价格"
    except (OSError, ValueError):
        return None


def _search_variants(conf):
    """先按文章标题里的日期搜（日报标题每天带日期），最后退回普通搜索。"""
    template = conf.get("search_date")
    if template:
        start = 0 if conf.get("include_today") else 1
        for delta in range(start, int(conf.get("date_lookback", 3)) + 1):
            d = date.today() - timedelta(days=delta)
            yield template.replace("{date}", quote(f"{d.month}月{d.day}日")), d
    yield conf["search"], None


def _search_items(url, sess, timeout):
    page = fetch(url, session=sess, timeout=timeout, retries=1)
    items = search_items(page.text) if page.ok else []
    if not items:
        items = search_items(curl_get(url, timeout))
    return items


def _discover_live(conf, timeout=25):
    """现场搜狗发现：按标题日期搜，取最新一篇。"""
    sess = requests.Session()
    for search_url, wanted_day in _search_variants(conf):
        items = _search_items(search_url, sess, timeout)
        if not items:
            continue
        if wanted_day is not None:
            want = f"{wanted_day.month}月{wanted_day.day}日"
            items = [it for it in items if want in it["title"]]
            if not items:
                continue
        hit = pick(items, account=conf.get("account", ""),
                   keyword=conf.get("title_keyword", ""),
                   keywords=conf.get("title_keywords"),
                   max_age_days=int(conf.get("max_age_days", 7)))
        if not hit:
            continue
        try:
            url = resolve(sess, hit["href"], timeout)
        except RuntimeError:
            url = ""
        if not url:
            raw = curl_get(BASE + hit["href"], timeout)
            url = "".join(re.findall(r"url \+= '(.*?)'", raw)).replace("@", "")
            if url.startswith("http"):
                url = follow_share(sess, url, timeout)
        if not url.startswith("http"):
            continue
        return url, hit["title"]
    raise RuntimeError("搜狗结果里没有符合账号/标题的文章")


def discover(conf, timeout=25, use_file=True):
    """按配置找到今天（或最近）那篇文章的 URL。

    支持两种发现路径：
    1) 配置了 sina_query：优先从新浪搜索找每日镜像文章（搜狗微信搜索常被封锁）；
    2) 配置了 search：按原搜狗微信搜索发现。
    有今天本机推来的 URL 就直接用，避免服务器反复撞搜狗验证码。
    """
    if use_file:
        hit = _from_url_file(conf.get("url_file"))
        if hit:
            return hit
    if conf.get("sina_query"):
        try:
            from crawler import club_daily
            return club_daily.discover_sina(conf, timeout=timeout)
        except Exception:
            if not conf.get("search"):
                raise
    return _discover_live(conf, timeout)
