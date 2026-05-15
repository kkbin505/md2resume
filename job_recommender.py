import json
import os
import glob
from datetime import datetime, timedelta
from openai import OpenAI
from job_finder import (
    fetch_all_jobs,
    pre_filter_jobs,
    deduplicate
)

class JobRecommender:
    def __init__(self, resumes_dir='input', cutoff_days=90):
        self.resumes_dir = resumes_dir
        self.cutoff_days = cutoff_days
        self.client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
        self.model = "gpt-5.4-mini"

    def get_recent_resumes(self):
        """获取最近投过的简历（用于生成职位画像）"""
        resume_files = glob.glob(os.path.join(self.resumes_dir, "master_resume_*.md"))
        cutoff_time = datetime.now() - timedelta(days=self.cutoff_days)

        recent_resumes = []
        for file_path in resume_files:
            if os.path.getmtime(file_path) > cutoff_time.timestamp():
                with open(file_path, 'r', encoding='utf-8') as f:
                    recent_resumes.append({
                        'name': os.path.basename(file_path),
                        'content': f.read()
                    })

        return recent_resumes

    def generate_profile(self, resumes):
        """基于投过的简历分析职位偏好和人才画像"""
        if not resumes:
            # 默认profile
            return {
                "desired_roles": ["NVH Engineer", "CAE Engineer", "Simulation Engineer"],
                "locations": ["USA"],
                "key_skills": ["NVH", "Nastran", "Abaqus", "Python","OptiStruct", "Hypermesh","Ansa","Simcenter"],
                "min_salary": 80000,
                "company_size_min": 500
            }

        # 合并最近的简历内容用于分析
        resumes_text = "\n---\n".join([r['content'] for r in resumes])

        prompt = f"""分析以下投递过的简历，总结这个人的职位偏好和核心竞争力。

简历内容：
{resumes_text}

请输出JSON格式的分析结果（返回纯JSON，无其他文本）：
{{
    "desired_roles": ["职位名称1", "职位名称2"],
    "locations": ["地点1", "地点2"],
    "key_skills": ["技能1", "技能2"],
    "min_salary": 预期最低薪资（数字），
    "company_size_min": 最小公司人数,
    "exclude_keywords": ["排除的关键词1", "排除的关键词2"]
}}"""

        response = self.client.chat.completions.create(
            model=self.model,
            max_completion_tokens=500,
            messages=[
                {"role": "user", "content": prompt}
            ]
        )

        try:
            profile_text = response.choices[0].message.content
            # 尝试提取JSON
            import re
            json_match = re.search(r'\{.*\}', profile_text, re.DOTALL)
            if json_match:
                profile = json.loads(json_match.group())
                return profile
        except:
            pass

        return {
            "desired_roles": ["NVH Engineer", "CAE Engineer"],
            "locations": ["USA"],
            "key_skills": ["NVH", "Simulation"],
            "min_salary": 80000,
            "company_size_min": 500,
            "exclude_keywords": ["Battery", "Thermal", "EV Battery"]
        }

    def rank_and_summarize_jobs(self, jobs, profile, top_n=8):
        """使用Gpt评估和排序职位，返回简洁的推荐"""
        if not jobs:
            return []

        # 只取前20个职位以节省tokens
        jobs_to_analyze = jobs[:20]

        jobs_text = "\n".join([
            f"职位{i+1}：\n"
            f"  标题: {job.get('title', 'N/A')}\n"
            f"  公司: {job.get('company', 'N/A')}\n"
            f"  地点: {job.get('location', 'N/A')}\n"
            f"  描述: {str(job.get('description', ''))[:200]}\n"
            f"  URL: {job.get('url', 'N/A')}"
            for i, job in enumerate(jobs_to_analyze)
        ])

        profile_text = f"""
期望职位: {', '.join(profile.get('desired_roles', []))}
核心技能: {', '.join(profile.get('key_skills', []))}
最低薪资: ${profile.get('min_salary', 80000)}
最小公司规模: {profile.get('company_size_min', 500)}人
"""

        prompt = f"""根据人才画像，从以下职位中找出最匹配的前{top_n}个，并简洁地说明理由。

人才画像：{profile_text}

职位列表：
{jobs_text}

请返回JSON数组格式（纯JSON，无其他文本）：
[
    {{
        "index": 职位编号,
        "title": "职位标题",
        "company": "公司名",
        "match_score": 匹配度0-100,
        "reason": "一句话为什么推荐"
    }}
]"""

        response = self.client.chat.completions.create(
            model=self.model,
            max_completion_tokens=800,
            messages=[
                {"role": "user", "content": prompt}
            ]
        )

        try:
            result_text = response.choices[0].message.content
            # 提取JSON
            import re
            json_match = re.search(r'\[.*\]', result_text, re.DOTALL)
            if json_match:
                recommendations = json.loads(json_match.group())
                # 补充完整的job信息
                for rec in recommendations:
                    idx = rec.get('index', 1) - 1
                    if 0 <= idx < len(jobs_to_analyze):
                        rec.update(jobs_to_analyze[idx])
                return recommendations[:top_n]
        except Exception as e:
            print(f"Error parsing recommendations: {e}")

        # 降级处理：返回前N个职位
        return [
            {
                "title": job.get('title', 'N/A'),
                "company": job.get('company', 'N/A'),
                "location": job.get('location', 'N/A'),
                "match_score": 70,
                "reason": "符合基本要求",
                "url": job.get('url', '#')
            }
            for job in jobs_to_analyze[:top_n]
        ]

    def get_daily_recommendations(self, top_n=5):
        """获取每日推荐职位"""
        # 1. 获取最近投过的简历
        resumes = self.get_recent_resumes()

        # 2. 生成职位画像
        profile = self.generate_profile(resumes)

        # 3. 爬取职位
        all_jobs = fetch_all_jobs(profile)

        # 4. 预处理
        exclude_list = profile.get('exclude_keywords', [
            "Battery", "Thermal", "EV Battery", "Technician",
            "Developer", "Architect", "Skillbridge", "DBA"
        ])
        filtered_jobs = pre_filter_jobs(all_jobs, exclude_list)
        filtered_jobs = deduplicate(filtered_jobs)

        # 5. 排序和总结
        recommendations = self.rank_and_summarize_jobs(
            filtered_jobs,
            profile,
            top_n=top_n
        )

        return {
            "profile": profile,
            "recommendations": recommendations,
            "timestamp": datetime.now().isoformat()
        }


