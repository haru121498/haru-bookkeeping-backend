"""应用配置"""

import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    # Flask
    SECRET_KEY = os.getenv('SECRET_KEY', 'haru-dev-secret-key-change-in-production')

    # MySQL
    DB_HOST = os.getenv('DB_HOST', '127.0.0.1')
    DB_PORT = int(os.getenv('DB_PORT', 3306))
    DB_USER = os.getenv('DB_USER', 'root')
    DB_PASSWORD = os.getenv('DB_PASSWORD', '')
    DB_NAME = os.getenv('DB_NAME', 'haru_bookkeeping')

    # 微信小程序
    WX_APPID = os.getenv('WX_APPID', '')
    WX_SECRET = os.getenv('WX_SECRET', '')

    # JWT
    JWT_EXPIRE_HOURS = int(os.getenv('JWT_EXPIRE_HOURS', 720))  # 默认 30 天

    # 数据库连接池
    DB_POOL_SIZE = int(os.getenv('DB_POOL_SIZE', 5))
    DB_POOL_RECYCLE = int(os.getenv('DB_POOL_RECYCLE', 3600))

    # 微信订阅消息模板 ID
    WX_TEMPLATE_MONTH = os.getenv('WX_TEMPLATE_MONTH', '')
    WX_TEMPLATE_QUARTER = os.getenv('WX_TEMPLATE_QUARTER', '')
    WX_TEMPLATE_YEAR = os.getenv('WX_TEMPLATE_YEAR', '')

    # 定时任务开关（开发环境默认关闭）
    ENABLE_SCHEDULER = os.getenv('ENABLE_SCHEDULER', '0') == '1'

    # 开发登录开关（生产环境必须为 0，额外安全门控）
    ENABLE_DEV_LOGIN = os.getenv('ENABLE_DEV_LOGIN', '0') == '1'

    # 限流器
    RATELIMIT_HEADERS_ENABLED = True
    RATELIMIT_STORAGE_URL = os.getenv('RATELIMIT_STORAGE_URL', 'memory://')
