"""获客适配度：判断一条选矿文案是否适合做金属矿干选设备的获客参考。

和 filters.vertical_check 的区别：
- vertical_check 只回答“是不是选矿”；
- 这里回答“是不是获客部能用的文案”，看产品、案例、痛点、CTA、目标客户。
"""
import re

METAL_ORES = {
    "金": ("金矿", "黄金", "金精矿", "砂金", "岩金", "金"),
    "铁": ("铁矿", "铁矿石", "铁精矿", "铁粉"),
    "铅锌": ("铅锌", "铅矿", "锌矿", "铅", "锌"),
    "铜": ("铜矿", "铜精矿", "铜"),
    "萤石": ("萤石",),
    "锑": ("锑矿", "锑"),
    "锰": ("锰矿", "锰"),
    "锡": ("锡矿", "锡"),
    "钨": ("钨矿", "钨"),
    "磷": ("磷矿", "磷"),
    "锂": ("锂矿", "锂"),
    "镍": ("镍矿", "镍"),
    "钴": ("钴矿", "钴"),
    "钼": ("钼矿", "钼"),
    "稀土": ("稀土",),
    "银": ("银矿", "白银"),
    "铝": ("铝土矿",),
    "重晶石": ("重晶石",),
    "石英": ("石英",),
    "长石": ("长石",),
}

COAL_TERMS = ("洗煤", "选煤", "煤矸石", "跳汰", "重介", "选煤厂", "洗选",
              "煤泥", "精煤", "原煤", "煤场", "煤炭")

CORE_TERMS = ("光电分选", "xrt", "ai选矿", "ai光电", "智能干选", "干选机",
              "干式分选", "光子选矿", "智能分选", "智能选矿", "矿石分选机",
              "分选机", "干选")
ADJACENT_TERMS = ("选矿设备", "选矿机", "选矿", "尾矿", "低品位", "贫矿",
                  "废矿", "抛废", "预选", "干排", "干堆", "矿石")
OFF_TERMS = ("磁选机", "浮选机", "球磨机", "破碎机", "旋流器", "重介",
             "跳汰", "摇床", "分级机", "浮选", "磁选")

# 这些词带“分选”，但跟矿业无关；水果/食品分选线会被 CORE_TERMS 的“分选机”误判
NON_MINING_SORT = (
    "脐橙", "水蜜桃", "杨梅", "蜜橘", "橘子", "苹果", "水蜜桃", "水果",
    "食品", "大米", "小麦", "茶叶", "蔬菜", "垃圾", "厨余", "快递", "分拣机器人",
    "柑橘", "橙子", "草莓", "蓝莓", "葡萄", "荔枝", "龙眼",
)

# 非营销内容（纯科普/标题党），不满足获客参考
JUNK_TITLES = (
    "矿石品位低", "贫矿怎么自救", "筛一筛、分一分", "碾金机选金的原理",
    "什么是xrt智能分选机", "10不同选矿传感器",
)

# 官媒/资讯/泛科普口吻：不是厂家招客户的营销文案
MEDIA_NEWS = (
    "正式竣工", "工程竣工", "正式投产", "实现良好开局", "一季度", "半年报", "年报",
    "国家战略资源", "战略资源", "新闻", "报道", "记者", "央视", "新华社", "日报",
    "传来喜讯", "迎来", "开工建设", "项目建成", "签字仪式", "揭牌", "调研",
    "复产了没", "何时复产", "Q&A", "是锂矿还是", "意味着什么", "超级矿",
    "对周边环境有哪些危害", "有哪些危害", "怎么样了", "最新进展", "受关注",
    "冲刺", "攻坚", "按下快进键", "跑出加速度", "高质量发展", "新征程",
    "不可再生", "都用完", "中国首台", "首台套", "列入", "重大技术装备",
    "打破国际垄断", "江西智造", "再造者", "对全球", "意味着什么",
    "央企", "国家能源集团", "国家能源", "鞍钢矿业", "集团乌海", "重点工作",
)

# 厂家营销信号：有这些才可能是获客文案
VENDOR_SIGNALS = (
    "厂家", "生产厂家", "源头工厂", "科技", "智能装备", "矿机", "选矿设备",
    "联系电话", "私信", "留言", "咨询", "看过来", "老板们", "老板", "欢迎",
    "到厂", "考察", "案例", "实测", "实拍", "现场", "发货", "投产", "落地",
    "方案", "解决", "告别", "别再", "别让", "效果直接", "操作简单", "一招",
    "效率翻倍", "省", "成本", "回收率", "品位提升", "不用水", "不用药剂",
    "2度电", "度电", "处理量", "量身", "定制", "服务", "专业", "源头",
)

# 无热度条目专用的硬营销信号：必须是明确在推设备/招客户/给钩子
HARD_VENDOR_SIGNALS = (
    "厂家", "生产厂家", "源头工厂", "联系电话", "私信", "留言", "咨询",
    "看过来", "老板们", "到厂", "考察", "案例", "实测", "实拍", "发货",
    "告别", "别再", "别让", "效果直接", "操作简单", "一招", "效率翻倍",
    "不用水", "不用药剂", "2度电", "度电", "量身", "定制", "实力派",
    "源头厂家", "厂家供应", "源头厂家", "供应", "价格", "报价",
)
PRODUCT_TERMS = CORE_TERMS + ADJACENT_TERMS + (
    "设备", "厂家", "源头工厂", "供应", "定制", "选型", "方案", "生产线", "整线", "改造")
