import time
import random
import logging
import re
import requests
from datetime import datetime, timedelta
from urllib.parse import quote
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

# ---- spider config (实习僧) ----

BASE_URL = "https://www.shixiseng.com/interns?keyword={}&city=%E5%85%A8%E5%9B%BD&page={}"
KEYWORDS = ["Python", "数据分析", "爬虫", "后端"]
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
]
REQUEST_DELAY_MIN = 1
REQUEST_DELAY_MAX = 3
TIMEOUT = 10
MAX_RETRIES = 2
MAX_PAGES = 3
TARGET_COUNT = 300


def get_headers():
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Accept-Encoding": "gzip, deflate",
        "Connection": "keep-alive",
    }


def get_url(keyword, page):
    """实习僧搜索URL"""
    return BASE_URL.format(quote(keyword), page)


# ---- fetcher ----

_session = None


def _get_session():
    """获取或创建持久化Session对象，复用TCP连接"""
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers.update({
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
        })
    return _session


def _random_delay():
    """随机延迟，模拟人类浏览行为，降低被封风险"""
    delay = random.uniform(REQUEST_DELAY_MIN, REQUEST_DELAY_MAX)
    logger.debug("等待 %.1f 秒后继续请求...", delay)
    time.sleep(delay)


def fetch(url, headers=None):
    """
    发送GET请求，带重试机制

    Args:
        url: 目标URL
        headers: 自定义请求头，为None时使用随机User-Agent

    Returns:
        响应文本内容，失败返回None
    """
    if headers is None:
        headers = get_headers()

    session = _get_session()

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            logger.info("请求 [%d/%d]: %s", attempt, MAX_RETRIES, url[:80])
            response = session.get(
                url,
                headers=headers,
                timeout=TIMEOUT,
            )
            response.raise_for_status()
            response.encoding = response.apparent_encoding
            _random_delay()
            logger.info("请求成功，获取 %d 字节数据", len(response.text))
            return response.text

        except requests.exceptions.Timeout:
            logger.warning("请求超时 [%d/%d]: %s", attempt, MAX_RETRIES, url[:60])
        except requests.exceptions.HTTPError as e:
            logger.warning("HTTP错误 [%d/%d]: %s - %s", attempt, MAX_RETRIES, url[:60], e)
            if response.status_code < 500:
                return None
        except requests.exceptions.ConnectionError as e:
            logger.warning("连接错误 [%d/%d]: %s", attempt, MAX_RETRIES, e)
        except requests.exceptions.RequestException as e:
            logger.warning("请求异常 [%d/%d]: %s", attempt, MAX_RETRIES, e)

        if attempt < MAX_RETRIES:
            backoff = REQUEST_DELAY_MIN * (2 ** attempt)
            logger.info("等待 %.1f 秒后重试...", backoff)
            time.sleep(backoff)

    logger.error("已达最大重试次数，请求失败: %s", url)
    return None


# ---- parser ----


def _parse_intern_salary(text):
    """
    解析实习僧薪资（日薪按22天折算为月薪K）
    "150-200/天" → (3.3, 4.4) K/月
    "8-12K" → (8, 12) 已经是月薪
    """
    if not text:
        return 0, 0
    text = str(text).strip()
    # 匹配 "150-200/天"
    m = re.search(r'(\d+)\s*-\s*(\d+)\s*[\\/]?\s*天', text)
    if m:
        return round(int(m.group(1)) * 22 / 1000, 1), round(int(m.group(2)) * 22 / 1000, 1)
    # 匹配 "3-5K/月" 或 "3K-5K"
    m = re.search(r'(\d+\.?\d*)\s*[kK]?\s*-\s*(\d+\.?\d*)\s*[kK]', text)
    if m:
        return float(m.group(1)), float(m.group(2))
    # 单值 "150/天"
    m = re.search(r'(\d+)\s*[\\/]?\s*天', text)
    if m:
        val = round(int(m.group(1)) * 22 / 1000, 1)
        return val, val
    # 单值 "8K"
    m = re.search(r'(\d+\.?\d*)\s*[kK]', text)
    if m:
        val = float(m.group(1))
        return val, val
    return 0, 0


