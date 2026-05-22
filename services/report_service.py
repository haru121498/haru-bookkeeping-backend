"""报告生成服务 — 月报/季报/年报"""

from datetime import datetime, timedelta
from collections import defaultdict

from models.database import query_one, query_all, execute_insert, execute


CATEGORY_EMOJI = {
    '餐饮': '🍽️', '交通': '🚇', '购物': '🛒', '住房': '🏠',
    '娱乐': '🎬', '医疗': '💊', '教育': '📚', '通讯': '📱', '其他': '📦'
}


def generate_report(user_id, report_type, period):
    """
    生成消费报告
    report_type: 'month' | 'quarter' | 'year'
    period: '2026-05' | '2026-Q2' | '2026'
    """
    start, end = _period_range(report_type, period)

    # 聚合当月数据
    rows = query_all(
        """SELECT amount, category, pay_type, note, record_time
           FROM records
           WHERE user_id = %s AND is_deleted = 0
             AND record_time >= %s AND record_time < %s
           ORDER BY record_time DESC""",
        (user_id, start, end)
    )

    if not rows:
        return _empty_report(user_id, report_type, period)

    total = sum(float(r['amount']) for r in rows)
    count = len(rows)

    # 消费天数
    days = set(r['record_time'].strftime('%Y-%m-%d') for r in rows)

    # 最大单笔
    largest = max(rows, key=lambda r: float(r['amount']))

    # 分类汇总
    cat_map = defaultdict(lambda: {'total': 0, 'count': 0})
    for r in rows:
        cat = r['category']
        cat_map[cat]['total'] += float(r['amount'])
        cat_map[cat]['count'] += 1

    categories = []
    for cat, v in sorted(cat_map.items(), key=lambda x: x[1]['total'], reverse=True):
        categories.append({
            'name': cat,
            'emoji': CATEGORY_EMOJI.get(cat, '📦'),
            'total': round(v['total'], 2),
            'count': v['count'],
            'pct': round(v['total'] / total * 100, 1)
        })

    # 支付方式分布
    pay_map = defaultdict(float)
    for r in rows:
        pay_map[r['pay_type']] += float(r['amount'])
    pay_types = [{'name': k, 'total': round(v, 2)} for k, v in
                 sorted(pay_map.items(), key=lambda x: x[1], reverse=True)]

    # 环比
    mom_change = _calc_mom(user_id, report_type, period, total)

    report = {
        'total': round(total, 2),
        'count': count,
        'consumption_days': len(days),
        'daily_avg': round(total / len(days), 2) if days else 0,
        'largest': {
            'amount': round(float(largest['amount']), 2),
            'category': largest['category'],
            'note': largest['note'] or ''
        },
        'categories': categories,
        'pay_types': pay_types,
        'mom_change': mom_change
    }

    # 写入缓存表
    _cache_report(user_id, report_type, period, report)

    return report


def get_cached_report(user_id, report_type, period):
    """获取已缓存的报告"""
    row = query_one(
        """SELECT data FROM reports
           WHERE user_id = %s AND report_type = %s AND period = %s""",
        (user_id, report_type, period)
    )
    if row:
        import json
        return json.loads(row['data'])
    return None


# ==================== 内部函数 ====================

def _period_range(report_type, period):
    """计算报告期间的起止时间"""
    if report_type == 'month':
        y, m = period.split('-')
        start = datetime(int(y), int(m), 1)
        if int(m) == 12:
            end = datetime(int(y) + 1, 1, 1)
        else:
            end = datetime(int(y), int(m) + 1, 1)
        return start, end

    if report_type == 'year':
        y = int(period)
        return datetime(y, 1, 1), datetime(y + 1, 1, 1)

    if report_type == 'quarter':
        # period: '2026-Q1'
        y, q = period.split('-Q')
        y, q = int(y), int(q)
        start_m = (q - 1) * 3 + 1
        start = datetime(y, start_m, 1)
        end_m = start_m + 3
        if end_m > 12:
            end = datetime(y + 1, end_m - 12, 1)
        else:
            end = datetime(y, end_m, 1)
        return start, end

    raise ValueError(f'Unknown report_type: {report_type}')


def _calc_mom(user_id, report_type, period, current_total):
    """计算环比变化百分比"""
    if report_type == 'month':
        y, m = period.split('-')
        y, m = int(y), int(m)
        if m == 1:
            prev = f'{y-1}-12'
        else:
            prev = f'{y}-{m-1:02d}'
    elif report_type == 'quarter':
        y, q = period.split('-Q')
        y, q = int(y), int(q)
        if q == 1:
            prev = f'{y-1}-Q4'
        else:
            prev = f'{y}-Q{q-1}'
    else:
        # year: 同比
        prev = str(int(period) - 1)

    prev_start, prev_end = _period_range(report_type, prev)
    row = query_one(
        """SELECT COALESCE(SUM(amount), 0) AS total
           FROM records
           WHERE user_id = %s AND is_deleted = 0
             AND record_time >= %s AND record_time < %s""",
        (user_id, prev_start, prev_end)
    )

    if not row or float(row['total']) == 0:
        return None

    prev_total = float(row['total'])
    return round((current_total - prev_total) / prev_total * 100, 1)


def _cache_report(user_id, report_type, period, report):
    """写入 reports 缓存表（覆盖写入）"""
    import json
    execute(
        """REPLACE INTO reports (user_id, report_type, period, data)
           VALUES (%s, %s, %s, %s)""",
        (user_id, report_type, period, json.dumps(report, ensure_ascii=False))
    )


def _empty_report(user_id, report_type, period):
    """空报告"""
    return {
        'total': 0,
        'count': 0,
        'consumption_days': 0,
        'daily_avg': 0,
        'largest': {'amount': 0, 'category': '', 'note': ''},
        'categories': [],
        'pay_types': [],
        'mom_change': None
    }
