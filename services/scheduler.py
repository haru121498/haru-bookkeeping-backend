"""定时任务调度 — APScheduler 管理报告生成 & 推送"""

from datetime import datetime, date, timedelta
from apscheduler.schedulers.background import BackgroundScheduler

from services.report_service import generate_report
from services.push_service import push_report_to_all

scheduler = BackgroundScheduler()


def init_scheduler(app):
    """注册所有定时任务"""
    # 每月 1 日 9:00 生成上月报告并推送
    scheduler.add_job(
        _monthly_report,
        'cron',
        day=1,
        hour=9,
        minute=0,
        id='monthly_report',
        kwargs={'app': app}
    )

    # 每季第 1 天 9:00
    scheduler.add_job(
        _quarterly_report,
        'cron',
        month='1,4,7,10',
        day=1,
        hour=9,
        minute=0,
        id='quarterly_report',
        kwargs={'app': app}
    )

    # 每年 1 月 1 日 10:00
    scheduler.add_job(
        _yearly_report,
        'cron',
        month=1,
        day=1,
        hour=10,
        minute=0,
        id='yearly_report',
        kwargs={'app': app}
    )

    scheduler.start()
    app.logger.info('定时任务已启动')


def _monthly_report(app):
    """生成上月月报"""
    with app.app_context():
        yesterday = date.today() - timedelta(days=1)
        period = yesterday.strftime('%Y-%m')  # 实际是上月
        app.logger.info(f'开始生成月报: {period}')
        results = push_report_to_all('month', period)
        app.logger.info(f'月报 {period} 推送完成: {results}')


def _quarterly_report(app):
    """生成上季季报"""
    with app.app_context():
        today = date.today()
        # 上季度
        q = (today.month - 1) // 3
        if q == 0:
            period = f'{today.year - 1}-Q4'
        else:
            period = f'{today.year}-Q{q}'
        app.logger.info(f'开始生成季报: {period}')
        results = push_report_to_all('quarter', period)
        app.logger.info(f'季报 {period} 推送完成: {results}')


def _yearly_report(app):
    """生成上年年报"""
    with app.app_context():
        period = str(date.today().year - 1)
        app.logger.info(f'开始生成年报: {period}')
        results = push_report_to_all('year', period)
        app.logger.info(f'年报 {period} 推送完成: {results}')


def _run_now(report_type):
    """手动触发报告生成 & 推送（调试用）"""
    from flask import current_app
    yesterday = date.today() - timedelta(days=1)
    if report_type == 'month':
        period = yesterday.strftime('%Y-%m')
    elif report_type == 'quarter':
        q = (yesterday.month - 1) // 3 + 1
        period = f'{yesterday.year}-Q{q}'
    else:
        period = str(yesterday.year)
    return push_report_to_all(report_type, period)
