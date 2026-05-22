"""Haru记账本 — Flask 后端入口"""

import os
from flask import Flask, jsonify
from flask_cors import CORS

from config import Config
from extensions import limiter
from models.database import init_db
from api.user import user_bp
from api.record import record_bp
from api.report import report_bp
from api.feedback import feedback_bp


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    # 从环境变量读取 DEBUG（默认生产模式关闭）
    debug = os.getenv('FLASK_DEBUG', '0') == '1'
    app.config['DEBUG'] = debug

    # 限流器
    limiter.init_app(app)

    # CORS
    CORS(app, resources={r"/api/*": {"origins": "*"}})

    # 数据库
    init_db(app)

    # 注册蓝图
    app.register_blueprint(user_bp)
    app.register_blueprint(record_bp)
    app.register_blueprint(report_bp)
    app.register_blueprint(feedback_bp)

    # 定时任务（生产环境启动）
    if not app.config.get('DEBUG', False) or app.config.get('ENABLE_SCHEDULER', False):
        try:
            from services.scheduler import init_scheduler
            init_scheduler(app)
        except Exception as e:
            app.logger.warning(f'定时任务启动失败: {e}')

    # 健康检查
    @app.route('/api/health')
    def health():
        return jsonify({'code': 0, 'msg': 'ok', 'service': 'haru-bookkeeping'})

    # 全局错误处理
    @app.errorhandler(404)
    def not_found(e):
        return jsonify({'code': 404, 'msg': '接口不存在'}), 404

    @app.errorhandler(500)
    def server_error(e):
        return jsonify({'code': 500, 'msg': '服务器内部错误'}), 500

    return app


if __name__ == '__main__':
    app = create_app()
    debug = os.getenv('FLASK_DEBUG', '0') == '1'
    app.run(host='0.0.0.0', port=5000, debug=debug)