def format_telegram_message(data):
    """将推荐转换为Telegram友好的格式"""
    recs = data.get('recommendations', [])

    if not recs:
        return "☕ 早上好！今天没有发现匹配的职位，继续加油！"

    message = f"☕ 早上好！找到 {len(recs)} 个职位推荐：\n\n"

    for i, rec in enumerate(recs, 1):
        title = rec.get('title', 'N/A')
        company = rec.get('company', 'N/A')
        location = rec.get('location', 'N/A')
        match = rec.get('match_score', 0)
        reason = rec.get('reason', '')
        url = rec.get('url', '#')

        message += f"{i}️⃣ *{title}* | {company}\n"
        message += f"   📍 {location} | ⭐ {match}%\n"
        message += f"   💡 {reason}\n"
        message += f"   🔗 [申请]({url})\n\n"

    message += "祝求职顺利！💪"
    return message


def date_handler(obj):
    if hasattr(obj, 'isoformat'):
        return obj.isoformat()
    return str(obj)

if __name__ == "__main__":
    recommender = JobRecommender()
    data = recommender.get_daily_recommendations(top_n=5)

    print("推荐数据：")
    print(json.dumps(data, indent=2, ensure_ascii=False, default=date_handler))

    print("\n\nTelegram消息预览：")
    print(format_telegram_message(data))
