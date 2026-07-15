# -*- coding: utf-8 -*-
"""图表绘制模块 - 所有图表使用 matplotlib.figure.Figure 而非 pyplot"""

import os
import warnings
warnings.filterwarnings('ignore')

import matplotlib
matplotlib.use('TkAgg')
import matplotlib.font_manager as fm
from matplotlib.figure import Figure

import numpy as np
import pandas as pd

# ── 阶段1: 颜色配置 ──────────────────────────────────────────
try:
    from config import CHART_COLORS as COLORS
except ImportError:
    COLORS = ['#2196F3', '#4CAF50', '#FF9800', '#E91E63', '#9C27B0',
              '#00BCD4', '#FF5722', '#795548', '#607D8B', '#CDDC39']

# ── 阶段2: seaborn 样式 (可选) ────────────────────────────────
try:
    import seaborn as sns
    sns.set_style('whitegrid')
    sns.set_palette(COLORS)
except ImportError:
    pass

# ── 阶段3: 中文字体配置 (必须在 seaborn 之后！) ──────────────────

def _find_system_chinese_font():
    """查找系统可用的中文字体文件路径"""
    candidates = [
        'C:/Windows/Fonts/msyh.ttc',
        'C:/Windows/Fonts/simhei.ttf',
        'C:/Windows/Fonts/simsun.ttc',
        'C:/Windows/Fonts/msyhl.ttc',
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return None

def _apply_font_to_rc(family_name):
    """将字体族名同时写入 pyplot 和 matplotlib 全局 rcParams"""
    cfg = {
        'font.family': 'sans-serif',
        'font.sans-serif': [family_name, 'DejaVu Sans'],
        'axes.unicode_minus': False,
    }
    # 写入全局 matplotlib.rcParams（Figure 类依赖这个）
    for k, v in cfg.items():
        matplotlib.rcParams[k] = v
    # 也写入 pyplot（兼容直接 import pyplot 的场景）
    import matplotlib.pyplot as _plt
    for k, v in cfg.items():
        _plt.rcParams[k] = v

_FONT_PATH = _find_system_chinese_font()
if _FONT_PATH:
    try:
        fm.fontManager.addfont(_FONT_PATH)
        prop = fm.FontProperties(fname=_FONT_PATH)
        family = prop.get_name()
        _apply_font_to_rc(family)
        fm._load_fontmanager(try_read_cache=False)
        print(f"[charts] 中文字体已启用: {family} ({os.path.basename(_FONT_PATH)})")
    except Exception as e:
        print(f"[charts] 字体注册失败: {e}, 使用回退方案")
        _apply_font_to_rc('Microsoft YaHei')
else:
    print("[charts] 未找到系统中文字体, 使用回退方案")
    _apply_font_to_rc('Microsoft YaHei')

# ── 阶段4: wordcloud (可选) ───────────────────────────────────
try:
    from wordcloud import WordCloud
except ImportError:
    WordCloud = None

# ── 阶段5: 工具函数 ───────────────────────────────────────────

def _safe_pie_data(series_data):
    if series_data is None or len(series_data) == 0:
        return pd.Series({'无数据': 1})
    return series_data

def _safe_bar_data(series_data, top_n=10):
    if series_data is None or len(series_data) == 0:
        return pd.Series({'无数据': 0})
    return series_data.head(top_n)

# ── 阶段6: 图表绘制函数 ───────────────────────────────────────

def chart_city_job_count(fig, series_data):
    ax = fig.add_subplot(111)
    top10 = _safe_bar_data(series_data, 10)
    bars = ax.bar(range(len(top10)), top10.values, color=COLORS[:len(top10)])
    ax.set_xticks(range(len(top10)))
    ax.set_xticklabels(top10.index, rotation=45, ha='right')
    ax.set_xlabel('城市')
    ax.set_ylabel('岗位数量')
    ax.set_title('各城市岗位数量排名 TOP10')
    for bar, val in zip(bars, top10.values):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 1,
                str(int(val)), ha='center', fontsize=9)


