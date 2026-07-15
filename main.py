# -*- coding: utf-8 -*-
"""
招聘数据分析系统 - Tkinter 桌面 GUI 主界面
============================================
架构：预渲染缓存 + 同步显示
  - 数据加载/筛选时，主线程一次性生成所有图表到 _chart_cache
  - 用户切换板块时，直接从缓存零延迟取出 Figure 渲染到 Canvas
  - 唯一保留的后台线程是爬取数据（通过 root.after 安全回调到主线程）
  - 表格数据分批插入避免 Treeview 阻塞
============================================
负责人：钟政 (2440131339)
"""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import threading
import os, shutil

import numpy as np
import pandas as pd

import matplotlib
matplotlib.use('TkAgg')
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk

import warnings
warnings.filterwarnings('ignore')

from config import WINDOW_TITLE, WINDOW_WIDTH, ANALYSIS_DIMENSIONS
from charts import ChartManager
from spider import crawl_jobs, generate_sample_data
from processor import clean_data
from storage import (create_table, insert_jobs, load_dataframe, get_job_count,
                     clear_table, export_to_csv, export_to_excel)

# ── 色板 ──────────────────────────────────────────────
CLR_BG     = '#f0f2f5'
CLR_WHITE  = '#ffffff'
CLR_DARK   = '#1a1a2e'
CLR_ACCENT = '#1565C0'
CLR_GREEN  = '#2e7d32'
CLR_RED    = '#c62828'
CLR_TEXT   = '#1e293b'
CLR_SUB    = '#64748b'
CLR_BORDER = '#e2e8f0'
CLR_TAB_BG = '#e3f2fd'
CLR_TAB_FG = '#0d47a1'

TABLE_COLS = ['job_title','company_name','city','salary_min','salary_max','salary_avg','education','experience']
TABLE_HDR  = ['岗位名称','公司名称','城市','最低薪(K)','最高薪(K)','均薪(K)','学历','经验']

# ── 所有图表名称（用于一次性预渲染） ───────────────────
ALL_CHART_NAMES = [name for _, names in ANALYSIS_DIMENSIONS for name in names]


