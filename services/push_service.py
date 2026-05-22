"""消息推送服务 — 微信订阅消息"""

import time
import requests
import json
from flask import current_app

from models.database import query_one, query_all, execute_insert, execute


# access_token 缓存
_token_cache = {'value': None, 'expires_at': 0}


def get_access_token():
    """获取微信 access_token（带缓存）"""
    now = time.time()
    if _token_cache['value'] and now < _token_cache['expires_at'] - 60:
        return _token_cache['value']

    appid = current_app.config.get('WX_APPID', '')
    secret = current_app.config.get('WX_SECRET', '')

    if not appid or not secret:
        current_app.logger.warning('WX_APPID / WX_SECRET 未配置，跳过 access_token 获取')
        return None

    try:
        r = requests.get(
            'https://api.weixin.qq.com/cgi-bin/token',
            params={
                'grant_type': 'client_credential',
                'appid': appid,
                'secret': secret
            },
            timeout=10
        )
        data = r.json()
        if 'access_token' in data:
            _token_cache['value'] = data['access_token']
            _token_cache['expires_at'] = now + data.get('expires_in', 7200)
            return _token_cache['value']
        else:
            current_app.logger.error(f'获取 access_token 失败: {data}')
            return None
    except Exception as e:
        current_app.logger.error(f'获取 access_token 异常: {e}')
        return None


def send_subscribe_message(user_id, template_id, data, page=None):
    """
    发送微信订阅消息
    user_id: 用户数据库 ID
    template_id: 微信模板 ID (config 中配置)
    data: 模板字段 dict，如 {"thing1": {"value": "..."}, ...}
    page: 点击跳转的小程序页面（可选）
    Returns: (success: bool, error_msg: str)
    """
    token = get_access_token()
    if not token:
        return False, '无法获取 access_token'

    # 获取用户 openid
    user = query_one('SELECT openid FROM users WHERE id = %s', (user_id,))
    if not user:
        return False, '用户不存在'

    body = {
        'touser': user['openid'],
        'template_id': template_id,
        'data': data
    }
    if page:
        body['page'] = page

    try:
        r = requests.post(
            f'https://api.weixin.qq.com/cgi-bin/message/subscribe/send?access_token={token}',
            json=body,
            timeout=10
        )
        result = r.json()

        if result.get('errcode') == 0:
            return True, 'ok'
        else:
            err = f"errcode={result.get('errcode')} errmsg={result.get('errmsg', '')}"
            return False, err
    except Exception as e:
        return False, str(e)


def push_report_to_user(user_id, report_type, period):
    """
    向单个用户推送消费报告
    1. 生成/获取报告数据
    2. 获取用户 push 偏好
    3. 发送订阅消息
    4. 记录 push_log
    """
    from services.report_service import generate_report

    # 检查订阅状态
    settings = query_one(
        'SELECT subscribed FROM user_settings WHERE user_id = %s',
        (user_id,)
    )
    if not settings or not settings['subscribed']:
        return False, '用户未订阅'

    # 生成报告
    report = generate_report(user_id, report_type, period)
    if report['count'] == 0:
        return False, '无消费记录'

    # 构建模板消息
    type_labels = {'month': '月度', 'quarter': '季度', 'year': '年度'}
    label = type_labels.get(report_type, '消费')

    template_id = current_app.config.get(
        f'WX_TEMPLATE_{report_type.upper()}',
        current_app.config.get('WX_TEMPLATE_MONTH', '')
    )

    if not template_id:
        # 开发阶段无模板 ID 时仅记录 log
        _log_push(user_id, None, 'failed', '未配置模板 ID')
        return False, '未配置模板 ID'

    data = {
        'thing1': {'value': f'{label}消费报告'},
        'amount2': {'value': f'¥{report["total"]:.2f}'},
        'thing3': {'value': f'共 {report["count"]} 笔，{report["consumption_days"]} 天消费'},
        'thing4': {'value': report['categories'][0]['name'] if report['categories'] else '无'}
    }

    if report['mom_change'] is not None:
        direction = '↓' if report['mom_change'] <= 0 else '↑'
        data['thing5'] = {'value': f'{direction}{abs(report["mom_change"])}%'}

    success, error = send_subscribe_message(
        user_id, template_id, data,
        page='pages/report/report'
    )

    _log_push(user_id, None, 'success' if success else 'failed', error)
    return success, error


def push_report_to_all(report_type, period):
    """
    向所有订阅用户推送报告
    用于定时任务批量推送
    """
    rows = query_all(
        """SELECT u.id FROM users u
           JOIN user_settings s ON u.id = s.user_id
           WHERE s.subscribed = 1"""
    )

    results = {'total': len(rows), 'success': 0, 'failed': 0}
    for row in rows:
        ok, _ = push_report_to_user(row['id'], report_type, period)
        if ok:
            results['success'] += 1
        else:
            results['failed'] += 1

    return results


def _log_push(user_id, report_id, status, error_msg=''):
    """记录推送日志"""
    execute_insert(
        """INSERT INTO push_logs (user_id, report_id, status, error_msg)
           VALUES (%s, %s, %s, %s)""",
        (user_id, report_id, status, error_msg[:512])
    )