def chart_city_avg_salary(fig, df_data):
    ax = fig.add_subplot(111)
    if df_data is None or df_data.empty or 'avg_salary' not in df_data.columns:
        ax.text(0.5, 0.5, '数据不足', ha='center', va='center',
                transform=ax.transAxes)
        ax.set_title('各城市平均薪资对比')
        return
    top10 = df_data.head(10)
    bars = ax.bar(range(len(top10)), top10['avg_salary'].values,
                  color=COLORS[:len(top10)])
    ax.set_xticks(range(len(top10)))
    ax.set_xticklabels(top10.index, rotation=45, ha='right')
    ax.set_xlabel('城市')
    ax.set_ylabel('平均薪资 (K/月)')
    ax.set_title('各城市平均薪资对比')
    for bar, val in zip(bars, top10['avg_salary'].values):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.2,
                f'{val:.1f}K', ha='center', fontsize=9)


def chart_city_industry_heatmap(fig, cross_data):
    ax = fig.add_subplot(111)
    if cross_data is None or cross_data.empty:
        ax.text(0.5, 0.5, '数据不足', ha='center', va='center',
                transform=ax.transAxes)
        ax.set_title('城市 x 行业岗位数量热力图')
        return
    data_top = cross_data.iloc[:8, :8]
    im = ax.imshow(data_top.values, cmap='YlOrRd', aspect='auto')
    ax.set_xticks(range(len(data_top.columns)))
    ax.set_xticklabels(data_top.columns, rotation=45, ha='right', fontsize=8)
    ax.set_yticks(range(len(data_top.index)))
    ax.set_yticklabels(data_top.index, fontsize=9)
    ax.set_xlabel('行业')
    ax.set_ylabel('城市')
    ax.set_title('城市 x 行业岗位数量热力图')
    fig.colorbar(im, ax=ax, shrink=0.8)
    for i in range(len(data_top.index)):
        for j in range(len(data_top.columns)):
            val = data_top.iloc[i, j]
            if val > 0:
                ax.text(j, i, str(int(val)), ha='center', va='center', fontsize=7)


def chart_salary_histogram(fig, salary_series):
    ax = fig.add_subplot(111)
    valid = salary_series.dropna()
    if len(valid) == 0:
        ax.text(0.5, 0.5, '无有效薪资数据', ha='center', va='center',
                transform=ax.transAxes)
        ax.set_title('薪资分布直方图')
        return
    ax.hist(valid, bins=20, color=COLORS[0], edgecolor='white', alpha=0.8)
    ax.set_xlabel('薪资 (K/月)')
    ax.set_ylabel('岗位数量')
    ax.set_title('薪资分布直方图')
    mean_val = valid.mean()
    median_val = valid.median()
    if not pd.isna(mean_val):
        ax.axvline(mean_val, color='red', linestyle='--',
                   label=f'均值: {mean_val:.1f}K')
    if not pd.isna(median_val):
        ax.axvline(median_val, color='green', linestyle='--',
                   label=f'中位数: {median_val:.1f}K')
    ax.legend()


def chart_city_salary_boxplot(fig, df):
    ax = fig.add_subplot(111)
    top_cities = df.groupby('city')['salary_avg'].count().nlargest(10).index
    data = [df[df['city'] == c]['salary_avg'].dropna().values for c in top_cities]
    data = [d for d in data if len(d) > 0]
    cities = [c for c, d in zip(top_cities, data) if len(d) > 0]
    if not data:
        ax.text(0.5, 0.5, '数据不足，无法绘制箱线图', ha='center', va='center',
                transform=ax.transAxes)
        ax.set_title('不同城市薪资箱线图')
        return
    bp = ax.boxplot(data, patch_artist=True)
    for patch in bp['boxes']:
        patch.set_facecolor(COLORS[0])
    ax.set_xticklabels(cities, rotation=45, ha='right')
    ax.set_xlabel('城市')
    ax.set_ylabel('薪资 (K/月)')
    ax.set_title('不同城市薪资箱线图')


def chart_exp_salary_scatter(fig, df):
    ax = fig.add_subplot(111)
    exp_order = ['应届生', '1-3年', '3-5年', '5-10年', '10年以上']
    exp_map = {e: i for i, e in enumerate(exp_order)}
    df_plot = df[df['experience'].isin(exp_order)].copy()
    if len(df_plot) == 0:
        ax.text(0.5, 0.5, '数据不足', ha='center', va='center',
                transform=ax.transAxes)
        ax.set_title('经验年限 vs 薪资散点图')
        return
    jitter = np.random.uniform(-0.15, 0.15, len(df_plot))
    df_plot['exp_num'] = df_plot['experience'].map(exp_map) + jitter
    ax.scatter(df_plot['exp_num'], df_plot['salary_avg'],
               alpha=0.4, c=COLORS[0], s=30)
    ax.set_xticks(range(len(exp_order)))
    ax.set_xticklabels(exp_order, rotation=45, ha='right')
    ax.set_xlabel('经验要求')
    ax.set_ylabel('薪资 (K/月)')
    ax.set_title('经验年限 vs 薪资散点图')