class MainWindow:
    """
    主窗口类 — 负责全部 GUI 构建和交互逻辑
    布局结构:
      ┌─ _header()        深色标题栏 + 状态指示灯
      ├─ _stats_row()     三张统计卡片 (岗位数/均薪/城市数)
      ├─ body
      │   ├─ _sidebar()   左侧导航栏 (4个分析维度)
      │   └─ _main_area()
      │       ├─ _build_filter_bar()   筛选栏 (城市/学历/薪资)
      │       ├─ _build_tab_frame()    图表标签页
      │       └─ view_area            图表/表格/欢迎页/爬取日志
      └─ _footer()        底部操作按钮 + 状态栏
    """

    def __init__(self, root):
        self.root = root
        self.root.title(WINDOW_TITLE)
        self.root.minsize(1280, 760)
        self.root.geometry(f'{WINDOW_WIDTH}x960')
        self.root.configure(bg=CLR_BG)
        self.root.protocol('WM_DELETE_WINDOW', self._on_close)

        self.df = None
        self.chart_manager = ChartManager()
        # 预渲染缓存: {chart_name: Figure}
        self._chart_cache = {}
        self.current_chart = None
        self.current_figure = None
        self.canvas = None
        self.toolbar = None
        self.is_crawling = False
        self.view_mode = 'chart'

        create_table()
        self._build_all()
        self._load_existing_data()

    # ── 构建界面 ──────────────────────────────────────

    def _build_all(self):
        self._header()
        self._stats_row()

        body = tk.Frame(self.root, bg=CLR_BG)
        body.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 0))

        self._sidebar(body)
        self._main_area(body)
        self._footer()

    def _header(self):
        bar = tk.Frame(self.root, bg=CLR_DARK, height=48)
        bar.pack(fill=tk.X)
        bar.pack_propagate(False)

        tk.Label(bar, text='  招聘数据分析系统',
                 font=('Microsoft YaHei', 14, 'bold'),
                 fg='white', bg=CLR_DARK).pack(side=tk.LEFT, padx=20, pady=10)

        tk.Label(bar, text='Recruitment Data Analysis System',
                 font=('Arial', 9, 'italic'),
                 fg='#90a4ae', bg=CLR_DARK).pack(side=tk.LEFT, padx=4, pady=12)

        right = tk.Frame(bar, bg=CLR_DARK)
        right.pack(side=tk.RIGHT, padx=16)
        self.status_dot = tk.Label(right, text='\u25CF', fg=CLR_GREEN,
                                   bg=CLR_DARK, font=('', 8))
        self.status_dot.pack(side=tk.LEFT)
        self.status_label = tk.Label(right, text=' 就绪', fg='#b0bec5',
                                      bg=CLR_DARK, font=('Microsoft YaHei', 9))
        self.status_label.pack(side=tk.LEFT)

    def _stats_row(self):
        row = tk.Frame(self.root, bg=CLR_BG, height=72)
        row.pack(fill=tk.X, padx=16, pady=(14, 0))
        row.pack_propagate(False)

        for i, (label, key, col) in enumerate([
            ('总岗位数', 'job_count', CLR_ACCENT),
            ('平均薪资', 'avg_salary', CLR_GREEN),
            ('覆盖城市', 'city_count', '#6a1b9a'),
        ]):
            card = tk.Frame(row, bg=CLR_WHITE,
                           highlightbackground=CLR_BORDER, highlightthickness=1)
            card.pack(side=tk.LEFT, fill=tk.BOTH, expand=True,
                     padx=(0, 10) if i < 2 else (0, 0))
            tk.Frame(card, bg=col, width=4).pack(side=tk.LEFT, fill=tk.Y)
            inner = tk.Frame(card, bg=CLR_WHITE)
            inner.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=16, pady=10)
            tk.Label(inner, text=label, font=('Microsoft YaHei', 10),
                     fg=CLR_SUB, bg=CLR_WHITE, anchor='w').pack(fill=tk.X)
            val = tk.Label(inner, text='--', font=('Microsoft YaHei', 24, 'bold'),
                           fg=CLR_TEXT, bg=CLR_WHITE, anchor='w')
            val.pack(fill=tk.X)
            setattr(self, f'stat_{key}', val)

    def _refresh_stats(self):
        if self.df is None or self.df.empty:
            for k in ['job_count', 'avg_salary', 'city_count']:
                getattr(self, f'stat_{k}').config(text='--')
            return
        self.stat_job_count.config(text=str(len(self.df)))
        avg = self.df['salary_avg'].mean() if 'salary_avg' in self.df.columns else 0
        self.stat_avg_salary.config(text=f'{avg:.1f} K')
        cities = self.df['city'].nunique() if 'city' in self.df.columns else 0
        self.stat_city_count.config(text=str(cities))

    # ── 侧边栏 ────────────────────────────────────────

    def _sidebar(self, parent):
        self.sidebar_frame = tk.Frame(parent, bg=CLR_WHITE, width=160,
                                       highlightbackground=CLR_BORDER,
                                       highlightthickness=1)
        self.sidebar_frame.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 12))
        self.sidebar_frame.pack_propagate(False)

        hdr = tk.Frame(self.sidebar_frame, bg=CLR_WHITE)
        hdr.pack(fill=tk.X, padx=10, pady=(14, 8))
        tk.Label(hdr, text='分析维度',
                 font=('Microsoft YaHei', 12, 'bold'),
                 fg=CLR_TEXT, bg=CLR_WHITE).pack(side=tk.LEFT)
        tk.Frame(self.sidebar_frame, bg=CLR_BORDER, height=1).pack(fill=tk.X, padx=10)

        self.sidebar_buttons = []
        for dim_name, charts in ANALYSIS_DIMENSIONS:
            btn = tk.Label(self.sidebar_frame, text=f'  {dim_name}',
                           font=('Microsoft YaHei', 11), fg=CLR_TEXT,
                           bg=CLR_WHITE, anchor='w', padx=14, pady=8,
                           cursor='hand2')
            btn.pack(fill=tk.X, padx=6, pady=2)
            btn._charts = charts
            btn._dim_name = dim_name
            btn.bind('<Button-1>', lambda e, b=btn: self._on_sidebar_click(b))
            btn.bind('<Enter>', lambda e, b=btn: b.configure(bg='#f5f5f5') if b.cget('fg') != CLR_TAB_FG else None)
            btn.bind('<Leave>', lambda e, b=btn: b.configure(bg=CLR_WHITE) if b.cget('fg') != CLR_TAB_FG else None)
            self.sidebar_buttons.append(btn)

        tk.Frame(self.sidebar_frame, bg=CLR_BORDER, height=1).pack(
            fill=tk.X, padx=10, pady=(12, 0))

    def _on_sidebar_click(self, btn):
        # 高亮选中
        for b in self.sidebar_buttons:
            if b is btn:
                b.configure(bg=CLR_TAB_BG, fg=CLR_TAB_FG, font=('Microsoft YaHei', 11, 'bold'))
            else:
                b.configure(bg=CLR_WHITE, fg=CLR_TEXT, font=('Microsoft YaHei', 11))
        self.view_mode = 'chart'
        self._rebuild_tabs(btn._charts)

    # ── 主区域 ────────────────────────────────────────

    def _main_area(self, parent):
        self.main = tk.Frame(parent, bg=CLR_BG)
        self.main.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self._build_filter_bar(self.main)
        self._build_tab_frame(self.main)

        self.view_card = tk.Frame(self.main, bg=CLR_WHITE,
                                  highlightbackground=CLR_BORDER, highlightthickness=1)
        self.view_card.pack(fill=tk.BOTH, expand=True)
        self.view_area = tk.Frame(self.view_card, bg=CLR_WHITE)
        self.view_area.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)
        self._show_welcome()

    def _build_filter_bar(self, parent):
        bar = tk.Frame(parent, bg=CLR_WHITE, height=36,
                       highlightbackground=CLR_BORDER, highlightthickness=1)
        bar.pack(fill=tk.X, pady=(0, 6))
        bar.pack_propagate(False)

        left = tk.Frame(bar, bg=CLR_WHITE)
        left.pack(side=tk.LEFT, padx=10, pady=4)

        tk.Label(left, text='筛选: ', font=('Microsoft YaHei', 9),
                 fg=CLR_SUB, bg=CLR_WHITE).pack(side=tk.LEFT)
        tk.Label(left, text='城市', font=('Microsoft YaHei', 9),
                 fg=CLR_SUB, bg=CLR_WHITE).pack(side=tk.LEFT)
        self.filter_city = ttk.Combobox(left, values=['全部'], state='readonly', width=10)
        self.filter_city.set('全部')
        self.filter_city.pack(side=tk.LEFT, padx=2)
        self.filter_city.bind('<<ComboboxSelected>>', lambda e: self._apply_filter())

        tk.Label(left, text='学历', font=('Microsoft YaHei', 9),
                 fg=CLR_SUB, bg=CLR_WHITE).pack(side=tk.LEFT, padx=(8, 0))
        self.filter_edu = ttk.Combobox(left, values=['全部'], state='readonly', width=8)
        self.filter_edu.set('全部')
        self.filter_edu.pack(side=tk.LEFT, padx=2)
        self.filter_edu.bind('<<ComboboxSelected>>', lambda e: self._apply_filter())

        tk.Label(left, text='薪资: ', font=('Microsoft YaHei', 9),
                 fg=CLR_SUB, bg=CLR_WHITE).pack(side=tk.LEFT, padx=(8, 2))
        self.filter_sal_min = ttk.Entry(left, width=5)
        self.filter_sal_min.insert(0, '0'); self.filter_sal_min.pack(side=tk.LEFT)
        tk.Label(left, text=' - ', font=('Microsoft YaHei', 9),
                 fg=CLR_SUB, bg=CLR_WHITE).pack(side=tk.LEFT)
        self.filter_sal_max = ttk.Entry(left, width=5)
        self.filter_sal_max.insert(0, '100'); self.filter_sal_max.pack(side=tk.LEFT)
        self.filter_sal_min.bind('<Return>', lambda e: self._apply_filter())
        self.filter_sal_max.bind('<Return>', lambda e: self._apply_filter())

        self.filter_count_label = tk.Label(left, text='', font=('Microsoft YaHei', 9),
                                            fg=CLR_ACCENT, bg=CLR_WHITE)
        self.filter_count_label.pack(side=tk.LEFT, padx=10)

        right = tk.Frame(bar, bg=CLR_WHITE)
        right.pack(side=tk.RIGHT, padx=10, pady=4)
        self.view_btn_chart = tk.Label(right, text='图表', font=('Microsoft YaHei', 9, 'bold'),
                                        fg=CLR_TAB_FG, bg=CLR_TAB_BG, padx=10, pady=2,
                                        cursor='hand2')
        self.view_btn_chart.pack(side=tk.LEFT, padx=2)
        self.view_btn_chart.bind('<Button-1>', lambda e: self._switch_view('chart'))
        self.view_btn_table = tk.Label(right, text='数据', font=('Microsoft YaHei', 9),
                                        fg=CLR_SUB, bg=CLR_WHITE, padx=10, pady=2,
                                        cursor='hand2')
        self.view_btn_table.pack(side=tk.LEFT, padx=2)
        self.view_btn_table.bind('<Button-1>', lambda e: self._switch_view('table'))

    def _refresh_filter_options(self):
        if self.df is None or self.df.empty: return
        self.filter_city['values'] = ['全部'] + sorted(
            self.df['city'].dropna().unique().tolist())
        self.filter_edu['values'] = ['全部'] + sorted(
            self.df['education'].dropna().unique().tolist())

    def _get_filtered_df(self):
        """根据筛选条件过滤 DataFrame (城市/学历/薪资范围)"""
        if self.df is None or self.df.empty: return None
        d = self.df
        city = self.filter_city.get()
        if city != '全部': d = d[d['city'] == city]
        edu = self.filter_edu.get()
        if edu != '全部': d = d[d['education'] == edu]
        try:
            lo = float(self.filter_sal_min.get())
            d = d[d['salary_avg'] >= lo]
        except: pass
        try:
            hi = float(self.filter_sal_max.get())
            d = d[d['salary_avg'] <= hi]
        except: pass
        return d

    def _apply_filter(self, *args):
        fd = self._get_filtered_df()
        if fd is not None:
            self.filter_count_label.config(text=f'共 {len(fd)} 条')
            # 筛选变了，重新预渲染所有图表
            if self.view_mode == 'chart':
                self._pre_render_all(fd)
                if self.current_chart:
                    self._display_chart(self.current_chart)
                else:
                    self._show_welcome()
            elif self.view_mode == 'table':
                self._show_table(fd)
            self.stat_job_count.config(text=str(len(fd)))
            avg = fd['salary_avg'].mean() if len(fd) > 0 else 0
            self.stat_avg_salary.config(text=f'{avg:.1f} K')
            self.stat_city_count.config(text=str(fd['city'].nunique()))

    def _switch_view(self, mode):
        self.view_mode = mode
        if mode == 'chart':
            self.view_btn_chart.configure(fg=CLR_TAB_FG, bg=CLR_TAB_BG,
                                          font=('Microsoft YaHei', 9, 'bold'))
            self.view_btn_table.configure(fg=CLR_SUB, bg=CLR_WHITE,
                                          font=('Microsoft YaHei', 9))
        else:
            self.view_btn_table.configure(fg=CLR_TAB_FG, bg=CLR_TAB_BG,
                                          font=('Microsoft YaHei', 9, 'bold'))
            self.view_btn_chart.configure(fg=CLR_SUB, bg=CLR_WHITE,
                                          font=('Microsoft YaHei', 9))
        fd = self._get_filtered_df()
        if mode == 'table' and fd is not None:
            self._show_table(fd)
        elif mode == 'chart' and self.current_chart:
            self._display_chart(self.current_chart)

    # ── 数据表格 ───────────────────────────────────────

    def _show_table(self, df):
        self._clear_view()
        f = tk.Frame(self.view_area, bg=CLR_WHITE)
        f.pack(fill=tk.BOTH, expand=True)

        cols = [c for c in TABLE_COLS if c in df.columns]
        hdrs = [TABLE_HDR[i] for i, c in enumerate(TABLE_COLS) if c in df.columns]

        tree = ttk.Treeview(f, columns=cols, show='headings', height=20)
        for col, hdr in zip(cols, hdrs):
            tree.heading(col, text=hdr)
            tree.column(col, width=120, anchor='center')

        vsb = ttk.Scrollbar(f, orient='vertical', command=tree.yview)
        hsb = ttk.Scrollbar(f, orient='horizontal', command=tree.xview)
        tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        tree.grid(row=0, column=0, sticky='nsew')
        vsb.grid(row=0, column=1, sticky='ns')
        hsb.grid(row=1, column=0, sticky='ew')
        f.grid_rowconfigure(0, weight=1); f.grid_columnconfigure(0, weight=1)

        # 预先构建行数据列表（逐列类型转换 → Python 原生类型）
        # tkinter Treeview 不能渲染 numpy/bytes 等类型，必须全部强制为 str/int/float
        rows_data = []
        for _, row in df.head(500).iterrows():
            vals = []
            for c in cols:
                v = row.get(c, '')
                try:
                    if pd.isna(v):
                        vals.append('')
                    elif isinstance(v, bytes):
                        vals.append(v.decode('utf-8', errors='replace'))
                    elif isinstance(v, pd.Timestamp):
                        vals.append(v.strftime('%Y-%m-%d'))
                    elif isinstance(v, (np.integer,)):
                        vals.append(int(v))
                    elif isinstance(v, (np.floating,)):
                        vals.append(round(float(v), 1))
                    elif isinstance(v, np.ndarray):
                        vals.append(str(v))
                    else:
                        vals.append(v)
                except Exception:
                    vals.append(str(v))
            rows_data.append(vals)
        BATCH = 60
        def _insert(batch_idx=0):
            start = batch_idx * BATCH
            if start >= len(rows_data): return
            end = min(start + BATCH, len(rows_data))
            for vals in rows_data[start:end]:
                tree.insert('', tk.END, values=vals)
            if end < len(rows_data):
                self.root.after_idle(lambda: _insert(batch_idx + 1))
        _insert(0)

    # ── 图表标签栏 ─────────────────────────────────────

    def _build_tab_frame(self, parent):
        self.tab_container = tk.Frame(parent, bg=CLR_BG)
        self.tab_container.pack(fill=tk.X, pady=(0, 6))
        self.tab_frame = tk.Frame(self.tab_container, bg=CLR_BG)
        self.tab_frame.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.tab_buttons = []

    def _rebuild_tabs(self, charts):
        for w in self.tab_buttons: w.destroy()
        self.tab_buttons.clear()
        for ch in charts:
            pill = tk.Label(self.tab_frame, text=ch,
                            font=('Microsoft YaHei', 10),
                            fg=CLR_SUB, bg=CLR_BG, padx=12, pady=3,
                            cursor='hand2')
            pill.pack(side=tk.LEFT, padx=2)
            pill.bind('<Button-1>', lambda e, cn=ch: self._on_tab_click(cn))
            pill.bind('<Enter>',
                      lambda e, p=pill: p.configure(bg=CLR_TAB_BG, fg=CLR_TAB_FG)
                      if p.cget('fg') != CLR_TAB_FG else None)
            pill.bind('<Leave>',
                      lambda e, p=pill: p.configure(bg=CLR_BG, fg=CLR_SUB)
                      if p.cget('fg') != CLR_TAB_FG else None)
            self.tab_buttons.append(pill)
        fd = self._get_filtered_df()
        if charts and fd is not None and not fd.empty:
            self._on_tab_click(charts[0])
        else:
            self._clear_view()
            self._show_placeholder(
                '暂无数据，请先获取招聘数据' if charts else '请在左侧选择分析维度')

    def _on_tab_click(self, chart_name):
        self.current_chart = chart_name
        for p in self.tab_buttons:
            if p.cget('text') == chart_name:
                p.configure(bg=CLR_TAB_BG, fg=CLR_TAB_FG,
                           font=('Microsoft YaHei', 10, 'bold'))
            else:
                p.configure(bg=CLR_BG, fg=CLR_SUB, font=('Microsoft YaHei', 10))
        if self.view_mode == 'chart':
            self._display_chart(chart_name)

    # ── 图表显示：从缓存取，无需生成 ───────────────────

    def _pre_render_all(self, df):
        """一次性预渲染所有图表到缓存（在主线程执行）"""
        self._clear_view()
        msg = tk.Label(self.view_area, text='正在准备图表...',
                       font=('Microsoft YaHei', 16), fg=CLR_SUB, bg=CLR_WHITE)
        msg.pack(expand=True)
        self.root.update_idletasks()
        self._chart_cache.clear()
        for i, name in enumerate(ALL_CHART_NAMES):
            try:
                fig = self.chart_manager.generate_chart(name, df, use_cache=False)
                if fig is not None:
                    self._chart_cache[name] = fig
            except Exception as e:
                print(f'[chart] {name} 失败: {e}')
            # 每生成 4 张更新一次界面，避免假死
            if i % 4 == 0:
                msg.config(text=f'正在准备图表... ({i+1}/{len(ALL_CHART_NAMES)})')
                self.root.update_idletasks()
        msg.destroy()

    def _display_chart(self, chart_name):
        """直接从缓存取出 Figure 渲染（零延迟）"""
        self._clear_view()
        fig = self._chart_cache.get(chart_name)
        if fig is None:
            self._show_placeholder('数据不足，无法显示图表')
            return
        self.current_figure = fig
        self.chart_frame = tk.Frame(self.view_area, bg=CLR_WHITE)
        self.chart_frame.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)
        self.canvas = FigureCanvasTkAgg(fig, master=self.chart_frame)
        self.canvas.draw()
        self.toolbar_frame = tk.Frame(self.chart_frame, bg=CLR_WHITE)
        self.toolbar_frame.pack(side=tk.BOTTOM, fill=tk.X)
        self.toolbar = NavigationToolbar2Tk(self.canvas, self.toolbar_frame)
        self.toolbar.update()
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

    # ── 页面切换 ───────────────────────────────────────

    def _show_welcome(self):
        self._clear_view()
        f = tk.Frame(self.view_area, bg=CLR_WHITE)
        f.pack(expand=True, fill=tk.BOTH)
        inner = tk.Frame(f, bg=CLR_WHITE)
        inner.place(relx=0.5, rely=0.5, anchor='center')
        tk.Label(inner, text='招聘数据分析系统',
                 font=('Microsoft YaHei', 26, 'bold'),
                 fg=CLR_ACCENT, bg=CLR_WHITE).pack()
        tk.Label(inner, text='Recruitment Data Analysis System',
                 font=('Arial', 11, 'italic'), fg=CLR_SUB,
                 bg=CLR_WHITE).pack(pady=(2, 20))
        for num, txt in [
            ('1', '点击底部「获取数据」加载招聘信息'),
            ('2', '左侧导航栏选择分析维度'),
            ('3', '上方标签页切换图表'),
            ('4', '筛选栏过滤 / 查看数据表格'),
        ]:
            r = tk.Frame(inner, bg=CLR_WHITE); r.pack(fill=tk.X, pady=3)
            tk.Label(r, text=num, font=('Microsoft YaHei', 10, 'bold'),
                     fg='white', bg=CLR_ACCENT, width=2, height=1).pack(
                side=tk.LEFT, padx=(0, 12))
            tk.Label(r, text=txt, font=('Microsoft YaHei', 12),
                     fg=CLR_TEXT, bg=CLR_WHITE).pack(side=tk.LEFT)

    def _show_placeholder(self, msg):
        self._clear_view()
        f = tk.Frame(self.view_area, bg=CLR_WHITE)
        f.pack(expand=True, fill=tk.BOTH)
        tk.Label(f, text=msg, font=('Microsoft YaHei', 14),
                 fg=CLR_SUB, bg=CLR_WHITE).pack(expand=True)

    def _clear_view(self):
        for w in self.view_area.winfo_children(): w.destroy()
        self.canvas = None; self.current_figure = None; self.toolbar = None
        self.toolbar_frame = None; self.chart_frame = None

    # ── 底部操作栏 ─────────────────────────────────────

    def _footer(self):
        bar = tk.Frame(self.root, bg=CLR_WHITE, height=48,
                       highlightbackground=CLR_BORDER, highlightthickness=1)
        bar.pack(fill=tk.X, side=tk.BOTTOM, padx=16, pady=(0, 14))
        bar.pack_propagate(False)
        center = tk.Frame(bar, bg=CLR_WHITE); center.pack(expand=True)
        for text, cmd, color in [
            ('获取数据', self._start_crawl, CLR_ACCENT),
            ('刷新分析', self._refresh,     CLR_GREEN),
            ('导出 CSV', self._export_csv,  '#546e7a'),
            ('导出 Excel',self._export_xls, '#546e7a'),
            ('清空数据', self._clear_db,    CLR_RED),
        ]:
            btn = tk.Button(center, text=text, command=cmd,
                            font=('Microsoft YaHei', 10), fg='white', bg=color,
                            activebackground=_dark(color), activeforeground='white',
                            borderwidth=0, relief='flat', padx=18, pady=5,
                            cursor='hand2')
            btn.pack(side=tk.LEFT, padx=4)
            btn.bind('<Enter>',
                     lambda e, b=btn, c=color: b.configure(bg=_light(c)))
            btn.bind('<Leave>',
                     lambda e, b=btn, c=color: b.configure(bg=c))
        self.progress_bar = ttk.Progressbar(bar, mode='indeterminate', length=120)
        self.progress_bar.pack(side=tk.RIGHT, padx=14)
        self.footer_status = tk.Label(bar, text='就绪', fg=CLR_SUB,
                                       bg=CLR_WHITE, font=('Microsoft YaHei', 9))
        self.footer_status.pack(side=tk.RIGHT, padx=(0, 8))

    def _set_status(self, text):
        self.footer_status.config(text=text)
        self.root.update_idletasks()

    # ── 数据获取 ───────────────────────────────────────

    def _show_crawl_panel(self):
        self._clear_view()
        f = tk.Frame(self.view_area, bg=CLR_DARK)
        f.pack(fill=tk.BOTH, expand=True)

        hdr = tk.Frame(f, bg=CLR_DARK); hdr.pack(fill=tk.X)
        tk.Label(hdr, text='  数据爬取日志',
                 font=('Microsoft YaHei', 12, 'bold'),
                 fg='white', bg=CLR_DARK, anchor='w').pack(
            side=tk.LEFT, padx=12, pady=8)
        tk.Label(hdr, text='Spider Module | 数据爬取引擎',
                 fg='#90a4ae', bg=CLR_DARK,
                 font=('Microsoft YaHei', 9)).pack(side=tk.LEFT, pady=10)

        text_frame = tk.Frame(f, bg=CLR_DARK)
        text_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))
        self.crawl_log_widget = tk.Text(
            text_frame, bg='#0d1b2a', fg='#00ff88',
            insertbackground='#00ff88', font=('Consolas', 10),
            wrap=tk.WORD, borderwidth=0, padx=10, pady=8)
        sb = tk.Scrollbar(text_frame, command=self.crawl_log_widget.yview)
        self.crawl_log_widget.configure(yscrollcommand=sb.set)
        self.crawl_log_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

        self.crawl_log_widget.tag_configure('info', foreground='#00ff88')
        self.crawl_log_widget.tag_configure('warn', foreground='#f9a825')
        self.crawl_log_widget.tag_configure('error', foreground='#ef4444')
        self.crawl_log_widget.tag_configure('bold', foreground='#00ff88',
                                             font=('Consolas', 10, 'bold'))

    def _append_log(self, text, tag='info'):
        """仅主线程调用"""
        if self.crawl_log_widget is not None:
            try:
                self.crawl_log_widget.insert(tk.END, f'{text}\n', tag)
                self.crawl_log_widget.see(tk.END)
                self.root.update_idletasks()
            except tk.TclError:
                pass

    def _start_crawl(self):
        if self.is_crawling: messagebox.showinfo('提示', '正在执行'); return
        self._show_crawl_panel()
        self.progress_bar.start(10); self.is_crawling = True
        self.status_dot.config(fg='#f9a825')
        self.status_label.config(text=' 爬取中...', fg='#f9a825')

        def _log_progress(keyword, page, job_count):
            self.root.after(0, lambda: self._append_log(
                f'[{keyword}] 第{page}页 已获取{job_count}条', 'info'))
            self.root.after(0, lambda: self._set_status(
                f'[{keyword}] 第{page}页，已获取{job_count}条'))

        def run():
            try:
                self.root.after(0, lambda: self._append_log(
                    '>>> 开始真实数据爬取...', 'bold'))
                self.root.after(0, lambda: self._set_status('正在尝试爬取真实数据...'))
                dl, cnt = crawl_jobs(callback=_log_progress)
                if dl and len(dl) >= 50:
                    self.root.after(0, lambda: self._append_log(
                        f'>>> 真实数据获取成功! 共 {cnt} 条', 'bold'))
                    clear_table(); insert_jobs(dl)
                else:
                    self.root.after(0, lambda: self._append_log(
                        '>>> 真实数据不足，自动切换模拟数据生成器...', 'warn'))
                    dl = generate_sample_data(350); cnt = len(dl)
                    self.root.after(0, lambda: self._append_log(
                        f'>>> 模拟数据生成完成! 共 {cnt} 条', 'bold'))
                    clear_table(); insert_jobs(dl)
                self.root.after(0, self._after_load)
                self.root.after(0, lambda: self._set_status(f'完成，共 {cnt} 条'))
            except Exception as e:
                self.root.after(0, lambda: self._append_log(f'!!! 出错: {e}', 'error'))
                dl = generate_sample_data(350); cnt = len(dl)
                self.root.after(0, lambda: self._append_log(
                    f'>>> 模拟数据生成完成! 共 {cnt} 条', 'bold'))
                clear_table(); insert_jobs(dl)
                self.root.after(0, self._after_load)
            finally:
                self.root.after(0, lambda: self._append_log(
                    '=== 爬取结束 ===', 'bold'))
                self.root.after(0, self._crawl_done)
        threading.Thread(target=run, daemon=True).start()

    def _crawl_done(self):
        self.is_crawling = False; self.progress_bar.stop()
        self.status_dot.config(fg=CLR_GREEN)
        self.status_label.config(text=' 就绪', fg=CLR_GREEN)
        self.crawl_log_widget = None
        fd = self._get_filtered_df()
        if self.view_mode == 'table' and fd is not None:
            self._show_table(fd)
        elif self.current_chart:
            # 爬取完成后，筛选恢复全部，重新预渲染
            if self.df is not None and not self.df.empty:
                self._pre_render_all(self.df)
                self._display_chart(self.current_chart)

    # ── 数据操作 ───────────────────────────────────────

    def _refresh(self):
        if self.df is None or self.df.empty:
            messagebox.showwarning('提示', '先获取数据'); return
        self._set_status('刷新中...')
        self.df = clean_data(self.df)
        self._refresh_stats(); self._refresh_filter_options()
        fd = self._get_filtered_df()
        self.filter_count_label.config(text=f'共 {len(fd)} 条' if fd is not None else '')
        if self.view_mode == 'table':
            self._show_table(fd)
        elif fd is not None and not fd.empty:
            self._pre_render_all(fd)
            if self.current_chart:
                self._display_chart(self.current_chart)
        self._set_status('刷新完成')

    def _export_csv(self):
        if self.df is None or self.df.empty:
            messagebox.showwarning('提示', '无数据'); return
        p = filedialog.asksaveasfilename(defaultextension='.csv',
                                          filetypes=[('CSV', '*.csv')])
        if p:
            sp = export_to_csv(self.df, os.path.basename(p))
            shutil.copy2(sp, p)
            messagebox.showinfo('提示', f'已导出:\n{p}')

    def _export_xls(self):
        if self.df is None or self.df.empty:
            messagebox.showwarning('提示', '无数据'); return
        p = filedialog.asksaveasfilename(defaultextension='.xlsx',
                                          filetypes=[('Excel', '*.xlsx')])
        if p:
            sp = export_to_excel(self.df, os.path.basename(p))
            shutil.copy2(sp, p)
            messagebox.showinfo('提示', f'已导出:\n{p}')

    def _clear_db(self):
        if self.df is None or self.df.empty: return
        if not messagebox.askyesno('确认', '清空所有数据？'): return
        clear_table()
        self.df = None; self.current_chart = None; self.current_figure = None
        self._chart_cache.clear()
        self._clear_view(); self._show_welcome()
        for w in self.tab_buttons: w.destroy()
        self.tab_buttons.clear()
        self._refresh_stats()
        self.filter_count_label.config(text='')
        self._set_status('已清空')

    def _after_load(self): self._load_existing_data()

    def _load_existing_data(self):
        try:
            cnt = get_job_count()
            if cnt > 0:
                self._set_status(f'正在加载 {cnt} 条数据...')
                self.df = load_dataframe()
                self.df = clean_data(self.df)
                self._refresh_stats()
                self._refresh_filter_options()
                fd = self._get_filtered_df()
                self.filter_count_label.config(
                    text=f'共 {len(fd)} 条' if fd is not None else '')
                if fd is not None and not fd.empty:
                    self._pre_render_all(fd)
                    # 选中第一个维度
                    btn = self.sidebar_buttons[0] if self.sidebar_buttons else None
                    if btn:
                        self._on_sidebar_click(btn)
                self._set_status(f'已加载 {cnt} 条数据')
            else:
                self._set_status('数据库为空，正在自动生成数据...')
                self._auto_load()
        except Exception as e:
            self._set_status(f'加载失败: {e}')

    def _auto_load(self):
        dl = generate_sample_data(350)
        clear_table(); insert_jobs(dl)
        self.df = load_dataframe()
        self.df = clean_data(self.df)
        self._refresh_stats(); self._refresh_filter_options()
        fd = self._get_filtered_df()
        self.filter_count_label.config(
            text=f'共 {len(fd)} 条' if fd is not None else '')
        if fd is not None and not fd.empty:
            self._pre_render_all(fd)
            btn = self.sidebar_buttons[0] if self.sidebar_buttons else None
            if btn:
                self._on_sidebar_click(btn)
        self._set_status(f'已加载 {len(self.df)} 条数据')

    def _on_close(self):
        self.root.destroy()


# ── 颜色工具 ──────────────────────────────────────────

def _dark(h, a=22):
    r,g,b = int(h[1:3],16), int(h[3:5],16), int(h[5:7],16)
    return f'#{max(r-a,0):02x}{max(g-a,0):02x}{max(b-a,0):02x}'

def _light(h, a=18):
    r,g,b = int(h[1:3],16), int(h[3:5],16), int(h[5:7],16)
    return f'#{min(r+a,255):02x}{min(g+a,255):02x}{min(b+a,255):02x}'


def main():
    root = tk.Tk()
    app = MainWindow(root)
    root.mainloop()

if __name__ == '__main__':
    main()
