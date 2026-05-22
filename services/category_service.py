"""分类匹配引擎 — 关键词匹配 + 用户偏好学习"""

import json
import re
from typing import Optional
from models.database import query_one, execute


# ==================== 全局分类关键词词典 ====================

CATEGORY_RULES = [
    {
        'name': '餐饮', 'emoji': '🍽️',
        'keywords': [
            '饭', '面', '菜', '餐', '奶茶', '咖啡', '饮料', '外卖', '早餐', '早饭',
            '午餐', '午饭', '晚饭', '晚餐', '夜宵', '宵夜', '小吃', '零食', '水果', '蛋糕',
            '面包', '火锅', '烧烤', '拉面', '鸡蛋饼', '包子', '饺子', '肯德基',
            '麦当劳', '星巴克', '喜茶', '瑞幸', '奈雪', '汉堡', '披萨', '寿司',
            '麻辣烫', '米线', '米粉', '炒饭', '盖饭', '盒饭', '食堂', '烤鱼',
            '串串', '冷饮', '冰淇淋', '甜品', '糖水', '肠粉', '煎饼', '豆浆', '油条',
            '沙县', '黄焖鸡', '卤肉饭', '牛肉面', '螺蛳粉', '酸辣粉', '拌面', '汤面',
            '馄饨', '抄手', '水饺', '生煎', '小笼', '锅贴', '烧饼', '肉夹馍',
        ]
    },
    {
        'name': '交通', 'emoji': '🚇',
        'keywords': [
            '打车', '滴滴', '地铁', '公交', '加油', '高铁', '机票', '火车', '飞机',
            '停车', '高速', '过路费', '出租车', '网约车', '共享单车', '单车', '骑行',
            '顺风车', '曹操', '花小猪', '大巴', '长途', '船票', '专车', '快车',
            '哈啰', '摩拜', '青桔', '一嗨', '神州', '租车', 'etc',
        ]
    },
    {
        'name': '购物', 'emoji': '🛒',
        'keywords': [
            '买', '超市', '淘宝', '京东', '拼多多', '衣服', '鞋子', '手机', '电脑',
            '数码', '电器', '化妆品', '护肤品', '日用品', '买菜', '水果', '蔬菜',
            '零食', '饮料', '快递', '网购', '商场', '百货', '屈臣氏',
            '宜家', '名创', '优衣库', '山姆', '盒马', '叮咚', '抖音', '快手',
            '唯品会', '得物', '闲鱼', '网店', '代购',
        ]
    },
    {
        'name': '住房', 'emoji': '🏠',
        'keywords': [
            '房租', '水电', '物业', '维修', '装修', '房贷', '网费', '宽带',
            '燃气', '取暖', '保洁', '搬家', '中介', '租金', '房费', '电费',
            '水费', '煤气', '暖气',
        ]
    },
    {
        'name': '娱乐', 'emoji': '🎬',
        'keywords': [
            '电影', '游戏', '旅游', '健身', '唱歌', 'ktv', '酒吧', '演出', '音乐会',
            '剧本杀', '密室', '游乐园', '景点', '门票', '酒店', '民宿', '按摩',
            '足疗', 'spa', '运动', '游泳', '瑜伽', '公园', '博物馆', '展览',
            '露营', '徒步', '爬山', '滑雪', '冲浪', '潜水', '蹦极', '卡丁车',
            '网咖', '网吧', '棋牌', '麻将', '台球', '保龄球',
        ]
    },
    {
        'name': '医疗', 'emoji': '💊',
        'keywords': [
            '看病', '药', '挂号', '体检', '医院', '诊所', '牙科', '眼科', '中药',
            '西药', '检查', '疫苗', '口罩', '核酸', '拔牙', '补牙', '洗牙',
            '急诊', '住院', '手术', '复查', '理疗', '针灸',
        ]
    },
    {
        'name': '教育', 'emoji': '📚',
        'keywords': [
            '书', '课', '培训', '考试', '学费', '报名', '网课', '资料', '文具',
            '考证', '考研', '雅思', '托福', '书本', '教材', '课程', '辅导',
            '自习', '图书馆',
        ]
    },
    {
        'name': '通讯', 'emoji': '📱',
        'keywords': [
            '话费', '流量', '宽带', '手机费', '充值',
        ]
    },
]