def chart_education_salary_bar(fig, df_data):
    ax = fig.add_subplot(111)
    if df_data is None or df_data.empty or 'avg_salary' not in df_data.columns:
        ax.text(0.5, 0.5, '数据不足', ha='center', va='center',
                transform=ax.transAxes)
        ax.set_title('学历要求与平均薪资关系')
        return
    edu_order = ['大专', '本科', '硕士', '博士', '不限']
    available = [e for e in edu_order if e in df_data.index]
    plot_data = df_data.reindex(available)
    bars = ax.bar(range(len(plot_data)), plot_data['avg_salary'].values,
                  color=COLORS[:len(plot_data)])
    ax.set_xticks(range(len(plot_data)))
    ax.set_xticklabels(plot_data.index, rotation=45, ha='right')
    ax.set_xlabel('学历')
    ax.set_ylabel('平均薪资 (K/月)')
    ax.set_title('学历要求与平均薪资关系')
    for bar, val in zip(bars, plot_data['avg_salary'].values):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.2,
                f'{val:.1f}K', ha='center', fontsize=9)


def chart_education_pie(fig, series_data):
    ax = fig.add_subplot(111)
    series_data = _safe_pie_data(series_data)
    # 小于 3% 的扇区不显示百分比，避免标签重叠
    autopct_fn = lambda pct: f'{pct:.1f}%' if pct >= 3 else ''
    wedges, texts, autotexts = ax.pie(
        series_data.values, labels=series_data.index,
        autopct=autopct_fn, startangle=90,
        colors=COLORS[:len(series_data)],
        textprops={'fontsize': 9},
        pctdistance=0.65,        # 百分比位置离圆心远一点，避开标签
    )
    for t in autotexts:
        t.set_fontsize(9)
    ax.set_title('学历要求分布')


def chart_experience_pie(fig, series_data):
    ax = fig.add_subplot(111)
    series_data = _safe_pie_data(series_data)
    autopct_fn = lambda pct: f'{pct:.1f}%' if pct >= 3 else ''
    wedges, texts, autotexts = ax.pie(
        series_data.values, labels=series_data.index,
        autopct=autopct_fn, startangle=90,
        colors=COLORS[:len(series_data)],
        textprops={'fontsize': 9},
        pctdistance=0.65,
    )
    for t in autotexts:
        t.set_fontsize(9)
    ax.set_title('经验要求分布')


def chart_city_education_cross(fig, cross_data):
    ax = fig.add_subplot(111)
    if cross_data is None or cross_data.empty:
        ax.text(0.5, 0.5, '数据不足', ha='center', va='center',
                transform=ax.transAxes)
        ax.set_title('不同城市学历要求分布')
        return
    data_top = cross_data.iloc[:8]
    bottom = np.zeros(len(data_top.index))
    for i, col in enumerate(data_top.columns):
        ax.bar(range(len(data_top.index)), data_top[col].values,
               bottom=bottom, label=col, color=COLORS[i % len(COLORS)])
        bottom += data_top[col].values
    ax.set_xticks(range(len(data_top.index)))
    ax.set_xticklabels(data_top.index, rotation=45, ha='right')
    ax.set_xlabel('城市')
    ax.set_ylabel('岗位数量')
    ax.set_title('不同城市学历要求分布')
    ax.legend(loc='upper right', fontsize=8)


def chart_city_experience_cross(fig, cross_data):
    ax = fig.add_subplot(111)
    if cross_data is None or cross_data.empty:
        ax.text(0.5, 0.5, '数据不足', ha='center', va='center',
                transform=ax.transAxes)
        ax.set_title('不同城市经验要求分布')
        return
    data_top = cross_data.iloc[:8]
    bottom = np.zeros(len(data_top.index))
    for i, col in enumerate(data_top.columns):
        ax.bar(range(len(data_top.index)), data_top[col].values,
               bottom=bottom, label=col, color=COLORS[i % len(COLORS)])
        bottom += data_top[col].values
    ax.set_xticks(range(len(data_top.index)))
    ax.set_xticklabels(data_top.index, rotation=45, ha='right')
    ax.set_xlabel('城市')
    ax.set_ylabel('岗位数量')
    ax.set_title('不同城市经验要求分布')
    ax.legend(loc='upper right', fontsize=8)


