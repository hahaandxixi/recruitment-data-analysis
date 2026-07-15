# -*- coding: utf-8 -*-
"""
数据处理模块
├── cleaner:    数据清洗 (去重、去空、类型标准化、城市规范化)
├── analyzer:   数据分析 (17 个统计函数，覆盖薪资/地域/学历/经验/行业)
└── tokenizer:  中文分词 (jieba 分词 + 停用词过滤 + 技能标签解析)
"""

import pandas as pd
import numpy as np
import re
from collections import Counter

try:
    import jieba
except ImportError:
    jieba = None

# ══════════════════════════════════════════════════════
#  cleaner — 数据清洗
# ══════════════════════════════════════════════════════

# 已知城市列表 (用于标准化)
_KNOWN_CITIES = {
    '北京', '上海', '深圳', '广州', '杭州', '成都',
    '南京', '武汉', '西安', '苏州',
}

# 城市名别名映射 (如 "上海市" → "上海")
_CITY_ALIAS = {
    '北京市': '北京', '上海市': '上海', '深圳市': '深圳',
    '广州市': '广州', '杭州市': '杭州', '成都市': '成都',
    '南京市': '南京', '武汉市': '武汉', '西安市': '西安',
    '苏州市': '苏州',
}

# 企业类型识别关键词
_FOREIGN_KEYWORDS = ['外资', '外企', '欧美', '日企', '德资', '美资']
_STATE_KEYWORDS = ['中国', '国家', '央企', '国企', '中建', '中石油', '中石化', '中铁', '中电', '国网', '华能']

# DataFrame 必要的列名
_REQUIRED_COLS = ['job_title', 'company_name', 'salary_min', 'salary_max']


def clean_data(df):
    """
    清洗招聘数据流水线
    步骤: 检查列完整性 → 去重 → 去空 → 城市标准化 →
          薪资数值化 → 缺省填充 → 日期转换 → 企业类型分类
    Returns: 清洗后的 DataFrame
    """
    # 1. 列完整性检查
    missing = [c for c in _REQUIRED_COLS if c not in df.columns]
    if missing:
        raise ValueError(f"DataFrame缺少必要列: {missing}")

    df = df.copy()

    # 2. 去重 (同公司同岗位只保留一条)
    df = df.drop_duplicates(subset=['job_title', 'company_name'])

    # 3. 关键列空值剔除
    df = df.dropna(subset=['job_title', 'company_name', 'salary_min', 'salary_max'])

    # 4. 城市名标准化 (别名映射 + 前缀匹配)
    if 'city' in df.columns:
        df['city'] = df['city'].apply(normalize_city)
    else:
        df['city'] = '其他'

    # 5. 薪资转数值型，计算月均薪资 (K)
    df['salary_min'] = pd.to_numeric(df['salary_min'], errors='coerce')
    df['salary_max'] = pd.to_numeric(df['salary_max'], errors='coerce')
    df['salary_avg'] = (df['salary_min'] + df['salary_max']) / 2
    df = df.dropna(subset=['salary_avg'])

    # 6. 缺省字段填充
    for col, default in [
        ('experience', '不限'), ('education', '不限'),
        ('industry', '其他'), ('company_size', '未知'),
    ]:
        if col in df.columns:
            df[col] = df[col].fillna(default)
        else:
            df[col] = default

    # 7. 日期列转 datetime
    if 'pub_date' in df.columns:
        df['pub_date'] = pd.to_datetime(df['pub_date'], errors='coerce')

    # 8. 企业类型自动分类 (基于公司名关键词)
    df['enterprise_type'] = df['company_name'].apply(categorize_enterprise)

    return df


