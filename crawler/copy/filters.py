"""选矿文案的双门槛：只收选矿垂直，不把金价/研报/招聘带进来。

热榜的 `is_mining` 门槛太宽（金价、铜价、矿业新闻都能过），
文案库要的是“选矿行业里能拿来写文案的原文”，所以这里单独做严格门槛。
"""
import hashlib
import re

from crawler.hot.config import HotConfig, load_hot_config
from crawler.hot.keywords import is_noise

# 行情/新闻/招聘/会议类：即使带了“选矿”也不进文案库
COPY_BLOCK_TERMS = (
    # 行情/金融/泛矿业噪音
    "金价", "银价", "铜价", "铝价", "铅价", "锌价", "镍价", "锂价", "煤价", "钢价",
    "期货", "股价", "股票", "基金", "美联储", "金饰", "金店", "黄金周", "黄金档",
    "黄金时代", "黄金比例", "黄金分割", "金币", "奖金", "地铁", "铁饭碗", "铁粉",
    "矿泉水", "矿物质", "研报", "分析师", "收盘", "涨停", "跌停", "行情走势",
    # 招聘/培训/会议/招采
    "招聘", "诚聘", "急聘", "高薪", "年薪", "月薪", "五险一金", "求职", "应聘",
    "简历", "面试", "社招", "校招", "实习生", "招生", "培训班", "考证", "挂靠",
    "展会", "展览", "博览会", "参展", "论坛", "峰会", "研讨会",
    "招标公告", "中标公告", "中标结果", "出让公告", "拍卖公告", "询价公告",
    "采购公告", "竞争性谈判", "评标结果", "环评公示", "听证公告",
    # 事故/案件/时政/教育类：社媒搜索会把“选矿厂”相关新闻整段带进来
    "溺亡", "身亡", "遇难", "死亡", "坠入", "坠亡", "事故", "救援", "失联",
    "受伤", "遗体", "遇害", "凶手", "案件", "宣判", "判决", "庭审", "警方",
    "通报", "问责", "调查", "回应", "发声", "记者", "央视", "新华社", "人民日报",
    "总台", "航拍", "防汛", "汛期", "筑牢",
    "学生", "同学", "家长", "校方", "大学", "学院", "院士", "教授", "博士",
    "就业", "求职", "工资", "薪资", "待遇", "录取", "井下", "牛马", "转行",
    "毕业", "985", "211", "考研", "考公", "法考", "主观题",
    "市委书记", "公务员", "体制内", "干部", "强奸", "相亲", "女友", "男友",
    "情感", "绝望", "如何看待", "是什么体验", "求推荐",
    "地理", "高中", "教学", "课堂", "自然风光", "风景", "打卡", "解压",
    "雷达", "路由器", "tplink", "mesh", "选购", "房价", "楼盘", "音乐节",
    "主打歌", "歌曲", "音乐", "舞蹈", "进厂", "夜班", "三班两倒", "宿舍",
    "古人", "前景", "集团公司", "践行", "仪式", "启用", "下线", "全球首台",
    "全球首款", "据了解", "好日子到头", "媒体原创", "回眸", "新华网",
    "日报", "晚报", "融媒体", "新闻", "来源：",
    "生还", "掉进去", "人掉", "以死相逼", "房子", "房主", "地基",
    "利润", "合资", "拉升", "海运费", "矿价", "保生产", "很难批",
    "发展空间", "工作半径", "工作环境", "有限公司", "股份公司",
    "股份", "重组", "置入", "改革", "壁垒",
    # 企业通稿/政策/项目新闻
    "获评", "入选", "表彰", "荣获", "揭牌", "签约", "座谈", "调研", "视察",
    "慰问", "规划", "实施方案", "征求意见", "政策", "解读", "喜讯", "首个",
    "启动", "示范项目", "满负荷", "标杆",
    # 其他
    "学术论文", "游戏", "手游", "网游", "电竞", "动漫", "电影", "票房",
)

# 营销属性信号：只用于标注/排序参考，不作为唯一入库门槛
MARKETING_SIGNALS = (
    "我们", "咱们", "老板", "客户", "厂里", "现场", "实拍", "案例", "项目",
    "回收率", "品位", "成本", "度电", "元/吨", "g/t", "处理量", "产能",
    "私信", "评论", "留言", "免费", "领取", "到厂", "考察", "方案", "选型",
    "试验", "省电", "省钱", "提品位", "降成本", "不用水", "不用药", "干法",
    "移动式", "模块化", "撬装", "回本", "投资", "改造", "技改", "扩产",
)

_CJK = r"\u4e00-\u9fff\u3000-\u303f\uff00-\uffef"
_SPACE_BETWEEN_CJK = re.compile(rf"(?<=[{_CJK}0-9A-Za-z])[ \t]+(?=[{_CJK}])")


def normalize_text(text: str) -> str:
    """保留原文案的话题标签和标点，只做必要的空白归一。"""
    text = re.sub(r"<[^>]+>", "", text or "")
    text = (text.replace("&nbsp;", " ").replace("&amp;", "&")
            .replace("&quot;", '"').replace("&#39;", "'"))
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def title_of(text: str, limit: int = 80) -> str:
    text = normalize_text(text)
    if not text:
        return ""
    first = re.split(r"[\n。！？!?]", text, maxsplit=1)[0].strip()
    first = first or text
    return first[:limit].rstrip() + ("…" if len(first) > limit else "")


def excerpt_of(text: str, limit: int = 180) -> str:
    text = re.sub(r"\s+", " ", normalize_text(text))
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "…"


def content_hash(title: str, body: str) -> str:
    raw = (normalize_text(title) + "\n" + normalize_text(body)).encode("utf-8")
    return hashlib.sha1(raw).hexdigest()


def url_hash(url: str) -> str:
    return hashlib.sha1((url or "").strip().encode("utf-8")).hexdigest()


def vertical_check(text: str, cfg: HotConfig | None = None) -> tuple[bool, float]:
    """返回 (是否选矿垂直, 相关度 0-1)。"""
    cfg = cfg or load_hot_config()
    text = normalize_text(text)
    if not text or is_noise(text):
        return False, 0.0
    lowered = text.lower()
    if any(word and word in text for word in COPY_BLOCK_TERMS):
        return False, 0.0
    if any(word and word in text for word in cfg.block_terms):
        return False, 0.0
    hits = [w for w in cfg.vertical_terms if w and w.lower() in lowered]
    # XRT/TDS 也是网络用语/型号缩写，没带分选语境时不能当矿业信号
    if {"XRT", "TDS"} & set(hits):
        context = any(w in lowered for w in ("分选", "选矿", "矿石", "煤矸石", "射线", "选煤"))
        if not context:
            hits = [w for w in hits if w not in ("XRT", "TDS")]
    if not hits:
        return False, 0.0
    # 命中越多越具体：1 个词 0.7，2 个词 0.9，3 个及以上 1.0
    return True, min(1.0, 0.5 + 0.2 * len(hits))


def marketing_score(text: str) -> float:
    text = normalize_text(text)
    hits = sum(1 for word in MARKETING_SIGNALS if word in text)
    return min(1.0, hits / 6.0)


def keywords_of(text: str, cfg: HotConfig | None = None) -> list:
    """只抽选矿垂直词做筛选标签，不生成任何改写内容。"""
    cfg = cfg or load_hot_config()
    text = normalize_text(text)
    lowered = text.lower()
    return list(dict.fromkeys(
        w for w in cfg.vertical_terms if w and w.lower() in lowered))