def chart_skill_wordcloud(fig, freq_data):
    ax = fig.add_subplot(111)
    if WordCloud is not None and freq_data:
        font_candidates = [
            'C:/Windows/Fonts/simhei.ttf',
            'C:/Windows/Fonts/msyh.ttc',
        ]
        for font_path in font_candidates:
            if not os.path.exists(font_path):
                continue
            try:
                wc = WordCloud(font_path=font_path, width=800, height=500,
                               background_color='white', colormap='viridis')
                wc.generate_from_frequencies(dict(freq_data))
                ax.imshow(wc, interpolation='bilinear')
                break
            except Exception:
                continue
    elif WordCloud is None:
        ax.text(0.5, 0.5, '请安装wordcloud: pip install wordcloud',
                ha='center', va='center', transform=ax.transAxes,
                fontsize=12, color='#e74c3c')
    ax.axis('off')
    ax.set_title('技能需求词云')


def chart_skill_frequency(fig, freq_data):
    ax = fig.add_subplot(111)
    if not freq_data:
        ax.text(0.5, 0.5, '无技能数据', ha='center', va='center',
                transform=ax.transAxes)
        ax.set_title('热门技能需求频率 TOP20')
        return
    items = freq_data[:20]
    skills, counts = zip(*items)
    y_pos = range(len(skills))
    ax.barh(y_pos, counts, color=COLORS[:len(skills)])
    ax.set_yticks(y_pos)
    ax.set_yticklabels(skills, fontsize=9)
    ax.set_xlabel('出现次数')
    ax.set_ylabel('技能')
    ax.set_title('热门技能需求频率 TOP20')
    ax.invert_yaxis()
    for i, v in enumerate(counts):
        ax.text(v + 1, i, str(v), va='center', fontsize=9)


def chart_skill_radar(fig, freq_data):
    """技能薪资关联 - 各技能对应的平均薪资"""
    ax = fig.add_subplot(111)
    if not freq_data or len(freq_data) < 3:
        ax.text(0.5, 0.5, '数据不足，无法绘制技能薪资图',
                transform=ax.transAxes, ha='center', fontsize=12)
        ax.set_title('技能薪资关联')
        return
    skills, salaries = zip(*freq_data)
    colors = COLORS[:len(skills)]
    y_pos = range(len(skills))
    bars = ax.barh(y_pos, salaries, color=colors)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(skills, fontsize=9)
    ax.set_xlabel('平均薪资 (K/月)')
    ax.set_ylabel('技能')
    ax.set_title('技能薪资关联 (各技能对应的平均薪资)')
    ax.invert_yaxis()
    for bar, val in zip(bars, salaries):
        ax.text(bar.get_width() + 0.2, bar.get_y() + bar.get_height()/2,
                f'{val:.1f}K', va='center', fontsize=9)


def chart_industry_distribution(fig, series_data):
    ax = fig.add_subplot(111)
    top15 = _safe_bar_data(series_data, 15)
    bars = ax.bar(range(len(top15)), top15.values, color=COLORS[:len(top15)])
    ax.set_xticks(range(len(top15)))
    ax.set_xticklabels(top15.index, rotation=45, ha='right', fontsize=8)
    ax.set_xlabel('行业')
    ax.set_ylabel('岗位数量')
    ax.set_title('行业岗位数量分布')
    for bar, val in zip(bars, top15.values):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 1,
                str(int(val)), ha='center', fontsize=8)


def chart_company_size_pie(fig, series_data):
    ax = fig.add_subplot(111)
    series_data = _safe_pie_data(series_data)
    autopct_fn = lambda pct: f'{pct:.1f}%' if pct >= 3 else ''
    ax.pie(series_data.values, labels=series_data.index,
           autopct=autopct_fn, startangle=90,
           colors=COLORS[:len(series_data)],
           textprops={'fontsize': 9}, pctdistance=0.65)
    ax.set_title('公司规模分布')


