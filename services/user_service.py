"""用户服务"""

import time
import json
import requests
import jwt
from flask import current_app

from models.database import query_one, execute, execute_insert


def wx_login(code):
    """
    微信小程序登录
    1. code 换 openid + session_key
    2. 查找或创建用户
    3. 确保 user_settings 存在
    4. 生成 JWT token
    """
    if not code:
        raise ValueError('缺少登录凭证 code')

    # 调用微信 code2session 接口
    openid, session_key, unionid = _code2session(code)
    if not openid:
        raise RuntimeError('微信登录失败，请重试')

    # 查找已有用户
    user = query_one('SELECT * FROM users WHERE openid = %s', (openid,))

    if user:
        user_id = user['id']
        # 更新登录信息
        execute(
            'UPDATE users SET unionid = COALESCE(%s, unionid), updated_at = NOW() WHERE id = %s',
            (unionid, user_id)
        )
    else:
        # 创建新用户
        user_id = execute_insert(
            'INSERT INTO users (openid, unionid) VALUES (%s, %s)',
            (openid, unionid)
        )

    # 确保 user_settings 存在
    settings = query_one('SELECT id FROM user_settings WHERE user_id = %s', (user_id,))
    if not settings:
        execute_insert(
            'INSERT INTO user_settings (user_id) VALUES (%s)',
            (user_id,)
        )

    # 生成 JWT
    token = _generate_token(user_id, openid)

    return {
        'token': token,
        'user_id': user_id,
        'is_new': user is None
    }


def get_user_profile(user_id):
    """获取用户信息 + 设置"""
    user = query_one('SELECT * FROM users WHERE id = %s', (user_id,))
    if not user:
        return None

    settings = query_one('SELECT * FROM user_settings WHERE user_id = %s', (user_id,))

    return {
        'user_id': user['id'],
        'nickname': user['nickname'],
        'avatar_url': user['avatar_url'],
        'default_pay_type': settings['default_pay_type'] if settings else '微信支付',
        'custom_categories': json.loads(settings['custom_categories']) if settings and settings['custom_categories'] else None,
        'monthly_budget': float(settings['monthly_budget']) if settings and settings['monthly_budget'] else None,
        'subscribed': bool(settings['subscribed']) if settings else True,
        'created_at': str(user['created_at'])
    }


def update_user_settings(user_id, data):
    """更新用户设置"""
    allowed = {
        'default_pay_type': 'default_pay_type',
        'monthly_budget': 'monthly_budget',
        'subscribed': 'subscribed'
    }

    updates = []
    params = []
    for key, col in allowed.items():
        if key in data:
            updates.append(f'{col} = %s')
            params.append(data[key])

    if 'custom_categories' in data:
        updates.append('custom_categories = %s')
        params.append(json.dumps(data['custom_categories'], ensure_ascii=False))

    if not updates:
        return False

    params.append(user_id)
    sql = f"UPDATE user_settings SET {', '.join(updates)} WHERE user_id = %s"
    execute(sql, params)

    # 如果更新了昵称
    if 'nickname' in data:
        execute('UPDATE users SET nickname = %s WHERE id = %s', (data['nickname'], user_id))

    return True


def dev_login(openid: str = 'dev_user_h5'):
    """
    开发环境登录（跳过微信 code2session）
    需同时满足 DEBUG 模式 + ENABLE_DEV_LOGIN 环境变量
    """
    if not current_app.config.get('DEBUG', False):
        raise RuntimeError('dev login 仅在 DEBUG 模式下可用')
    if not current_app.config.get('ENABLE_DEV_LOGIN', False):
        raise RuntimeError('dev login 未启用')

    user = query_one('SELECT * FROM users WHERE openid = %s', (openid,))
    if user:
        user_id = user['id']
        execute('UPDATE users SET updated_at = NOW() WHERE id = %s', (user_id,))
    else:
        user_id = execute_insert(
            'INSERT INTO users (openid, nickname) VALUES (%s, %s)',
            (openid, 'Dev用户')
        )

    # 确保 settings 存在
    settings = query_one('SELECT id FROM user_settings WHERE user_id = %s', (user_id,))
    if not settings:
        execute_insert('INSERT INTO user_settings (user_id) VALUES (%s)', (user_id,))

    token = _generate_token(user_id, openid)
    return {
        'token': token,
        'user_id': user_id,
        'is_new': user is None
    }


def verify_token(token):
    """验证 JWT token，返回 user_id 或 None"""
    try:
        payload = jwt.decode(
            token,
            current_app.config['SECRET_KEY'],
            algorithms=['HS256']
        )
        return payload['user_id']
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
        return None


# ==================== 内部函数 ====================

def _code2session(code):
    """调用微信 code2session"""
    url = 'https://api.weixin.qq.com/sns/jscode2session'
    params = {
        'appid': current_app.config['WX_APPID'],
        'secret': current_app.config['WX_SECRET'],
        'js_code': code,
        'grant_type': 'authorization_code'
    }
    try:
        r = requests.get(url, params=params, timeout=10)
        data = r.json()
    except Exception:
        return None, None, None

    if 'errcode' in data and data['errcode'] != 0:
        current_app.logger.error(
            'wx code2session error: errcode=%s errmsg=%s',
            data.get('errcode'), data.get('errmsg')
        )
        return None, None, None

    return (
        data.get('openid'),
        data.get('session_key'),
        data.get('unionid')
    )


def _generate_token(user_id, openid):
    """生成 JWT token"""
    payload = {
        'user_id': user_id,
        'openid': openid,
        'iat': int(time.time()),
        'exp': int(time.time()) + current_app.config['JWT_EXPIRE_HOURS'] * 3600
    }
    return jwt.encode(payload, current_app.config['SECRET_KEY'], algorithm='HS256')