def normalize_city(city_name):
    """
    标准化城市名称
    1. 别名映射 (如 "北京市" → "北京")
    2. 前缀匹配 (如 "北京-朝阳区" → "北京")
    3. 取 '-' 分隔的首段
    """
    if pd.isna(city_name):
        return '其他'
    city = str(city_name).strip()
    if city in _CITY_ALIAS:
        return _CITY_ALIAS[city]
    # 前缀匹配 (最长优先)
    if any(city.startswith(c) for c in _KNOWN_CITIES):
        for c in sorted(_KNOWN_CITIES, key=len, reverse=True):
            if city.startswith(c):
                return c
    return city.split('-')[0].strip() if '-' in city else city


def categorize_enterprise(company_name):
    """
    根据公司名称关键词判断企业类型
    匹配优先级: 外资关键词 > 国有关键词 > 民营
    """
    if pd.isna(company_name):
        return '其他'
    name = str(company_name)
    for kw in _FOREIGN_KEYWORDS:
        if kw in name:
            return '外资企业'
    for kw in _STATE_KEYWORDS:
        if kw in name:
            return '国有企业'
    return '民营企业'


# ══════════════════════════════════════════════════════
#  analyzer — 数据分析 (17 个函数)
# ══════════════════════════════════════════════════════

def _safe_stats(series):
    """空安全统计计算：均值、中位数、最小值、最大值、计数"""
    if series is None or len(series) == 0:
        return {'mean': 0, 'median': 0, 'min': 0, 'max': 0, 'count': 0}
    return {
        'mean': round(float(series.mean()), 2),
        'median': round(float(series.median()), 2),
        'min': round(float(series.min()), 2),
        'max': round(float(series.max()), 2),
        'count': int(series.count()),
    }


def get_salary_stats(df):
    """
    全维度薪资统计
    Returns: { overall, by_city, by_education, by_experience, by_industry }
    """
    if df is None or df.empty or 'salary_avg' not in df.columns:
        return {}

    result = {
        'overall': _safe_stats(df['salary_avg']),
        'by_city': {},
        'by_education': {},
        'by_experience': {},
        'by_industry': {},
    }

    if 'city' in df.columns:
        for city, group in df.groupby('city'):
            result['by_city'][city] = _safe_stats(group['salary_avg'])

    if 'education' in df.columns:
        for edu, group in df.groupby('education'):
            result['by_education'][edu] = _safe_stats(group['salary_avg'])

    if 'experience' in df.columns:
        for exp, group in df.groupby('experience'):
            result['by_experience'][exp] = _safe_stats(group['salary_avg'])

    if 'industry' in df.columns:
        for ind, group in df.groupby('industry'):
            result['by_industry'][ind] = _safe_stats(group['salary_avg'])

    return result


def get_city_distribution(df):
    """城市岗位数量分布 (降序)"""
    if df is None or df.empty or 'city' not in df.columns:
        return pd.Series(dtype=int)
    return df['city'].value_counts().sort_values(ascending=False)


def get_education_distribution(df):
    """学历要求分布"""
    if df is None or df.empty or 'education' not in df.columns:
        return pd.Series(dtype=int)
    return df['education'].value_counts()


def get_experience_distribution(df):
    """经验要求分布"""
    if df is None or df.empty or 'experience' not in df.columns:
        return pd.Series(dtype=int)
    return df['experience'].value_counts()


def get_industry_distribution(df):
    """行业分布"""
    if df is None or df.empty or 'industry' not in df.columns:
        return pd.Series(dtype=int)
    return df['industry'].value_counts()


def get_salary_by_education(df):
    """学历-平均薪资关系 (均值+计数，按薪资降序)"""
    if df is None or df.empty or 'education' not in df.columns or 'salary_avg' not in df.columns:
        return pd.DataFrame(columns=['education', 'avg_salary', 'count'])
    result = df.groupby('education')['salary_avg'].agg(['mean', 'count']).reset_index()
    result.columns = ['education', 'avg_salary', 'count']
    result['avg_salary'] = result['avg_salary'].round(2)
    return result.sort_values('avg_salary', ascending=False)