def chart_industry_salary(fig, df_data):
    ax = fig.add_subplot(111)
    if df_data is None or df_data.empty or 'avg_salary' not in df_data.columns:
        ax.text(0.5, 0.5, '数据不足', ha='center', va='center',
                transform=ax.transAxes)
        ax.set_title('不同行业平均薪资对比')
        return
    top10 = df_data.head(10)
    x = range(len(top10))
    ax.plot(x, top10['avg_salary'].values, 'o-', color=COLORS[0],
            linewidth=2, markersize=8)
    ax.set_xticks(x)
    ax.set_xticklabels(top10.index, rotation=45, ha='right', fontsize=8)
    ax.set_xlabel('行业')
    ax.set_ylabel('平均薪资 (K/月)')
    ax.set_title('不同行业平均薪资对比')
    for i, val in enumerate(top10['avg_salary'].values):
        ax.text(i, val + 0.3, f'{val:.1f}K', ha='center', fontsize=9)


def chart_welfare_stats(fig, welfare_dict):
    ax = fig.add_subplot(111)
    items = sorted(welfare_dict.items(), key=lambda x: x[1], reverse=True)[:15]
    if items:
        labels, values = zip(*items)
        y_pos = range(len(labels))
        ax.barh(y_pos, values, color=COLORS[:len(labels)])
        ax.set_yticks(y_pos)
        ax.set_yticklabels(labels, fontsize=9)
        ax.set_xlabel('出现次数')
        ax.set_ylabel('福利标签')
        ax.set_title('福利标签出现频率统计')
        ax.invert_yaxis()
        for i, v in enumerate(values):
            ax.text(v + 1, i, str(v), va='center', fontsize=9)
    else:
        ax.text(0.5, 0.5, '无福利数据', ha='center', va='center',
                transform=ax.transAxes)
        ax.set_title('福利标签出现频率统计')


def chart_pub_date_trend(fig, trend_series):
    ax = fig.add_subplot(111)
    dates = trend_series.sort_index()
    if len(dates) == 0:
        ax.text(0.5, 0.5, '无日期数据', ha='center', va='center',
                transform=ax.transAxes)
        ax.set_title('岗位发布数量时间趋势')
        return
    ax.plot(range(len(dates)), dates.values, '-', color=COLORS[0], linewidth=2)
    ax.fill_between(range(len(dates)), dates.values, alpha=0.3, color=COLORS[0])
    step = max(1, len(dates) // 10)
    ax.set_xticks(range(0, len(dates), step))
    ax.set_xticklabels(
        [str(d).split(' ')[0] for d in dates.index[::step]],
        rotation=45, ha='right', fontsize=8)
    ax.set_xlabel('发布日期')
    ax.set_ylabel('岗位数量')
    ax.set_title('岗位发布数量时间趋势')


def chart_enterprise_type_pie(fig, series_data):
    ax = fig.add_subplot(111)
    series_data = _safe_pie_data(series_data)
    autopct_fn = lambda pct: f'{pct:.1f}%' if pct >= 3 else ''
    ax.pie(series_data.values, labels=series_data.index,
           autopct=autopct_fn, startangle=90,
           colors=COLORS[:len(series_data)],
           textprops={'fontsize': 9}, pctdistance=0.65)
    ax.set_title('企业类型分布')


def chart_city_industry_salary_bubble(fig, df):
    ax = fig.add_subplot(111)
    city_industry = (df.groupby(['city', 'industry'])
                     .agg({'salary_avg': 'mean', 'job_title': 'count'})
                     .reset_index())
    city_industry = city_industry[city_industry['job_title'] >= 3]
    if len(city_industry) == 0:
        ax.text(0.5, 0.5, '数据不足，无法绘制气泡图', ha='center', va='center',
                transform=ax.transAxes)
        ax.set_title('城市-行业-薪资三维气泡图')
        return
    top_data = city_industry.nlargest(30, 'job_title')
    city_list = top_data['city'].unique()
    city_map = {c: i for i, c in enumerate(city_list)}
    x_pos = top_data['city'].map(city_map)
    y_pos = top_data['salary_avg']
    sizes = top_data['job_title'] * 5
    scatter = ax.scatter(x_pos, y_pos, s=sizes, c=y_pos, cmap='viridis', alpha=0.6)
    ax.set_xticks(range(len(city_list)))
    ax.set_xticklabels(city_list, rotation=45, ha='right', fontsize=8)
    ax.set_xlabel('城市')
    ax.set_ylabel('平均薪资 (K/月)')
    ax.set_title('城市-行业-薪资三维气泡图\n(气泡大小=岗位数量)')
    fig.colorbar(scatter, ax=ax, label='平均薪资(K)')


def chart_company_job_top10(fig, series_data):
    ax = fig.add_subplot(111)
    top10 = _safe_bar_data(series_data, 10)
    bars = ax.bar(range(len(top10)), top10.values, color=COLORS[:len(top10)])
    ax.set_xticks(range(len(top10)))
    ax.set_xticklabels(top10.index, rotation=45, ha='right', fontsize=8)
    ax.set_xlabel('公司')
    ax.set_ylabel('岗位数量')
    ax.set_title('公司招聘岗位数量 TOP10')
    for bar, val in zip(bars, top10.values):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.5,
                str(int(val)), ha='center', fontsize=9)


