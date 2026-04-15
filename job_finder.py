# job_finder.py
from jobspy import scrape_jobs, Site
import requests
import os
import openai
import json
import re

# 请将以下 ADZUNA_APP_ID 和 ADZUNA_API_KEY 替换为你的真实密钥
ADZUNA_APP_ID = os.environ.get("ADZUNA_APP_ID", "")
ADZUNA_API_KEY = os.environ.get("ADZUNA_API_KEY", "")

def fetch_jobs_jobspy(role, location):
    jobs_df = scrape_jobs(
        site_type=[Site.INDEED, Site.LINKEDIN],
        search_term=role,
        location=location,
        results_wanted=20  # 减少爬取数量以加快速度
    )
    # Convert DataFrame to list of dictionaries
    if isinstance(jobs_df, list):
        return jobs_df
    return jobs_df.to_dict('records') if len(jobs_df) > 0 else []

def fetch_jobs_adzuna(role, location):
    url = "https://api.adzuna.com/v1/api/jobs/us/search/1"
    params = { 
        "app_id": ADZUNA_APP_ID, 
        "app_key": ADZUNA_API_KEY, 
        "what": role, 
        "where": location, 
        "results_per_page": 50, 
        "content-type": "application/json" 
    }
    response = requests.get(url, params=params)
    if response.ok:
        data = response.json()
        return data.get("results", [])
    return []

def fetch_jobs_remoteok(keyword):
    url = "https://remoteok.com/api"
    response = requests.get(url)
    if response.ok:
        jobs = response.json()
        # 过滤远程职位
        return [job for job in jobs if isinstance(job, dict) and keyword.lower() in job.get("position", "").lower()]
    return []

def deduplicate(jobs):
    seen = set()
    unique_jobs = []
    for job in jobs:
        key = job.get("url") or job.get("id")
        if key and key not in seen:
            seen.add(key)
            unique_jobs.append(job)
    return unique_jobs

def pre_filter_jobs(jobs, exclude_list):
    """
    预处理职位列表，过滤掉标题中包含排除关键词的职位。

    :param jobs: 原始职位列表
    :param exclude_list: 包含排除关键词的列表
    :return: 过滤后的职位列表
    """
    filtered_jobs = []
    for job in jobs:
        title = job.get("title", "").lower()
        if not any(exclude.lower() in title for exclude in exclude_list):
            filtered_jobs.append(job)
    return filtered_jobs

def fetch_all_jobs(profile):
    all_jobs = []
    for role in profile["desired_roles"]:
        for location in profile["locations"]:
            all_jobs += fetch_jobs_jobspy(role, location)
            all_jobs += fetch_jobs_adzuna(role, location)
        all_jobs += fetch_jobs_remoteok(role)
    return deduplicate(all_jobs)

# 保存职位信息为JSON文件
def save_jobs_to_json(jobs, filename):
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(jobs, f, ensure_ascii=False, indent=2)

def rank_jobs_with_gpt(jobs, user_profile):
    """
    使用 OpenAI GPT 对职位进行匹配度排序。

    :param jobs: 过滤后的职位列表
    :param user_profile: 用户画像（字符串）
    :return: 按匹配度排序的职位列表
    """
    openai.api_key = os.environ.get("OPENAI_API_KEY", "")

    # 限制职位列表的长度
    jobs = jobs[:10]  # 考虑前 5 个职位

    # 缩短职位描述内容
    def truncate_description(description, max_length=100):
        if len(description) > max_length:
            return description[:max_length] + "..."
        return description

    simplified_jobs = [
        {
            "title": job.get("title"),
            "company": job.get("company"),
            "location": job.get("location"),
            "description": truncate_description(job.get("description", "No description available."))
        }
        for job in jobs
    ]

    prompt = f"""
    以下是用户画像：
    {user_profile}

    以下是职位列表，请根据与用户画像的匹配度对职位进行排序。请输出职位标题、公司名称、工作地点和匹配度分数：
    {simplified_jobs}

    输出格式：
    [
        {{"title": "职位标题", "company": "公司名称", "location": "工作地点", "score": 匹配度分数}},
        ...
    ]
    """

    response = openai.ChatCompletion.create(
        model="gpt-4o-mini",  # 使用 GPT-4o-mini 模型
        messages=[
            {"role": "system", "content": "你是一个职业匹配助手。"},
            {"role": "user", "content": prompt}
        ],
        max_tokens=500  # 增加输出 token 数量
    )

    raw_response = response["choices"][0]["message"]["content"]

    try:
        # Extract JSON block from the raw response
        json_match = re.search(r"```json\n(.*?)\n```", raw_response, re.DOTALL)
        if not json_match:
            raise ValueError("No JSON block found in the response.")

        json_data = json_match.group(1)
        ranked_jobs = json.loads(json_data)

        # Merge additional fields from the original job data
        for ranked_job in ranked_jobs:
            for job in jobs:
                if ranked_job["title"] == job.get("title"):
                    ranked_job.update({
                        "company": job.get("company"),
                        "location": job.get("location")
                        # "description": job.get("description", "No description available.")
                    })
                    break

    except (json.JSONDecodeError, ValueError) as e:
        raise ValueError(f"Error parsing JSON response: {e}\nRaw response: {raw_response}")

    return ranked_jobs

# 示例调用
if __name__ == "__main__":
    # 用户画像示例
    user_profile = {
        "experience": "15+ years of global expertise in full-vehicle NVH and structural dynamics.",
        "education": "M.Eng. in Mechanical & Aerospace Engineering, B.Eng. in Industrial Engineering",
        "skills": [
            "Hypermesh", "OptiStruct", "Nastran", "Abaqus", "Python", "MATLAB",
            "Tire Modeling", "CAE-Test Correlation", "Rigid Body Kinematics",
            "DFSS Black Belt", "DOE", "Topology Optimization"
        ],
        "desired_roles": ["NVH CAE Engineer", "Simulation Engineer"],
        "locations": ["USA", "Remote"]
    }
    exclude_list = ["Technician", "Developer", "Architect", "Skillbridge", "DBA"]

    # 定义一个示例 profile
    profile = {
        "desired_roles": ["NVH CAE Engineer", "NVH Engineer"],
        "locations": ["USA", "Remote"]
    }

    # 获取所有职位
    all_jobs = fetch_all_jobs(profile)

    # 预处理职位列表
    filtered_jobs = pre_filter_jobs(all_jobs, exclude_list)

    # 调用 GPT 排序
    ranked_jobs = rank_jobs_with_gpt(filtered_jobs, user_profile)

    # 打印结果
    print(ranked_jobs)
