from crawler import club_daily

HTML = """
<html><head><script>var ct = "1793009819";</script></head><body>
<h1 id="activity-name">价格 | 10月26日金属、非金属矿产品报价</h1>
<div id="js_content">
<table>
<tr><td colspan="4">金属报价（现货行情）</td></tr>
<tr><td colspan="2">品名</td><td>价格</td><td>涨跌</td></tr>
<tr><td colspan="2">铜</td><td>109530-110000元/t</td><td>820</td></tr>
<tr><td colspan="4">贵金属报价（现货行情）</td></tr>
<tr><td>品名</td><td>规格</td><td>价格</td><td>涨跌</td></tr>
<tr><td>银</td><td>1#</td><td>13080-13095元/千克</td><td>61.50</td></tr>
</table>
<table>
<tr><td colspan="4">矿产品报价</td></tr>
<tr><td>品名</td><td>规格</td><td>产地</td><td>涨跌</td></tr>
<tr><td rowspan="2">铅精矿</td><td rowspan="2">50%</td><td>河南</td><td>16050-16150 元/金属吨</td></tr>
<tr><td>云南</td><td>16100-16200 元/金属吨</td></tr>
</table>
<table>
<tr><td colspan="5">非金属报价</td></tr>
<tr><td>品名</td><td>规格</td><td>产地</td><td>价格(元/吨)</td><td>备注</td></tr>
<tr><td>硼砂</td><td>十水95%</td><td>上海</td><td>8100</td><td>出厂价</td></tr>
<tr><td colspan="5">萤石</td></tr>
<tr><td>属性</td><td>氟化钙含量</td><td>品牌/产地</td><td>报价(元/吨)</td><td>备注</td></tr>
<tr><td>萤石</td><td>萤石精矿 FC-97</td><td>灌阳宏腾</td><td>3600</td><td>出厂价</td></tr>
<tr><td>萤石</td><td>萤石精矿 FC-97</td><td>鑫晨矿业</td><td>3700</td><td>出厂价</td></tr>
</table>
</div></body></html>
"""


def test_club_daily_parses_tables_and_rowspans():
    rows = club_daily.parse(HTML, {"key": "club", "price_type": "现货"})
    assert len(rows) == 7
    by_key = {(r["commodity"], r["market"], r["spec"], r["origin"]): r for r in rows}

    copper = by_key[("铜", "", "", "")]
    assert copper["value"] == 109765.0
    assert copper["unit"] == "元/吨"
    assert copper["change"] == 820.0
    assert copper["price_date"] == "2026-10-26"

    silver = by_key[("银", "", "1#", "")]
    assert silver["value"] == 13087.5
    assert silver["unit"] == "元/千克"

    assert by_key[("铅精矿", "河南", "50%", "")]["value"] == 16100.0
    assert by_key[("铅精矿", "云南", "50%", "")]["value"] == 16150.0

    borax = by_key[("硼砂", "上海", "十水95%", "")]
    assert borax["value"] == 8100.0
    assert borax["unit"] == "元/吨"
    assert borax["basis"] == "出厂价"

    assert by_key[("萤石", "", "萤石精矿 FC-97", "灌阳宏腾")]["value"] == 3600.0
    assert by_key[("萤石", "", "萤石精矿 FC-97", "鑫晨矿业")]["value"] == 3700.0


SINA_HTML = """
<html><head><title>价格 | 12月14日金属、非金属矿产品报价|钨|硼砂</title></head><body>
<table>
  <tr><td colspan="4"><!--article_adlist[<p>金属报价（现货行情）</p>]article_adlist--></td></tr>
  <tr><td>品名</td><td>规格</td><td>价格</td><td>涨跌</td></tr>
  <tr><td>铜</td><td>/</td><td>94600-95800元/t</td><td>-1670</td></tr>
  <tr><td><!--article_adlist[<p>锌</p>]article_adlist--></td><td>/</td><td>23665-23765元/t</td><td>105</td></tr>
</table>
<table>
  <tr><td colspan="4">矿产品报价</td></tr>
  <tr><td>品名</td><td>规格</td><td>产地</td><td>涨跌</td></tr>
  <tr><td>铜精矿</td><td>18-20%</td><td>81270-86130元/金属吨</td></tr>
  <tr><td>钼精矿</td><td>45%</td><td>5401-5431元/吨度</td></tr>
  <tr><td>红土镍矿</td><td>1.8%（FOB）</td><td>71-73美元/湿吨</td></tr>
</table>
<table>
  <tr><td colspan="5">非金属报价</td></tr>
  <tr><td>产品名称</td><td>规格</td><td>产地</td><td>价格(元/吨)</td><td>备注</td></tr>
  <tr><td><!--article_adlist[<p>硼砂</p>]article_adlist--></td><td>十水95%</td><td>上海</td><td>5950</td><td>出厂价</td></tr>
</table>
</body></html>
"""


def test_club_daily_parses_sina_mirror_with_comment_wrapped_cells():
    rows = club_daily.parse(SINA_HTML, {"key": "club", "price_type": "现货"})
    by_key = {(r["commodity"], r["market"], r["spec"], r["origin"]): r for r in rows}
    assert by_key[("铜", "", "", "")]["value"] == 95200.0
    assert by_key[("锌", "", "", "")]["value"] == 23715.0
    assert by_key[("铜精矿", "", "18-20%", "")]["value"] == 83700.0
    assert by_key[("钼精矿", "", "45%", "")]["unit"] == "元/吨度"
    assert by_key[("红土镍矿", "", "1.8%（FOB）", "")]["value"] == 72.0
    assert by_key[("硼砂", "上海", "十水95%", "")]["value"] == 5950.0
    assert all(r["price_date"] == "2026-12-14" for r in rows)


def test_club_daily_excludes_configured_non_mineral_commodities():
    rows = club_daily.parse(HTML, {"key": "club", "price_type": "现货",
                                   "exclude_commodities": ["硼砂"]})
    assert len(rows) == 6
    assert not any(r["commodity"] == "硼砂" for r in rows)
