# -*- coding: utf-8 -*-
"""
系统配置文件
├── GUI 常量：窗口标题、尺寸、配色、分析维度定义
└── 爬虫常量：URL 模板、搜索关键词、请求参数
    （与 spider.py 内部重复定义，用于模块间共享配置）
"""

import random
import os

# ──────────────────────────────────────────────────────
#  应用级配置 (main.py 使用)
# ──────────────────────────────────────────────────────

WINDOW_TITLE = '招聘数据分析系统 - 数据处理与应用项目实训'
WINDOW_WIDTH = 1400          # 默认窗口宽度 (px)
WINDOW_HEIGHT = 900          # 默认窗口高度 (px)

# 图表通用色板 (10 色 Material Design 风格)
CHART_COLORS = [
    '#2196F3', '#4CAF50', '#FF9800', '#E91E63', '#9C27B0',
    '#00BCD4', '#FF5722', '#795548', '#607D8B', '#CDDC39',
]

# 分析维度 → 图表名称映射 (左侧导航栏 + 顶部标签页)
# 每组 (维度名, [图表1, 图表2, ...])
ANALYSIS_DIMENSIONS = [
    ('薪资分析',    ['薪资分布直方图', '城市薪资箱线图', '学历-薪资柱状图', '行业薪资对比']),
    ('地域分析',    ['城市岗位数量TOP10', '城市×行业热力图', '城市-行业-薪资气泡图']),
    ('学历与经验',  ['学历要求分布饼图', '经验要求分布饼图', '城市学历交叉分析']),
    ('技能与行业',  ['热门技能TOP20', '技能薪资关联', '行业岗位分布', '公司招聘岗位TOP10']),
]

# ──────────────────────────────────────────────────────
#  爬虫配置 (spider.py 使用)
# ──────────────────────────────────────────────────────

from urllib.parse import quote

# 目标网站搜索 URL 模板 (实习僧)
BASE_URL = "https://www.shixiseng.com/interns?keyword={}&city=%E5%85%A8%E5%9B%BD&page={}"

# 搜索关键词 (会逐一爬取)
KEYWORDS = ["Python", "数据分析", "爬虫", "后端"]

# User-Agent 池 (随机选取，降低被封风险)
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
]

# 请求控制参数
REQUEST_DELAY_MIN = 1      # 最小请求间隔 (秒)
REQUEST_DELAY_MAX = 3      # 最大请求间隔 (秒)
TIMEOUT = 10               # HTTP 超时 (秒)
MAX_RETRIES = 2            # 最大重试次数
MAX_PAGES = 3              # 每个关键词最大爬取页数
TARGET_COUNT = 300         # 目标数据量 (条)


def get_headers():
    """构造随机 User-Agent 的 HTTP 请求头"""
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Accept-Encoding": "gzip, deflate",
        "Connection": "keep-alive",
    }


def get_url(keyword, page):
    """根据关键词和页码生成搜索页 URL"""
    return BASE_URL.format(quote(keyword), page)
