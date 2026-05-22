"""用户相关 API"""

from flask import Blueprint, request, jsonify, g

from extensions import limiter
from services.user_service import (
    wx_login,
    dev_login,
    get_user_profile,
    update_user_settings,
    verify_token
)

user_bp = Blueprint('user', __name__)


# ==================== 鉴权装饰器 ====================

def login_required(f):
    """JWT 鉴权装饰器（验证 token 且确认用户存在于数据库）"""
    from functools import wraps

    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization', '')
        if token.startswith('Bearer '):
            token = token[7:]
        user_id = verify_token(token)
        if not user_id:
            return jsonify({'code': 401, 'msg': '未登录或登录已过期'}), 401

        # 确认用户仍在数据库中存在（防止 DB 重建后 token 仍有效）
        from models.database import query_one
        user = query_one('SELECT id FROM users WHERE id = %s', (user_id,))
        if not user:
            return jsonify({'code': 401, 'msg': '用户不存在，请重新登录'}), 401

        g.user_id = user_id
        return f(*args, **kwargs)
    return decorated


# ==================== 路由 ====================

@user_bp.route('/api/user/login', methods=['POST'])
@limiter.limit('10 per hour')
def login():
    """
    微信登录
    POST /api/user/login
    Body: { "code": "wx.login() 返回的 code" }
    """
    data = request.get_json(silent=True) or {}
    code = data.get('code', '')

    try:
        result = wx_login(code)
        return jsonify({
            'code': 0,
            'msg': 'ok',
            'data': result
        })
    except ValueError as e:
        return jsonify({'code': 400, 'msg': str(e)}), 400
    except RuntimeError as e:
        return jsonify({'code': 500, 'msg': str(e)}), 500


@user_bp.route('/api/dev/login', methods=['POST'])
@limiter.limit('10 per hour')
def dev_login_route():
    """开发环境登录（仅 DEBUG 模式）"""
    try:
        result = dev_login()
        return jsonify({'code': 0, 'msg': 'ok', 'data': result})
    except RuntimeError as e:
        return jsonify({'code': 403, 'msg': str(e)}), 403


@user_bp.route('/api/user/profile', methods=['GET'])
@login_required
def profile():
    """
    获取用户信息
    GET /api/user/profile
    """
    user = get_user_profile(g.user_id)
    if not user:
        return jsonify({'code': 404, 'msg': '用户不存在'}), 404

    return jsonify({
        'code': 0,
        'msg': 'ok',
        'data': user
    })


@user_bp.route('/api/user/settings', methods=['PUT'])
@login_required
def settings():
    """
    更新用户设置
    PUT /api/user/settings
    Body: { "default_pay_type": "微信支付", "subscribed": true, ... }
    """
    data = request.get_json(silent=True) or {}
    ok = update_user_settings(g.user_id, data)

    return jsonify({
        'code': 0 if ok else 400,
        'msg': '已更新' if ok else '未做任何更改'
    })
