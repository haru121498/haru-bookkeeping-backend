"""用户反馈 API"""

from flask import Blueprint, request, jsonify, g

from extensions import limiter
from api.user import login_required
from models.database import execute_insert

feedback_bp = Blueprint('feedback', __name__)


@feedback_bp.route('/api/feedback', methods=['POST'])
@limiter.limit('5 per day')
@login_required
def submit_feedback():
    """
    提交用户反馈
    POST /api/feedback
    Body: { "content": "建议增加...", "contact": "微信号（选填）" }
    """
    data = request.get_json(silent=True) or {}
    content = (data.get('content') or '').strip()
    if not content:
        return jsonify({'code': 400, 'msg': '请输入反馈内容'}), 400

    contact = (data.get('contact') or '').strip()

    execute_insert(
        """INSERT INTO feedbacks (user_id, content, contact)
           VALUES (%s, %s, %s)""",
        (g.user_id, content[:2000], contact[:200])
    )

    return jsonify({'code': 0, 'msg': '感谢反馈！'})