def _clean_text(element_or_text):
    """提取文本并清理图标字体乱码"""
    if element_or_text is None:
        return ''
    if isinstance(element_or_text, str):
        text = element_or_text
    else:
        text = element_or_text.get_text(separator=' ', strip=True)
    text = re.sub(r'[\ue000-\uf8ff\u200b\u200c\u200d\uf000-\uffff]+', '', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def parse_job_list(html):
    """
    解析实习僧招聘列表页HTML

    Args:
        html: 页面HTML文本

    Returns:
        list[dict]: 招聘信息字典列表
    """
    if not html:
        return []

    soup = BeautifulSoup(html, 'lxml')
    jobs = []

    # 实习僧页面: 先尝试通用选择器, 再加调试日志
    job_items = soup.select('.intern-wrap')
    if not job_items:
        job_items = soup.select('a[href*="/intern/"]')

    logger.info("找到 %d 个岗位元素", len(job_items))

    for item in job_items[:30]:  # 限制每页30个
        try:
            # 提取链接和文本
            link = item.get('href', '') if item.name == 'a' else ''
            text_all = item.get_text(separator='|', strip=True)
            parts = [p.strip() for p in text_all.split('|') if p.strip()]

            if not parts:
                continue

            job_title = parts[0] if parts else ''
            # 过滤掉纯数字/乱码的标题
            if len(job_title) < 2 or job_title.isdigit():
                continue

            # 公司名取第二个有效片段
            company_idx = 1
            company_name = parts[company_idx] if len(parts) > company_idx else ''
            # 跳过明显不是公司名的片段（薪资、日期等）
            if company_name and ('/' in company_name or '-' in company_name or '天' in company_name):
                company_idx = 2
                company_name = parts[company_idx] if len(parts) > company_idx else ''
            if not company_name:
                company_name = '未知公司'

            salary_text = ''
            for p in parts[1:]:
                if re.search(r'\d+[kK千万元天]', p):
                    salary_text = p
                    break

            city = ''
            for p in parts[1:]:
                if any(c in p for c in ['北京','上海','深圳','广州','杭州','成都','南京','武汉','西安','苏州','重庆','长沙','天津','郑州','东莞','合肥','厦门','宁波','青岛','大连','全国']):
                    city = p
                    break

            salary_min, salary_max = _parse_intern_salary(salary_text)

            job = {
                'job_title': job_title,
                'company_name': company_name,
                'city': city.split('-')[0].strip() if city else '',
                'salary_min': salary_min,
                'salary_max': salary_max,
                'education': '',
                'experience': '',
                'job_description': '',          # 列表页无详细描述, 留空
                'skills_tags': '',              # 列表页无技能标签, 留空(模拟数据会补全)
                'company_size': '',
                'industry': '',
                'pub_date': datetime.now().strftime('%Y-%m-%d'),
                'welfare_tags': '',
            }
            jobs.append(job)

        except Exception as e:
            logger.warning("解析单条招聘信息出错: %s", e)
            continue

    logger.info("从HTML中解析出 %d 条招聘信息", len(jobs))
    return jobs


# ========== 模拟数据生成 ==========

_CITIES = [
    '北京', '上海', '深圳', '杭州', '广州', '成都', '南京', '武汉', '西安',
    '苏州', '重庆', '长沙', '天津', '郑州', '东莞', '合肥', '厦门', '宁波', '青岛', '大连',
]

_INDUSTRIES = [
    '互联网/电子商务', '计算机软件', '金融/投资/证券', '教育培训', '医疗/健康',
    '电子技术/半导体', '汽车', '房地产', '机械/设备', '快速消费品',
    '制药/生物工程', '通信/电信', '新能源', '物流/运输', '专业服务',
]

_EDUCATION_LEVELS = ['大专', '本科', '硕士', '博士', '不限']

_EXPERIENCE_LEVELS = ['应届生', '1-3年', '3-5年', '5-10年', '10年以上', '不限']

_WELFARE_TAGS = [
    '五险一金', '带薪年假', '年终奖金', '定期体检',
    '弹性工作', '周末双休', '节日福利', '员工旅游',
]

_COMPANY_SIZES = [
    '少于50人', '50-150人', '150-500人', '500-1000人',
    '1000-5000人', '5000-10000人', '10000人以上',
]

_SKILLS_LIST = [
    'Python', 'SQL', '数据分析', '机器学习', '数据挖掘',
    'Tableau', 'Power BI', 'Spark', 'Hadoop', 'Excel', 'R', 'SAS',
    'Hive', '数据建模', '数据可视化', 'ETL', 'A/B测试', '深度学习',
    'NLP', 'CV', '推荐系统', '数据仓库', 'OLAP', 'NoSQL', 'MySQL',
    'Oracle', 'MongoDB', 'Redis', 'Elasticsearch', 'Docker', 'Kubernetes',
    'Linux', 'Git', '敏捷开发', '项目管理', '需求分析', '用户画像',
    '精准营销', '风控模型',
]

_COMPANY_PREFIXES = [
    '华', '盛', '融', '创', '博', '锐', '领', '腾', '恒', '智',
    '信', '泰', '安', '达', '通', '源', '辉', '杰', '诚', '嘉',
    '蓝', '星', '新', '中', '金', '银', '瑞', '优', '卓', '鼎',
]

_COMPANY_SUFFIXES = [
    '科技', '信息', '数据', '网络', '软件', '集团', '控股',
    '智能', '互联', '云计算', '大数据', '信息科技', '数字科技',
    '技术', '咨询', '传媒', '电子', '通信', '生物', '医药',
]

_JOB_KEYWORDS = [
    '数据分析师', 'Python开发工程师', '数据采集工程师', '测试开发工程师',
    '数据工程师', '算法工程师', '数据仓库工程师', 'BI工程师',
    '数据产品经理', '大数据开发工程师', '机器学习工程师', '数据运营',
    'ETL工程师', '数据建模工程师', '数据治理工程师',
]

_CITY_SALARY_BASE = {
    '北京': (12, 25), '上海': (12, 24), '深圳': (11, 23),
    '杭州': (10, 22), '广州': (9, 20), '成都': (8, 18),
    '南京': (8, 18), '武汉': (7, 16), '西安': (6, 15),
    '苏州': (8, 17), '重庆': (7, 15), '长沙': (7, 15),
    '天津': (7, 15), '郑州': (6, 14), '东莞': (6, 14),
    '合肥': (7, 15), '厦门': (7, 15), '宁波': (7, 15),
    '青岛': (7, 15), '大连': (6, 14),
}

_JOB_SKILLS = {
    '数据分析师': ['SQL', 'Python', 'Excel', 'Tableau', '数据分析', '数据可视化', 'R', 'Hive', 'A/B测试', '数据建模', 'Power BI', '统计学'],
    'Python开发工程师': ['Python', 'Django', 'Flask', 'MySQL', 'Redis', 'Linux', 'Git', 'Docker', 'MongoDB', 'Elasticsearch', 'Celery', 'Nginx'],
    '数据采集工程师': ['Python', 'Scrapy', 'Selenium', '正则表达式', 'XPath', 'MySQL', 'Redis', 'MongoDB', '代理IP', 'SQL', '数据清洗', 'ETL'],
    '测试开发工程师': ['Python', 'Selenium', '自动化测试', '性能测试', 'Jenkins', 'Docker', 'Linux', 'SQL', 'JMeter', 'Git', '接口测试', 'pytest'],
    '数据运营': ['SQL', 'Excel', 'Python', 'Tableau', '数据分析', '用户画像', 'A/B测试', 'Power BI', '数据可视化', 'R', '统计学', 'BI'],
    'ETL工程师': ['SQL', 'Python', '数据仓库', 'ETL', 'Hive', 'Spark', 'Shell', '维度建模', 'DataStage', 'Kettle', '数据质量', '调度'],
    '数据建模工程师': ['SQL', 'Python', '数据建模', '维度建模', 'ER图', '数据仓库', 'Hive', 'Spark', '大数据平台', 'Tableau', '统计学', '机器学习'],
    '数据治理工程师': ['SQL', '数据治理', '数据质量', '元数据管理', '数据标准', '数据安全', 'Python', '数据血缘', 'Atlas', 'Hive', '大数据', '项目管理'],
}


def generate_sample_data(count=350):
    """
    生成逼真的模拟招聘数据，用于离线演示和分析

    Args:
        count: 生成数据条数，默认350

    Returns:
        list[dict]: 模拟招聘数据
    """
    random.seed(42)
    data = []

    for i in range(count):
        city = random.choice(_CITIES)
        industry = random.choice(_INDUSTRIES)
        education = random.choice(_EDUCATION_LEVELS)
        experience = random.choice(_EXPERIENCE_LEVELS)
        company_size = random.choice(_COMPANY_SIZES)

        prefix = random.choice(_COMPANY_PREFIXES)
        suffix = random.choice(_COMPANY_SUFFIXES)
        if random.random() > 0.5:
            prefix2 = random.choice(_COMPANY_PREFIXES)
            company_name = f"{prefix}{prefix2}{suffix}有限公司"
        else:
            company_name = f"{city}{prefix}{suffix}有限公司"

        job_title = random.choice(_JOB_KEYWORDS)
        if random.random() < 0.2:
            level_prefix = random.choice(['高级', '资深', '', '初级'])
            job_title = f"{level_prefix}{job_title}"

        base_min, base_max = _CITY_SALARY_BASE.get(city, (6, 14))
        salary_min = round(random.uniform(base_min - 2, base_min + 2), 1)
        salary_max = round(random.uniform(salary_min + 2, base_max + 5), 1)
        salary_min = max(3, salary_min)
        salary_max = max(salary_min + 1, salary_max)

        skills_pool = _JOB_SKILLS.get(job_title, _SKILLS_LIST[:8])
        num_skills = random.randint(3, 7)
        selected_skills = random.sample(skills_pool, min(num_skills, len(skills_pool)))
        skills_tags = ','.join(selected_skills)

        num_welfare = random.randint(2, 5)
        selected_welfare = random.sample(_WELFARE_TAGS, min(num_welfare, len(_WELFARE_TAGS)))
        welfare_tags = ','.join(selected_welfare)

        days_ago = random.randint(0, 90)
        pub_date = (datetime.now() - timedelta(days=days_ago)).strftime('%Y-%m-%d')

        description = _generate_description(job_title, selected_skills)

        job = {
            'job_title': job_title,
            'company_name': company_name,
            'city': city,
            'salary_min': salary_min,
            'salary_max': salary_max,
            'education': education,
            'experience': experience,
            'job_description': description,
            'skills_tags': skills_tags,
            'company_size': company_size,
            'industry': industry,
            'pub_date': pub_date,
            'welfare_tags': welfare_tags,
        }
        data.append(job)

    logger.info("生成 %d 条模拟招聘数据", len(data))
    return data


def _generate_description(job_title, skills):
    """生成模拟的职位描述文本"""
    skill_text = '、'.join(skills[:4])
    city = random.choice(_CITIES)

    templates = [
        f"岗位职责：\n1. 负责{job_title}相关项目的开发与维护\n2. 参与需求分析和技术方案设计\n3. 编写相关技术文档\n4. 与团队成员协作完成项目目标\n\n任职要求：\n1. 熟练掌握{skill_text}等技术\n2. 具备良好的沟通能力和团队合作精神\n3. 有相关项目经验者优先",
        f"工作内容：\n1. 参与公司核心产品的{job_title}工作\n2. 负责数据分析和业务洞察\n3. 优化现有系统架构\n4. 跟踪业界技术发展动态\n\n岗位要求：\n1. 精通{skill_text}\n2. 具有良好的逻辑思维和问题解决能力\n3. 有大型互联网公司工作经验优先",
        f"职位描述：\n1. 负责{job_title}相关模块的设计与实现\n2. 参与代码review和性能优化\n3. 编写单元测试和集成测试\n4. 配合产品经理完成需求落地\n\n能力要求：\n1. 熟悉{skill_text}\n2. 具备较强的学习能力和自驱力\n3. 能够承受一定的工作压力",
        f"岗位描述：\n1. 负责公司{job_title}的技术攻关\n2. 参与系统架构设计\n3. 指导初中级工程师成长\n4. 推动技术创新落地\n\n任职资格：\n1. 熟练掌握{skill_text}\n2. 有团队管理经验者优先\n3. 具备较强的抗压能力和责任心",
    ]

    return random.choice(templates)


# ---- pipeline ----


def crawl_jobs(keywords=None, max_pages=5, callback=None):
    """
    多关键词、多页爬取调度器

    Args:
        keywords: 搜索关键词列表，默认使用KEYWORDS
        max_pages: 每个关键词的最大爬取页数
        callback: 进度回调函数 callback(keyword, page, job_count)，用于GUI集成

    Returns:
        (data_list, total_count): 招聘数据列表和总数
    """
    if keywords is None:
        keywords = KEYWORDS

    max_pages = max_pages or MAX_PAGES
    seen = set()
    all_jobs = []

    total_tasks = len(keywords) * max_pages
    completed_tasks = 0

    logger.info("开始爬取，共 %d 个关键词，每关键词 %d 页", len(keywords), max_pages)

    for keyword in keywords:
        for page in range(1, max_pages + 1):
            url = get_url(keyword, page)
            logger.info("爬取: 关键词=%s 第%d页", keyword, page)

            html = fetch(url)

            if html is None:
                logger.warning("关键词=%s 第%d页 请求失败，尝试下一页", keyword, page)
                completed_tasks += 1
                if callback:
                    callback(keyword, page, len(all_jobs))
                continue

            jobs = parse_job_list(html)

            valid_count = 0
            for job in jobs:
                dedup_key = f"{job.get('job_title', '')}|{job.get('company_name', '')}"
                if dedup_key not in seen:
                    seen.add(dedup_key)
                    all_jobs.append(job)
                    valid_count += 1

            logger.info("关键词=%s 第%d页 新增 %d 条有效数据", keyword, page, valid_count)

            completed_tasks += 1
            if callback:
                callback(keyword, page, len(all_jobs))

    logger.info("爬取完成，共获取 %d 条有效数据", len(all_jobs))

    if len(all_jobs) < TARGET_COUNT:
        shortage = TARGET_COUNT - len(all_jobs)
        logger.warning("真实数据不足，目标 %d 条，实际 %d 条，补充 %d 条模拟数据",
                       TARGET_COUNT, len(all_jobs), shortage)

        sample_data = generate_sample_data(count=TARGET_COUNT)

        for job in sample_data:
            dedup_key = f"{job.get('job_title', '')}|{job.get('company_name', '')}"
            if dedup_key not in seen:
                seen.add(dedup_key)
                all_jobs.append(job)

            if len(all_jobs) >= TARGET_COUNT:
                break

        if callback:
            callback('模拟数据', 0, len(all_jobs))

    logger.info("最终数据总量: %d 条", len(all_jobs))
    return all_jobs, len(all_jobs)
