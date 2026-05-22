-- Haru记账本 数据库初始化脚本
-- 适用: MySQL 8.0+

CREATE DATABASE IF NOT EXISTS haru_bookkeeping
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE haru_bookkeeping;

-- ==================== 用户表 ====================
CREATE TABLE IF NOT EXISTS users (
    id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    openid      VARCHAR(64)  NOT NULL COMMENT '微信 openid',
    unionid     VARCHAR(64)  DEFAULT NULL COMMENT '微信 unionid（跨应用）',
    nickname    VARCHAR(64)  DEFAULT '' COMMENT '用户昵称',
    avatar_url  VARCHAR(512) DEFAULT '' COMMENT '头像 URL',
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    UNIQUE KEY uk_openid (openid)
) ENGINE=InnoDB COMMENT='用户表';


-- ==================== 用户设置表 ====================
CREATE TABLE IF NOT EXISTS user_settings (
    id                BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id           BIGINT UNSIGNED NOT NULL COMMENT '用户 ID',
    default_pay_type  VARCHAR(16)  NOT NULL DEFAULT '微信支付' COMMENT '默认支付方式',
    custom_categories JSON         DEFAULT NULL COMMENT '自定义分类映射',
    monthly_budget    DECIMAL(12,2) DEFAULT NULL COMMENT '月预算',
    subscribed        TINYINT(1)   NOT NULL DEFAULT 1 COMMENT '是否订阅消息推送',

    UNIQUE KEY uk_user_id (user_id),
    CONSTRAINT fk_settings_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB COMMENT='用户设置表';


-- ==================== 记账记录表 ====================
CREATE TABLE IF NOT EXISTS records (
    id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id     BIGINT UNSIGNED NOT NULL COMMENT '用户 ID',
    amount      DECIMAL(12,2)   NOT NULL COMMENT '金额（元）',
    category    VARCHAR(16)     NOT NULL COMMENT '分类',
    pay_type    VARCHAR(16)     NOT NULL DEFAULT '微信支付' COMMENT '支付方式',
    note        VARCHAR(256)    DEFAULT '' COMMENT '备注',
    record_time DATETIME        NOT NULL COMMENT '消费时间',
    is_deleted  TINYINT(1)      NOT NULL DEFAULT 0 COMMENT '软删除标记',
    created_at  DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,

    INDEX idx_user_time (user_id, record_time),
    INDEX idx_user_category (user_id, category),
    CONSTRAINT fk_record_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB COMMENT='记账记录表';


-- ==================== 报告缓存表 ====================
CREATE TABLE IF NOT EXISTS reports (
    id           BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id      BIGINT UNSIGNED NOT NULL COMMENT '用户 ID',
    report_type  ENUM('month', 'quarter', 'year') NOT NULL COMMENT '报告类型',
    period       VARCHAR(7)   NOT NULL COMMENT '报告期间（如 2026-05）',
    data         JSON         NOT NULL COMMENT '报告数据（JSON）',
    generated_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,

    UNIQUE KEY uk_user_report (user_id, report_type, period),
    CONSTRAINT fk_report_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB COMMENT='报告缓存表';


-- ==================== 推送日志表 ====================
CREATE TABLE IF NOT EXISTS push_logs (
    id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id     BIGINT UNSIGNED NOT NULL COMMENT '用户 ID',
    report_id   BIGINT UNSIGNED DEFAULT NULL COMMENT '关联报告 ID',
    status      ENUM('pending', 'success', 'failed') NOT NULL DEFAULT 'pending',
    error_msg   VARCHAR(512)  DEFAULT '' COMMENT '失败原因',
    sent_at     DATETIME      DEFAULT NULL COMMENT '发送时间',
    created_at  DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,

    INDEX idx_user_sent (user_id, created_at),
    CONSTRAINT fk_push_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_push_report FOREIGN KEY (report_id) REFERENCES reports(id) ON DELETE SET NULL
) ENGINE=InnoDB COMMENT='推送日志表';


-- ==================== 用户反馈表 ====================
CREATE TABLE IF NOT EXISTS feedbacks (
    id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id     BIGINT UNSIGNED NOT NULL COMMENT '用户 ID',
    content     TEXT           NOT NULL COMMENT '反馈内容',
    contact     VARCHAR(200)   DEFAULT '' COMMENT '联系方式（选填）',
    created_at  DATETIME       NOT NULL DEFAULT CURRENT_TIMESTAMP,

    INDEX idx_user_feedback (user_id, created_at),
    CONSTRAINT fk_feedback_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB COMMENT='用户反馈表';