# ── 阶段7: wordcloud 工具 ─────────────────────────────────────

def generate_wordcloud(freq_dict, font_path='simhei.ttf', width=800, height=500):
    if WordCloud is None:
        return None
    wc = WordCloud(font_path=font_path, width=width, height=height,
                   background_color='white', colormap='viridis', max_words=100)
    wc.generate_from_frequencies(dict(freq_dict))
    return wc


def save_wordcloud(wc, filepath):
    if wc is not None:
        wc.to_file(filepath)
    return filepath


# ── 阶段8: 数据分析函数导入 ──────────────────────────────────

try:
    from processor import (
        get_city_distribution,
        get_education_distribution,
        get_experience_distribution,
        get_industry_distribution,
        get_salary_by_education,
        get_salary_by_city,
        get_salary_by_industry,
        get_company_size_distribution,
        get_city_education_cross,
        get_city_experience_cross,
        get_city_industry_heatmap,
        get_welfare_stats,
        get_pub_date_trend,
        get_enterprise_type_distribution,
        get_company_job_count,
        get_skill_frequency,
        get_skill_salary,
    )
    _PROCESSOR_AVAILABLE = True
except ImportError:
    _PROCESSOR_AVAILABLE = False


# ── 阶段9: ChartManager 图表管理器 ────────────────────────────