# 扁平化: {keyword: category_name}
_KEYWORD_MAP = {}
for rule in CATEGORY_RULES:
    for kw in rule['keywords']:
        _KEYWORD_MAP[kw] = rule['name']

CATEGORY_EMOJI = {r['name']: r['emoji'] for r in CATEGORY_RULES}
CATEGORY_NAMES = list(CATEGORY_EMOJI.keys())


# ==================== 用户偏好学习 ====================

def _get_user_overrides(user_id: int) -> dict:
    """获取用户的关键词→分类覆写映射"""
    row = query_one(
        'SELECT custom_categories FROM user_settings WHERE user_id = %s',
        (user_id,)
    )
    if row and row['custom_categories']:
        try:
            data = json.loads(row['custom_categories'])
            if isinstance(data, dict) and 'overrides' in data:
                return data['overrides']
        except (json.JSONDecodeError, TypeError):
            pass
    return {}


def learn_override(user_id: int, keyword: str, category: str):
    """
    用户手动修改了某笔记账的分类后，记录该关键词→分类的偏好
    后续自动匹配时优先使用用户偏好
    """
    if not keyword or not category or len(keyword) < 2:
        return

    overrides = _get_user_overrides(user_id)
    overrides[keyword] = category

    # 最多保留 100 条覆写，删除最旧的
    if len(overrides) > 100:
        oldest = list(overrides.keys())[0]
        del overrides[oldest]

    row = query_one(
        'SELECT custom_categories FROM user_settings WHERE user_id = %s',
        (user_id,)
    )
    if row and row['custom_categories']:
        try:
            data = json.loads(row['custom_categories'])
        except (json.JSONDecodeError, TypeError):
            data = {}
    else:
        data = {}

    data['overrides'] = overrides
    execute(
        'UPDATE user_settings SET custom_categories = %s WHERE user_id = %s',
        (json.dumps(data, ensure_ascii=False), user_id)
    )


# ==================== 分类匹配 ====================

def match_category(text: str, user_id: Optional[int] = None) -> dict:
    """
    对文本进行关键词匹配，返回分类

    优先级:
    1. 用户偏好覆写 (user overrides)
    2. 全局关键词词典
    3. 兜底 "其他"

    返回: {"name": "餐饮", "emoji": "🍽️", "confidence": "high"}
    """
    text_lower = text.lower()

    # 1. 用户偏好覆写
    if user_id:
        overrides = _get_user_overrides(user_id)
        # 按关键词长度降序排列，长关键词优先匹配
        for kw in sorted(overrides.keys(), key=len, reverse=True):
            if kw in text:
                cat = overrides[kw]
                return {
                    'name': cat,
                    'emoji': CATEGORY_EMOJI.get(cat, '📦'),
                    'confidence': 'user_override'
                }

    # 2. 全局关键词匹配
    matches = []
    for kw, cat in _KEYWORD_MAP.items():
        if kw in text_lower or kw in text:
            matches.append((len(kw), cat))

    if matches:
        # 取最长匹配（最精确）
        matches.sort(key=lambda x: x[0], reverse=True)
        cat = matches[0][1]
        return {
            'name': cat,
            'emoji': CATEGORY_EMOJI.get(cat, '📦'),
            'confidence': 'high' if len(matches) == 1 else 'medium'
        }

    # 3. 兜底
    return {
        'name': '其他',
        'emoji': '📦',
        'confidence': 'fallback'
    }


def get_all_categories() -> list:
    """获取全部分类列表"""
    return [
        {'name': r['name'], 'emoji': r['emoji'], 'keywords': len(r['keywords'])}
        for r in CATEGORY_RULES
    ]


def get_category_emoji(category: str) -> str:
    """获取分类的 emoji"""
    return CATEGORY_EMOJI.get(category, '📦')
