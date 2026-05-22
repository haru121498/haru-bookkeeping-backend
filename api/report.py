"""报告相关 API — 查询报告 & 手动触发"""

from flask import Blueprint, request, jsonify, g

from extensions import limiter
from api.user import login_required
from services.report_service import generate_report, get_cached_report


report_bp = Blueprint('report', __name__)


@report_bp.route('/api/report/<report_type>/<period>', methods=['GET'])
@login_required
def get_report(report_type, period):
    """
    获取消费报告（优先读缓存，无缓存则实时生成）
    GET /api/report/month/2026-05
    GET /api/report/quarter/2026-Q2
    GET /api/report/year/2026
    """
    if report_type not in ('month', 'quarter', 'year'):
        return jsonify({'code': 400, 'msg': 'report_type 仅支持 month/quarter/year'}), 400

    report = get_cached_report(g.user_id, report_type, period)
    if not report:
        report = generate_report(g.user_id, report_type, period)

    return jsonify({
        'code': 0,
        'msg': 'ok',
        'data': report
    })


@report_bp.route('/api/report/<report_type>/<period>/generate', methods=['POST'])
@limiter.limit('10 per hour')
@login_required
def force_generate(report_type, period):
    """强制重新生成报告（不回读缓存）"""
    if report_type not in ('month', 'quarter', 'year'):
        return jsonify({'code': 400, 'msg': 'report_type 仅支持 month/quarter/year'}), 400

    report = generate_report(g.user_id, report_type, period)
    return jsonify({
        'code': 0,
        'msg': '报告已生成',
        'data': report
    })