class ChartManager:
    """管理图表生成和缓存"""

    def __init__(self):
        self._cache = {}
        self._chart_map = {
            '薪资分布直方图': self._salary_histogram,
            '城市薪资箱线图': self._city_salary_boxplot,
            '经验-薪资散点图': self._exp_salary_scatter,
            '学历-薪资柱状图': self._education_salary_bar,
            '行业薪资对比': self._industry_salary_chart,
            '城市岗位数量TOP10': self._city_job_count,
            '城市平均薪资对比': self._city_avg_salary,
            '城市×行业热力图': self._city_industry_heatmap,
            '学历要求分布饼图': self._education_pie,
            '经验要求分布饼图': self._experience_pie,
            '城市学历交叉分析': self._city_education_cross,
            '城市经验交叉分析': self._city_experience_cross,
            '技能需求词云': self._skill_wordcloud,
            '热门技能TOP20': self._skill_frequency,
            '技能薪资关联': self._skill_radar,
            '行业岗位分布': self._industry_distribution,
            '公司规模分布': self._company_size_pie,
            '企业类型分布': self._enterprise_type_pie,
            '公司招聘岗位TOP10': self._company_job_top10,
            '福利标签统计': self._welfare_stats,
            '岗位发布时间趋势': self._pub_date_trend,
            '城市-行业-薪资气泡图': self._city_industry_salary_bubble,
        }

    def get_chart_names(self):
        return list(self._chart_map.keys())

    def generate_chart(self, chart_name, df, use_cache=True):
        if chart_name not in self._chart_map:
            return None
        cache_key = (chart_name, id(df))
        if use_cache and cache_key in self._cache:
            return self._cache[cache_key]
        fig = self._chart_map[chart_name](df)
        if use_cache:
            self._cache[cache_key] = fig
        return fig

    def clear_cache(self):
        self._cache.clear()

    # ── 内部生成方法 ──

    def _make_figure(self):
        return Figure(figsize=(10, 6), dpi=100)

    def _salary_histogram(self, df):
        fig = self._make_figure()
        chart_salary_histogram(fig, df['salary_avg'])
        fig.tight_layout()
        return fig

    def _city_salary_boxplot(self, df):
        fig = self._make_figure()
        chart_city_salary_boxplot(fig, df)
        fig.tight_layout()
        return fig

    def _exp_salary_scatter(self, df):
        fig = self._make_figure()
        chart_exp_salary_scatter(fig, df)
        fig.tight_layout()
        return fig

    def _education_salary_bar(self, df):
        fig = self._make_figure()
        data = get_salary_by_education(df)
        data.set_index('education', inplace=True)
        chart_education_salary_bar(fig, data)
        fig.tight_layout()
        return fig

    def _industry_salary_chart(self, df):
        fig = self._make_figure()
        data = get_salary_by_industry(df)
        data.set_index('industry', inplace=True)
        chart_industry_salary(fig, data)
        fig.tight_layout()
        return fig

    def _city_job_count(self, df):
        fig = self._make_figure()
        data = get_city_distribution(df)
        chart_city_job_count(fig, data)
        fig.tight_layout()
        return fig

    def _city_avg_salary(self, df):
        fig = self._make_figure()
        data = get_salary_by_city(df)
        data.set_index('city', inplace=True)
        chart_city_avg_salary(fig, data)
        fig.tight_layout()
        return fig

    def _city_industry_heatmap(self, df):
        fig = self._make_figure()
        data = get_city_industry_heatmap(df)
        chart_city_industry_heatmap(fig, data)
        fig.tight_layout()
        return fig

    def _education_pie(self, df):
        fig = self._make_figure()
        data = get_education_distribution(df)
        chart_education_pie(fig, data)
        fig.tight_layout()
        return fig

    def _experience_pie(self, df):
        fig = self._make_figure()
        data = get_experience_distribution(df)
        chart_experience_pie(fig, data)
        fig.tight_layout()
        return fig

    def _city_education_cross(self, df):
        fig = self._make_figure()
        data = get_city_education_cross(df)
        chart_city_education_cross(fig, data)
        fig.tight_layout()
        return fig

    def _city_experience_cross(self, df):
        fig = self._make_figure()
        data = get_city_experience_cross(df)
        chart_city_experience_cross(fig, data)
        fig.tight_layout()
        return fig

    def _skill_wordcloud(self, df):
        fig = self._make_figure()
        data = get_skill_frequency(df, top_n=200)
        chart_skill_wordcloud(fig, data)
        fig.tight_layout()
        return fig

    def _skill_frequency(self, df):
        fig = self._make_figure()
        data = get_skill_frequency(df, top_n=20)
        chart_skill_frequency(fig, data)
        fig.tight_layout()
        return fig

    def _skill_radar(self, df):
        fig = self._make_figure()
        data = get_skill_salary(df, top_n=10)
        chart_skill_radar(fig, data)
        fig.tight_layout()
        return fig

    def _industry_distribution(self, df):
        fig = self._make_figure()
        data = get_industry_distribution(df)
        chart_industry_distribution(fig, data)
        fig.tight_layout()
        return fig

    def _company_size_pie(self, df):
        fig = self._make_figure()
        data = get_company_size_distribution(df)
        chart_company_size_pie(fig, data)
        fig.tight_layout()
        return fig

    def _enterprise_type_pie(self, df):
        fig = self._make_figure()
        data = get_enterprise_type_distribution(df)
        chart_enterprise_type_pie(fig, data)
        fig.tight_layout()
        return fig

    def _company_job_top10(self, df):
        fig = self._make_figure()
        data = get_company_job_count(df, top_n=10)
        chart_company_job_top10(fig, data)
        fig.tight_layout()
        return fig

    def _welfare_stats(self, df):
        fig = self._make_figure()
        data = get_welfare_stats(df)
        chart_welfare_stats(fig, data)
        fig.tight_layout()
        return fig

    def _pub_date_trend(self, df):
        fig = self._make_figure()
        data = get_pub_date_trend(df)
        chart_pub_date_trend(fig, data)
        fig.tight_layout()
        return fig

    def _city_industry_salary_bubble(self, df):
        fig = self._make_figure()
        chart_city_industry_salary_bubble(fig, df)
        fig.tight_layout()
        return fig
