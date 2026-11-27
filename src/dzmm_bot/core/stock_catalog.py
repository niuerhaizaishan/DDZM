"""Stock pool and sectors from the user-supplied 2026-11-16 sample list."""

STOCK_CATALOG = [
    {'symbol': 'sz300006', 'name': '莱美药业', 'sector': '医药生物'},
    {'symbol': 'sz300676', 'name': '华大基因', 'sector': '医药生物'},
    {'symbol': 'sh603108', 'name': '润达医疗', 'sector': '医药生物'},
    {'symbol': 'sz300436', 'name': '广生堂', 'sector': '医药生物'},
    {'symbol': 'sh603456', 'name': '九洲药业', 'sector': '医药生物'},
    {'symbol': 'sz300015', 'name': '爱尔眼科', 'sector': '医药生物'},
    {'symbol': 'sz002945', 'name': '华林证券', 'sector': '金融（银行 / 证券）'},
    {'symbol': 'sz002797', 'name': '第一创业', 'sector': '金融（银行 / 证券）'},
    {'symbol': 'sh601528', 'name': '瑞丰银行', 'sector': '金融（银行 / 证券）'},
    {'symbol': 'sz002839', 'name': '张家港行', 'sector': '金融（银行 / 证券）'},
    {'symbol': 'sz000686', 'name': '东北证券', 'sector': '金融（银行 / 证券）'},
    {'symbol': 'sh600036', 'name': '招商银行', 'sector': '金融（银行 / 证券）'},
    {'symbol': 'sh601456', 'name': '国联民生', 'sector': '金融（银行 / 证券）'},
    {'symbol': 'sh600641', 'name': '先导基电', 'sector': '电子与半导体'},
    {'symbol': 'sz300835', 'name': '龙磁科技', 'sector': '电子与半导体'},
    {'symbol': 'sh600183', 'name': '生益科技', 'sector': '电子与半导体'},
    {'symbol': 'sz300868', 'name': '杰美特', 'sector': '电子与半导体'},
    {'symbol': 'sh603678', 'name': '火炬电子', 'sector': '电子与半导体'},
    {'symbol': 'sh603687', 'name': '大胜达', 'sector': '消费与汽车'},
    {'symbol': 'sh600166', 'name': '福田汽车', 'sector': '消费与汽车'},
    {'symbol': 'sz300144', 'name': '宋城演艺', 'sector': '消费与汽车'},
    {'symbol': 'sz002406', 'name': '远东传动', 'sector': '消费与汽车'},
    {'symbol': 'sh600600', 'name': '青岛啤酒', 'sector': '消费与汽车'},
    {'symbol': 'sh605577', 'name': '龙版传媒', 'sector': '传媒与内容'},
    {'symbol': 'sh600825', 'name': '新华传媒', 'sector': '传媒与内容'},
    {'symbol': 'sz300063', 'name': '天龙集团', 'sector': '传媒与内容'},
    {'symbol': 'sz300043', 'name': '星辉娱乐', 'sector': '传媒与内容'},
    {'symbol': 'sz301666', 'name': '大普微', 'sector': '计算机与信息技术'},
    {'symbol': 'sz300300', 'name': '海峡创新', 'sector': '计算机与信息技术'},
    {'symbol': 'sz002376', 'name': '新北洋', 'sector': '计算机与信息技术'},
    {'symbol': 'sz301511', 'name': '德福科技', 'sector': '电力设备与新能源'},
    {'symbol': 'sz002364', 'name': '中恒电气', 'sector': '电力设备与新能源'},
    {'symbol': 'sz002506', 'name': '协鑫集成', 'sector': '电力设备与新能源'},
    {'symbol': 'sz301373', 'name': '凌玮科技', 'sector': '上游资源与材料化工'},
    {'symbol': 'sh603200', 'name': '上海洗霸', 'sector': '上游资源与材料化工'},
    {'symbol': 'sz001203', 'name': '大中矿业', 'sector': '上游资源与材料化工'},
    {'symbol': 'sz301413', 'name': '安培龙', 'sector': '机械设备'},
    {'symbol': 'sh603269', 'name': '海鸥股份', 'sector': '机械设备'},
    {'symbol': 'sh600941', 'name': '中国移动', 'sector': '公用事业与通信建筑'},
    {'symbol': 'sh601669', 'name': '中国电建', 'sector': '公用事业与通信建筑'},
]

# Frozen on 2026-11-21 using scripts/rank_stock_pool.py 2026-11-20.
# Sample stdev (%) of 60 daily close-to-close returns. The public number is
# the index + 1 and must not be regenerated from subsequent price changes.
FROZEN_VOLATILITY = (
    ("sz300006", 8.338221), ("sh605577", 7.535441), ("sz301373", 6.719775),
    ("sz301666", 6.142645), ("sz300300", 5.776300), ("sz301511", 5.671158),
    ("sh600641", 5.567440), ("sh600825", 5.529817), ("sh603200", 5.429251),
    ("sz301413", 5.293775), ("sh603269", 5.099471), ("sz300835", 4.880454),
    ("sh600183", 4.742829), ("sz300868", 4.646663), ("sh603687", 3.889392),
    ("sz300063", 3.571664), ("sz002945", 3.367503), ("sh603678", 3.328931),
    ("sh603108", 3.288604), ("sz300043", 3.221923),
)
ORIGINAL_CROWNED_SYMBOLS = [symbol for symbol, _ in FROZEN_VOLATILITY]
DEFAULT_SYMBOLS = ORIGINAL_CROWNED_SYMBOLS + [
    entry["symbol"] for entry in STOCK_CATALOG
    if entry["symbol"] not in ORIGINAL_CROWNED_SYMBOLS
]
PUBLIC_CODES = {symbol: f"{i:03d}" for i, symbol in enumerate(DEFAULT_SYMBOLS, 1)}
SAMPLE_NAMES = {entry["symbol"]: entry["name"] for entry in STOCK_CATALOG}