PROOF_TERMS = ("案例", "现场", "实拍", "实测", "客户", "项目", "回收率", "品位",
               "处理量", "产能", "吨/小时", "度电", "成本", "效果", "数据", "投产", "运行")
PAIN_TERMS = ("低品位", "贫矿", "废矿", "尾矿", "抛废", "预选", "成本高", "亏损",
              "环保", "缺水", "运输", "难选", "细泥", "呆矿", "废石", "排矸")
CTA_TERMS = ("联系", "咨询", "私信", "评论", "留言", "欢迎", "到厂", "考察",
             "免费", "领取", "报价", "电话", "微信", "看过来", "点击", "下方链接")
AUDIENCE_TERMS = ("老板", "矿主", "矿山", "选厂", "选矿厂", "矿企", "矿业")

NUM_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|g/t|吨|万吨|度电|元|倍|小时|t/h)")

TYPE_LABELS = {
    "ad": "产品广告",
    "case": "客户案例",
    "pain": "痛点钩子",
    "guide": "选型指南",
    "other": "行业参考",
}


def _hits(text, words) -> int:
    lowered = text.lower()
    return sum(1 for word in words if word and word.lower() in lowered)


def ores_of(text: str) -> list:
    return [name for name, words in METAL_ORES.items()
            if any(word in text for word in words)]


def _scope(text: str) -> str:
    coal = _hits(text, COAL_TERMS)
    metal = _hits(text, [word for words in METAL_ORES.values() for word in words])
    if coal and coal > metal:
        return "coal"
    if metal:
        return "metal"
    return "other"


def _content_type(text: str, product: int, proof: int, pain: int, cta: int) -> str:
    if product and (cta or any(w in text for w in ("厂家", "供应", "直销", "批发"))):
        return "ad"
    if proof and any(w in text for w in ("案例", "客户", "现场", "实测", "项目")):
        return "case"
    if pain and not product:
        return "pain"
    if any(w in text for w in ("原理", "如何", "怎么", "为什么", "区别", "流程", "选型", "方案", "工艺")):
        return "guide"
    return "other"


def vertical_of(text: str, info: dict, has_heat: bool = True) -> bool:
    """是否属于选矿设备赛道：排除水果分选、煤炭洗选、通用选矿设备。"""
    if any(w in text for w in NON_MINING_SORT):
        return False
    if any(w in text for w in JUNK_TITLES):
        return False
    if any(w in text for w in MEDIA_NEWS):
        return False
    if info["ore_scope"] == "coal":
        return False
    signals = info["lead_signals"]
    core = "核心品类" in signals
    adjacent = "相关品类" in signals
    if not (core or adjacent):
        return False
    # 必须是厂家营销口吻，不是纯资讯/科普
    if has_heat:
        if info.get("vendor_hits", 0) < 1:
            return False
    else:
        # 无热度的知乎/公众号文章：标题必须有明确营销钩子，避免正文里泛泛提到就混入
        if info.get("hard_vendor_title", 0) < 1:
            return False
    if info["ore_scope"] == "metal":
        return True
    # 没写具体矿名的：必须有智能分选设备信号（XRT/光电/干选等）
    return core


def assess(title: str, body: str, has_heat: bool = True) -> dict:
    """返回一条文案的获客适配信息。has_heat=False 时对营销信号要求更严。"""
    text = f"{title}\n{body}"
    product = _hits(text, PRODUCT_TERMS)
    core = _hits(text, CORE_TERMS)
    proof = _hits(text, PROOF_TERMS)
    pain = _hits(text, PAIN_TERMS)
    cta = _hits(text, CTA_TERMS)
    audience = _hits(text, AUDIENCE_TERMS)
    vendor_hits = _hits(text, VENDOR_SIGNALS)
    hard_vendor = _hits(text, HARD_VENDOR_SIGNALS)
    hard_vendor_title = _hits(title, HARD_VENDOR_SIGNALS)
    numbers = len(NUM_RE.findall(text))
    scope = _scope(text)
    ctype = _content_type(text, product, proof, pain, cta)

    off = _hits(text, OFF_TERMS)
    product_fit = "core" if core else ("adjacent" if product and not off else "off")
    score = 0.0
    score += 0.30 if product_fit == "core" else (0.15 if product_fit == "adjacent" else 0)
    score += 0.20 if proof else 0
    score += 0.15 if pain else 0
    score += 0.20 if cta else 0
    score += 0.10 if audience else 0
    score += 0.10 if numbers else 0
    score += 0.10 if ctype in ("ad", "case") else 0
    score = min(1.0, round(score, 2))

    signals = []
    if product_fit == "core":
        signals.append("核心品类")
    elif product_fit == "adjacent":
        signals.append("相关品类")
    if cta:
        signals.append("有CTA")
    if proof:
        signals.append("有证据")
    if pain:
        signals.append("有痛点")
    if numbers:
        signals.append("有数据")
    if audience:
        signals.append("对准矿主")

    core = "核心品类" in signals
    vertical = vertical_of(text, {
        "ore_scope": scope, "lead_signals": signals,
        "vendor_hits": vendor_hits, "hard_vendor": hard_vendor,
        "hard_vendor_title": hard_vendor_title,
    }, has_heat)
    is_lead = (
        vertical and score >= 0.4
        and ctype in ("case", "pain", "guide")
    )
    return {
        "lead_score": score,
        "content_type": ctype,
        "content_type_label": TYPE_LABELS.get(ctype, "行业参考"),
        "ore_scope": scope,
        "ores": ores_of(text),
        "lead_signals": signals,
        "is_lead": is_lead,
        "is_vertical": vertical,
    }
