"""数据库连接管理"""

import pymysql
from pymysql.cursors import DictCursor
from flask import g, current_app


def get_db():
    """获取当前请求的数据库连接（请求级复用）"""
    if 'db' not in g:
        g.db = pymysql.connect(
            host=current_app.config['DB_HOST'],
            port=current_app.config['DB_PORT'],
            user=current_app.config['DB_USER'],
            password=current_app.config['DB_PASSWORD'],
            database=current_app.config['DB_NAME'],
            charset='utf8mb4',
            cursorclass=DictCursor,
            autocommit=False
        )
    return g.db


def close_db(exception=None):
    """关闭数据库连接"""
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_db(app):
    """注册数据库生命周期钩子"""
    app.teardown_appcontext(close_db)


def execute(sql, params=None):
    """执行写操作，返回影响行数"""
    db = get_db()
    with db.cursor() as cursor:
        cursor.execute(sql, params)
        db.commit()
        return cursor.rowcount


def execute_insert(sql, params=None):
    """执行 INSERT，返回自增 ID"""
    db = get_db()
    with db.cursor() as cursor:
        cursor.execute(sql, params)
        db.commit()
        return cursor.lastrowid


def query_one(sql, params=None):
    """查询单行"""
    db = get_db()
    with db.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchone()


def query_all(sql, params=None):
    """查询多行"""
    db = get_db()
    with db.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall()
