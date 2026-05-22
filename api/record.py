"""记账记录相关 API — NLP 解析 + CRUD"""

from datetime import datetime, timezone

from flask import Blueprint, request, jsonify, g

from extensions import limiter
from api.user import login_required
from services.nlp_service import parse_expense
from services.category_service import match_category, learn_override, get_all_categories
from models.database import query_one, query_all, execute, execute_insert

record_bp = Blueprint('record', __name__)


def _to_mysql_datetime(val):
    """将 ISO 8601 时间字符串转为 MySQL datetime 格式"""
    if not val:
        return None
    # 去掉末尾 Z，替换 T 为空格，截断到秒
    s = str(val).replace('Z', '').replace('z', '')
    if 'T' in s:
        s = s.replace('T', ' ')
    # 截断到秒: "2026-05-02 11:09:19.410" → "2026-05-02 11:09:19"
    if '.' in s:
        s = s[:s.index('.')]
    return s


# ==================== NLP 解析 ====================

@record_bp.route('/api/record/parse', methods=['POST'])
@limiter.limit('20 per minute')
@login_required
def parse():
    """
    解析一句话消费描述
    POST /api/record/parse
    Body: { "text": "早饭鸡蛋饼微信10元" }

    返回: {
        "amount": 10.00,
        "category": "餐饮",
        "category_emoji": "🍽️",
        "pay_type": "微信支付",
        "time": "2026-05-02T08:15:00",
        "note": "鸡蛋饼",
        "confidence": "high"
    }
    """
    data = request.get_json(silent=True) or {}
    text = data.get('text', '').strip()

    if not text:
        return jsonify({'code': 400, 'msg': '请输入消费描述'}), 400

    try:
        parsed = parse_expense(text)
    except ValueError as e:
        return jsonify({'code': 400, 'msg': str(e)}), 400

    # 获取用户默认支付方式
    settings = query_one(
        'SELECT default_pay_type FROM user_settings WHERE user_id = %s',
        (g.user_id,)
    )
    if settings and not data.get('text', '').count(parsed['pay_type']):
        pass  # 使用解析结果

    # 分类匹配
    cat = match_category(text, g.user_id)

    return jsonify({
        'code': 0,
        'msg': 'ok',
        'data': {
            'amount': parsed['amount'],
            'category': cat['name'],
            'category_emoji': cat['emoji'],
            'pay_type': parsed['pay_type'],
            'time': parsed['time'].strftime('%Y-%m-%dT%H:%M:%S'),
            'note': parsed['note'],
            'confidence': cat['confidence']
        }
    })


# ==================== 创建记账 ====================

@record_bp.route('/api/record', methods=['POST'])
@limiter.limit('30 per minute')
@login_required
def create():
    """
    创建记账记录
    POST /api/record
    Body: {
        "amount": 10.00, "category": "餐饮", "pay_type": "微信支付",
        "note": "鸡蛋饼", "record_time": "2026-05-02T08:15:00",
        "raw_text": "早饭鸡蛋饼微信10元"  // 可选，用于学习
    }
    """
    data = request.get_json(silent=True) or {}

    # 必填校验
    amount = data.get('amount')
    category = data.get('category')
    if amount is None or not category:
        return jsonify({'code': 400, 'msg': '缺少必填字段 amount/category'}), 400

    try:
        amount = round(float(amount), 2)
        if amount <= 0 or amount > 999999:
            raise ValueError
    except (ValueError, TypeError):
        return jsonify({'code': 400, 'msg': '金额不合法'}), 400

    pay_type = data.get('pay_type', '微信支付')
    note = data.get('note', '')
    record_time = data.get('record_time') or data.get('time')
    raw_text = data.get('raw_text', '')

    # 用户手动修改了分类 → 学习偏好
    if raw_text and category != '其他':
        # 从 raw_text 中提取关键词并记录偏好
        from services.category_service import match_category
        auto_cat = match_category(raw_text, g.user_id)
        if auto_cat['name'] != category:
            # 用户改了分类，记录偏好
            learn_override(g.user_id, raw_text, category)

    record_id = execute_insert(
        '''INSERT INTO records (user_id, amount, category, pay_type, note, record_time)
           VALUES (%s, %s, %s, %s, %s, %s)''',
        (g.user_id, amount, category, pay_type, note, _to_mysql_datetime(record_time))
    )

    return jsonify({
        'code': 0,
        'msg': '记账成功',
        'data': {'id': record_id}
    })


