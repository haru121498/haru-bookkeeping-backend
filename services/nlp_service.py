"""NLP 解析引擎 — 从自然语言中提取金额/支付方式/时间/备注"""

import re
from datetime import datetime, timedelta
from typing import Optional


# ==================== 金额提取 ====================

AMOUNT_PATTERNS = [
    # "10元" "10块" "10.5元"
    (re.compile(r'(\d+\.?\d*)\s*[元块]'), lambda m: float(m.group(1))),
    # "10w" "10k"
    (re.compile(r'(\d+\.?\d*)w', re.I), lambda m: float(m.group(1)) * 10000),
    (re.compile(r'(\d+\.?\d*)k', re.I), lambda m: float(m.group(1)) * 1000),
    # "25块5" "25.5" 后面紧跟非数字或结尾
    (re.compile(r'(\d+\.\d{1,2})(?!\d)'), lambda m: float(m.group(1))),
    # 纯整数兜底: 2-5位数字（不太小不超大）
    (re.compile(r'(?<!\d)(\d{2,5})(?!\d|\.\d)'), lambda m: float(m.group(1))),
]


def extract_amount(text: str):
    """从文本中提取金额，返回 float 或 None"""
    for pattern, converter in AMOUNT_PATTERNS:
        m = pattern.search(text)
        if m:
            val = converter(m)
            if 0.01 <= val <= 999999:
                return round(val, 2)
    return None


# ==================== 支付方式识别 ====================

PAY_TYPE_RULES = [
    (re.compile(r'微信'), '微信支付'),
    (re.compile(r'支付宝'), '支付宝'),
    (re.compile(r'刷卡|银行卡|银行卡'), '银行卡'),
    (re.compile(r'现金|现钱'), '现金'),
    (re.compile(r'转账'), '银行卡'),
]


def extract_pay_type(text: str, default: str = '微信支付') -> str:
    """识别支付方式，未命中返回默认值"""
    for pattern, pay_type in PAY_TYPE_RULES:
        if pattern.search(text):
            return pay_type
    return default


# ==================== 时间识别 ====================

def extract_time(text: str) -> datetime:
    """从文本中提取消费时间，返回 datetime"""
    now = datetime.now()

    # 绝对日期: "X月X日" "X月X号"
    m_date = re.search(r'(\d{1,2})月(\d{1,2})[日号]', text)
    if m_date:
        month, day = int(m_date.group(1)), int(m_date.group(2))
        year = now.year
        # 如果月份大于当前月，说明是去年
        if month > now.month:
            year -= 1
        try:
            return datetime(year, month, day, now.hour, now.minute)
        except ValueError:
            pass

    # 相对日期
    if re.search(r'昨天', text):
        return now - timedelta(days=1)
    if re.search(r'前天', text):
        return now - timedelta(days=2)
    if re.search(r'今天', text):
        return now

    # "上周一" ~ "上周日"
    m_week = re.search(r'上周([一二三四五六日天])', text)
    if m_week:
        day_map = {'一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '日': 7, '天': 7}
        target = day_map.get(m_week.group(1), 1)
        days_back = now.weekday() + 1 + (7 - target)
        return now - timedelta(days=days_back)

    # "本周X"
    m_this_week = re.search(r'本周([一二三四五六日天])', text)
    if m_this_week:
        day_map = {'一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '日': 7, '天': 7}
        target = day_map.get(m_this_week.group(1), 1)
        days_back = now.weekday() + 1 - target
        return now - timedelta(days=max(0, days_back))

    # 默认当前时间
    return now


# ==================== 备注提取 ====================

def extract_note(text: str, amount: Optional[float], pay_type: str) -> str:
    """去除金额/支付方式/时间词后，剩余文本作为备注"""
    note = text

    # 去金额
    note = re.sub(r'\d+\.?\d*\s*[元块]', '', note)
    note = re.sub(r'\d+w|\d+k', '', note, flags=re.I)

    # 去支付方式
    for kw in ['微信支付', '微信', '支付宝', '刷卡', '银行卡', '现金', '转账']:
        note = note.replace(kw, '')

    # 去时间词
    for kw in ['昨天', '前天', '今天', '上周一', '上周二', '上周三', '上周四', '上周五', '上周六', '上周日', '上周天', '本周一', '本周二', '本周三', '本周四', '本周五', '本周六', '本周日']:
        note = note.replace(kw, '')
    note = re.sub(r'\d{1,2}月\d{1,2}[日号]', '', note)

    # 清理
    note = re.sub(r'\s+', ' ', note).strip()
    note = re.sub(r'^[，,。.、！!？?：:；;…]+', '', note)

    if not note or len(note) <= 1:
        note = text.strip()

    return note[:80]  # 截断


# ==================== 综合解析 ====================

def parse_expense(text: str, default_pay_type: str = '微信支付') -> dict:
    """
    综合解析一句消费描述

    输入: "早饭鸡蛋饼微信10元"
    输出: {
        "amount": 10.00,
        "pay_type": "微信支付",
        "time": datetime(2026,5,2,8,0),
        "note": "鸡蛋饼",
        "raw_text": "早饭鸡蛋饼微信10元"
    }
    """
    text = text.strip()
    if not text:
        raise ValueError('输入为空')

    # 全角数字转半角
    text = text.translate(str.maketrans('０１２３４５６７８９．', '0123456789.'))

    amount = extract_amount(text)
    if amount is None:
        raise ValueError('未能识别金额，请加上"XX元"或"XX块"')

    pay_type = extract_pay_type(text, default_pay_type)
    time = extract_time(text)
    note = extract_note(text, amount, pay_type)

    return {
        'amount': amount,
        'pay_type': pay_type,
        'time': time,
        'note': note,
        'raw_text': text
    }