def get_salary_by_experience(df):
    """经验-平均薪资关系"""
    if df is None or df.empty or 'experience' not in df.columns or 'salary_avg' not in df.columns:
        return pd.DataFrame(columns=['experience', 'avg_salary', 'count'])
    result = df.groupby('experience')['salary_avg'].agg(['mean', 'count']).reset_index()
    result.columns = ['experience', 'avg_salary', 'count']
    result['avg_salary'] = result['avg_salary'].round(2)
    return result.sort_values('avg_salary', ascending=False)


def get_salary_by_city(df, top_n=10):
    """城市平均薪资 TOP-N"""
    if df is None or df.empty or 'city' not in df.columns or 'salary_avg' not in df.columns:
        return pd.DataFrame(columns=['city', 'avg_salary', 'count'])
    result = df.groupby('city')['salary_avg'].agg(['mean', 'count']).reset_index()
    result.columns = ['city', 'avg_salary', 'count']
    result['avg_salary'] = result['avg_salary'].round(2)
    return result.sort_values('avg_salary', ascending=False).head(top_n)


def get_salary_by_industry(df):
    """行业平均薪资对比 (全行业，降序)"""
    if df is None or df.empty or 'industry' not in df.columns or 'salary_avg' not in df.columns:
        return pd.DataFrame(columns=['industry', 'avg_salary', 'count'])
    result = df.groupby('industry')['salary_avg'].agg(['mean', 'count']).reset_index()
    result.columns = ['industry', 'avg_salary', 'count']
    result['avg_salary'] = result['avg_salary'].round(2)
    return result.sort_values('avg_salary', ascending=False)


def get_company_size_distribution(df):
    """公司规模分布"""
    if df is None or df.empty or 'company_size' not in df.columns:
        return pd.Series(dtype=int)
    return df['company_size'].value_counts()


def get_city_education_cross(df, top_n=10):
    """城市×学历交叉分析 (二维频数表)"""
    if df is None or df.empty or 'city' not in df.columns or 'education' not in df.columns:
        return pd.DataFrame()
    top_cities = df['city'].value_counts().head(top_n).index.tolist()
    filtered = df[df['city'].isin(top_cities)]
    if filtered.empty:
        return pd.DataFrame()
    return pd.crosstab(filtered['city'], filtered['education'])


def get_city_experience_cross(df, top_n=10):
    """城市×经验交叉分析 (二维频数表)"""
    if df is None or df.empty or 'city' not in df.columns or 'experience' not in df.columns:
        return pd.DataFrame()
    top_cities = df['city'].value_counts().head(top_n).index.tolist()
    filtered = df[df['city'].isin(top_cities)]
    if filtered.empty:
        return pd.DataFrame()
    return pd.crosstab(filtered['city'], filtered['experience'])


def get_welfare_stats(df):
    """福利标签出现频率统计"""
    if df is None or df.empty or 'welfare_tags' not in df.columns:
        return {}
    freq = {}
    for tags in df['welfare_tags'].dropna():
        for tag in str(tags).split(';'):
            tag = tag.strip()
            if tag:
                freq[tag] = freq.get(tag, 0) + 1
    return dict(sorted(freq.items(), key=lambda x: x[1], reverse=True))


def get_pub_date_trend(df):
    """岗位发布数量时间趋势 (按日统计)"""
    if df is None or df.empty or 'pub_date' not in df.columns:
        return pd.Series(dtype=int)
    valid = df['pub_date'].dropna()
    if valid.empty:
        return pd.Series(dtype=int)
    return valid.dt.date.value_counts().sort_index()


def get_enterprise_type_distribution(df):
    """企业类型分布 (优先使用 enterprise_type 列)"""
    if df is None or df.empty:
        return pd.Series(dtype=int)
    if 'enterprise_type' in df.columns:
        return df['enterprise_type'].value_counts()
    if 'company_name' in df.columns:
        enterprise_types = df['company_name'].apply(categorize_enterprise)
        return enterprise_types.value_counts()
    return pd.Series(dtype=int)