# ==================== 账单列表 ====================

@record_bp.route('/api/records', methods=['GET'])
@login_required
def list_records():
    """
    获取账单列表（按月分组）
    GET /api/records?month=2026-05&page=1&page_size=20&keyword=外卖
    """
    month = request.args.get('month', '')  # "2026-05"
    page = int(request.args.get('page', 1))
    page_size = int(request.args.get('page_size', 20))
    keyword = request.args.get('keyword', '')

    conditions = ['user_id = %s', 'is_deleted = 0']
    params = [g.user_id]

    if month:
        conditions.append("DATE_FORMAT(record_time, '%%Y-%%m') = %s")
        params.append(month)

    if keyword:
        conditions.append('(note LIKE %s OR category LIKE %s)')
        kw = f'%{keyword}%'
        params.extend([kw, kw])

    where = ' AND '.join(conditions)

    # 查询总数
    count_row = query_one(f'SELECT COUNT(*) AS total FROM records WHERE {where}', params)
    total = count_row['total'] if count_row else 0

    # 分页查询
    offset = (page - 1) * page_size
    rows = query_all(
        f'''SELECT id, amount, category, pay_type, note, record_time, created_at
            FROM records
            WHERE {where}
            ORDER BY record_time DESC, id DESC
            LIMIT %s OFFSET %s''',
        params + [page_size, offset]
    )

    # 将 datetime 对象转为 ISO 字符串，确保前端可解析
    for r in rows:
        if hasattr(r['record_time'], 'isoformat'):
            r['record_time'] = r['record_time'].isoformat()
        if hasattr(r.get('created_at'), 'isoformat'):
            r['created_at'] = r['created_at'].isoformat()

    return jsonify({
        'code': 0,
        'msg': 'ok',
        'data': {
            'list': rows,
            'total': total,
            'page': page,
            'page_size': page_size
        }
    })


# ==================== 更新/删除 ====================

@record_bp.route('/api/record/<int:record_id>', methods=['PUT'])
@limiter.limit('30 per minute')
@login_required
def update(record_id):
    """更新记账记录"""
    data = request.get_json(silent=True) or {}
    record = query_one(
        'SELECT * FROM records WHERE id = %s AND user_id = %s AND is_deleted = 0',
        (record_id, g.user_id)
    )
    if not record:
        return jsonify({'code': 404, 'msg': '记录不存在'}), 404

    allowed = ['amount', 'category', 'pay_type', 'note', 'record_time']
    updates = []
    params = []
    for key in allowed:
        if key in data:
            updates.append(f'{key} = %s')
            val = data[key]
            if key == 'record_time':
                val = _to_mysql_datetime(val)
            params.append(val)

    if not updates:
        return jsonify({'code': 400, 'msg': '未做任何更改'}), 400

    params.extend([record_id, g.user_id])
    execute(
        f'UPDATE records SET {", ".join(updates)} WHERE id = %s AND user_id = %s',
        params
    )

    return jsonify({'code': 0, 'msg': '已更新'})


@record_bp.route('/api/record/<int:record_id>', methods=['DELETE'])
@limiter.limit('30 per minute')
@login_required
def delete(record_id):
    """删除记账记录（软删除）"""
    affected = execute(
        'UPDATE records SET is_deleted = 1 WHERE id = %s AND user_id = %s AND is_deleted = 0',
        (record_id, g.user_id)
    )
    if affected == 0:
        return jsonify({'code': 404, 'msg': '记录不存在'}), 404

    return jsonify({'code': 0, 'msg': '已删除'})


# ==================== 分类 ====================

@record_bp.route('/api/categories', methods=['GET'])
def categories():
    """获取全部分类"""
    return jsonify({
        'code': 0,
        'msg': 'ok',
        'data': get_all_categories()
    })
