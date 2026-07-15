import logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')

from spider import crawl_jobs

print('Testing real crawl...')
dl, cnt = crawl_jobs(keywords=['Python'], max_pages=1)
print(f'\nResult: {cnt} jobs')
for j in dl[:10]:
    print(f'{j["job_title"]} | {j["company_name"]} | {j["salary_min"]}-{j["salary_max"]}K')