def get_company_job_count(df, top_n=10):
    """公司在招岗位数量 TOP-N"""
    if df is None or df.empty or 'company_name' not in df.columns:
        return pd.Series(dtype=int)
    return df['company_name'].value_counts().head(top_n)


def get_city_industry_heatmap(df):
    """城市×行业热力图数据 (二维频数表)"""
    if df is None or df.empty or 'city' not in df.columns or 'industry' not in df.columns:
        return pd.DataFrame()
    return pd.crosstab(df['city'], df['industry'])


# ══════════════════════════════════════════════════════
#  tokenizer — 中文分词 + 技能标签解析
# ══════════════════════════════════════════════════════

# 停用词表 (通用停用词 + 招聘领域停用词)
STOP_WORDS = {
    '的', '了', '在', '是', '我', '有', '和', '就', '不', '人',
    '都', '一', '一个', '上', '也', '很', '到', '说', '要', '去',
    '你', '会', '着', '没有', '看', '好', '自己', '这',
    # 招聘领域高频无关词
    '负责', '具备', '优先', '经验', '能力', '开发', '相关', '工作',
    '熟练', '熟悉', '使用', '进行', '完成', '参与', '能够',
    '以上', '具有', '要求', '了解', '掌握', '团队', '项目',
    '数据', '公司', '岗位', '任职', '职责', '职位', '描述',
}


def extract_skills(texts, top_n=20):
    """
    从岗位描述文本中用 jieba 分词提取技能关键词
    Args: texts 单条文本 或 文本列表
    Returns: [(词, 频次), ...]  Top-N
    """
    if jieba is None:
        return []
    if isinstance(texts, str):
        texts = [texts]

    all_words = []
    for text in texts:
        if pd.isna(text):
            continue
        words = jieba.cut(str(text))
        # 过滤：长度≥2 且 不在停用词表中
        all_words.extend([w for w in words if len(w) >= 2 and w not in STOP_WORDS])

    counter = Counter(all_words)
    return counter.most_common(top_n)


def tokenize_skills(skills_str):
    """
    解析技能标签字符串为列表
    支持逗号 `,` 和分号 `;` 两种分隔符
    """
    if pd.isna(skills_str) or not skills_str:
        return []
    text = str(skills_str)
    if ';' in text:
        return [s.strip() for s in text.split(';') if s.strip()]
    return [s.strip() for s in text.split(',') if s.strip()]


def get_skill_frequency(df, top_n=20):
    """
    统计技能标签出现总频率 (跨所有岗位)
    Returns: [(技能名, 出现次数), ...]  Top-N
    """
    if df is None or df.empty or 'skills_tags' not in df.columns:
        return []
    all_skills = []
    for skills in df['skills_tags'].dropna():
        all_skills.extend(tokenize_skills(skills))
    return Counter(all_skills).most_common(top_n)


def get_skill_salary(df, top_n=10):
    """
    统计每条技能对应的平均薪资
    只有出现次数 ≥5 的技能才纳入统计 (避免小样本偏差)
    Returns: [(技能名, 平均薪资K), ...]  按薪资降序 Top-N
    """
    if df is None or df.empty or 'skills_tags' not in df.columns:
        return []
    skill_salaries = {}
    for _, row in df.iterrows():
        skills = tokenize_skills(row.get('skills_tags', ''))
        salary = row.get('salary_avg', 0)
        if pd.isna(salary) or salary <= 0:
            continue
        for skill in skills:
            if skill not in skill_salaries:
                skill_salaries[skill] = []
            skill_salaries[skill].append(salary)
    result = [
        (skill, round(sum(sals) / len(sals), 1))
        for skill, sals in skill_salaries.items()
        if len(sals) >= 5
    ]
    result.sort(key=lambda x: x[1], reverse=True)
    return result[:top_n]
