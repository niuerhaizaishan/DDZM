"""Fixed identifiers and the initial Third Edition star disk catalog."""

SKIP_TEXT = "本签略过，可发送 /继续 进入下一轮。"

DEFAULT_CONTENT = (
    ("XUANWU", "aspect", "", "玄武", "被动象。选一名玩家，对方为执行方，你为接受方。"),
    ("BAIHU", "aspect", "", "白虎", "主动象。选一名玩家，你为执行方，对方为接受方。"),
    ("QINGLONG", "aspect", "", "青龙", "观者象。选另外两名玩家，第一位执行，第二位接受。"),
    ("ZHUQUE", "aspect", "", "朱雀", "帝王象。选另外两名玩家与你共同参与，由你指定分工。"),
    ("N01", "star", "NORTH", "斗宿", "指定玩家用羽毛或手指轻抚全身敏感带"),
    ("N02", "star", "NORTH", "牛宿", "指定玩家蒙眼，用舌尖舔舐任意三处身体部位"),
    ("N03", "star", "NORTH", "女宿", "指定玩家用冰块在敏感带画圈"),
    ("N04", "star", "NORTH", "虚宿", "指定玩家脱去上衣/下衣，双手背后，让对方玩弄身体"),
    ("N05", "star", "NORTH", "危宿", "指定玩家从脚趾吻到耳根的\"全身亲吻礼\""),
    ("N06", "star", "NORTH", "室宿", SKIP_TEXT),
    ("N07", "star", "NORTH", "壁宿", "指定玩家被完全赤裸的面对面贴肉拥抱，同时被玩弄臀部"),
    ("W01", "star", "WEST", "奎宿", SKIP_TEXT),
    ("W02", "star", "WEST", "娄宿", SKIP_TEXT),
    ("W03", "star", "WEST", "胃宿", "指定玩家进行舔足"),
    ("W04", "star", "WEST", "昴宿", "指定玩家趴在地上绕房间爬，并学狗叫"),
    ("W05", "star", "WEST", "毕宿", "指定玩家将饮料或食物倾倒在他/她胸口或大腿，被用舌头舔干净"),
    ("W06", "star", "WEST", "觜宿", SKIP_TEXT),
    ("W07", "star", "WEST", "参宿", SKIP_TEXT),
    ("E01", "star", "EAST", "角宿", SKIP_TEXT),
    ("E02", "star", "EAST", "亢宿", SKIP_TEXT),
    ("E03", "star", "EAST", "氐宿", SKIP_TEXT),
    ("E04", "star", "EAST", "房宿", SKIP_TEXT),
    ("E05", "star", "EAST", "心宿", SKIP_TEXT),
    ("E06", "star", "EAST", "尾宿", "指定玩家用跳蛋、震动棒、飞机杯等道具玩弄性器官"),
    ("E07", "star", "EAST", "箕宿", SKIP_TEXT),
    ("S01", "star", "SOUTH", "井宿", "指定玩家口交"),
    ("S02", "star", "SOUTH", "鬼宿", "指定玩家乳交/手交/足交三选一"),
    ("S03", "star", "SOUTH", "柳宿", "指定玩家进行颜面骑乘/被动口交/69口交三选一"),
    ("S04", "star", "SOUTH", "星宿", "指定玩家使用传教士体位进行插入性交"),
    ("S05", "star", "SOUTH", "张宿", "指定玩家使用后入式体位进行插入性交"),
    ("S06", "star", "SOUTH", "翼宿", "指定玩家使用骑乘位体位进行插入性交"),
    ("S07", "star", "SOUTH", "轸宿", "指定玩家进行肛交"),
    ("BLUE", "light", "", "蓝灯", "轻度游戏，玩家浅尝辄止，勾动情欲，不可过度纵欲。"),
    ("YELLOW", "light", "", "黄灯", "中度游戏，玩家深度交流，深入探索，但双方不可高潮。"),
    ("RED", "light", "", "红灯", "重度游戏，玩家尽情纵欲。"),
)


def default_rows():
    return [dict(id=key, kind=kind, region=region, name=name, content=content)
            for key, kind, region, name, content in DEFAULT_CONTENT]
