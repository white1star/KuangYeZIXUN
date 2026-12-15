"""选矿热榜模块构建：组装数据并复制模块静态资源。

页面模板是 site_build/templates/hot.html（继承资讯站 base.html），
由主构建器 site_build/builder.py 统一渲染到 dist/hot.html。
"""
import shutil
from pathlib import Path

from site_build.hot import data

HERE = Path(__file__).resolve().parent
STATIC_DIR = HERE / "static"
ASSETS = ("hot.css", "hot.js")


def build(conn, articles: list, prices: dict, build_time: str) -> dict:
    """在数据库连接关闭前调用，返回页面渲染 payload 与统计。"""
    payload = data.build_payload(conn, articles, prices, build_time)
    payload["cache_bust"] = build_time.replace(" ", "").replace(":", "")
    counts = {
        "top10": len(payload["top10"]),
        "wechat": len(payload["wechat"]),
        "baidu_news": len(payload["baidu_news"]),
        "social": len(payload["social"]),
        "bilibili": len(payload["bilibili"]),
        "industry": len(payload["industry"]),
        "prices": len(payload["prices"]),
    }
    return {"payload": payload, "counts": counts}


def copy_assets(out_dir) -> dict:
    out = Path(out_dir)
    sizes = {}
    for name in ASSETS:
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(STATIC_DIR / name, target)
        sizes[name] = target.stat().st_size
    return sizes
