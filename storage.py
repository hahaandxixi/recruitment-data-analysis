# -*- coding: utf-8 -*-
"""
数据存储模块
├── database: SQLite3 数据库操作（建表、增删查）
└── exporter: CSV / Excel 文件导出
"""

import sqlite3
import pandas as pd
import os

# ──── 数据库层 ────────────────────────────────────────

# 数据库文件路径 (项目根目录下的 jobs.db)
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'jobs.db')


def get_connection():
    """建立 SQLite 连接，返回 Row 对象可读性更高的连接"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row     # 查询结果以 Row 对象返回，可用 row['col'] 访问
    return conn


def create_table():
    """创建 jobs 表 (IF NOT EXISTS 保证幂等)"""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_title TEXT NOT NULL,         -- 岗位名称
            company_name TEXT NOT NULL,       -- 公司名称
            city TEXT,                        -- 城市
            salary_min REAL,                  -- 最低月薪 (K)
            salary_max REAL,                  -- 最高月薪 (K)
            salary_avg REAL,                  -- 平均月薪 (K) = (min+max)/2
            education TEXT,                   -- 学历要求
            experience TEXT,                  -- 经验要求
            job_description TEXT,             -- 岗位描述
            skills_tags TEXT,                 -- 技能标签 (逗号分隔)
            company_size TEXT,                -- 公司规模
            industry TEXT,                    -- 行业
            pub_date TEXT,                    -- 发布日期
            welfare_tags TEXT,                -- 福利标签 (逗号分隔)
            enterprise_type TEXT              -- 企业类型 (外资/国有/民营/其他)
        )
    ''')
    conn.commit()
    conn.close()


def insert_jobs(data_list):
    """
    批量插入招聘数据 (参数化查询防 SQL 注入)
    使用 INSERT OR REPLACE 处理重复数据
    """
    conn = get_connection()
    cur = conn.cursor()
    cur.executemany('''
        INSERT OR REPLACE INTO jobs
        (job_title, company_name, city, salary_min, salary_max, salary_avg,
         education, experience, job_description, skills_tags, company_size,
         industry, pub_date, welfare_tags, enterprise_type)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', [
        (
            d.get('job_title', ''),
            d.get('company_name', ''),
            d.get('city', ''),
            d.get('salary_min', 0),
            d.get('salary_max', 0),
            d.get('salary_avg', 0),
            d.get('education', ''),
            d.get('experience', ''),
            d.get('job_description', ''),
            d.get('skills_tags', ''),
            d.get('company_size', ''),
            d.get('industry', ''),
            str(d.get('pub_date', '')),   # 日期统一转字符串存储
            d.get('welfare_tags', ''),
            d.get('enterprise_type', '')
        )
        for d in data_list
    ])
    conn.commit()
    conn.close()


def load_dataframe():
    """从数据库加载全部数据为 pandas DataFrame"""
    conn = get_connection()
    df = pd.read_sql_query('SELECT * FROM jobs', conn)
    conn.close()
    return df


def get_job_count():
    """查询数据库中的岗位总数"""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute('SELECT COUNT(*) FROM jobs')
    count = cur.fetchone()[0]
    conn.close()
    return count


def clear_table():
    """清空 jobs 表全部数据"""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute('DELETE FROM jobs')
    conn.commit()
    conn.close()


# ──── 导出层 ──────────────────────────────────────────

# 导出文件目录 (项目根目录上一级的 data/ 目录)
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data')


def export_to_csv(df, filename='jobs_export.csv'):
    """
    导出 DataFrame 为 CSV 文件
    使用 UTF-8 BOM 编码 (utf-8-sig)，确保 Excel 直接打开中文不乱码
    """
    os.makedirs(DATA_DIR, exist_ok=True)
    filepath = os.path.join(DATA_DIR, filename)
    df.to_csv(filepath, index=False, encoding='utf-8-sig')
    return filepath


def import_from_csv(filepath):
    """从 CSV 文件导入为 DataFrame (UTF-8 BOM 兼容)"""
    return pd.read_csv(filepath, encoding='utf-8-sig')


def export_to_excel(df, filename='jobs_export.xlsx'):
    """
    导出 DataFrame 为 Excel 文件
    使用 openpyxl 引擎，不写入行索引
    """
    os.makedirs(DATA_DIR, exist_ok=True)
    filepath = os.path.join(DATA_DIR, filename)
    df.to_excel(filepath, index=False, engine='openpyxl')
    return filepath
