#!/usr/bin/env python3
"""
快速测试脚本 - 验证所有配置是否正确
"""

import os
import sys
from dotenv import load_dotenv
from pathlib import Path

# 加载.env
load_dotenv()

def check_env_vars():
    """检查必要的环境变量"""
    print("🔍 检查环境变量...")

    required_vars = {
        "OPENAI_API_KEY": "OpenAI API密钥",
        "TELEGRAM_TOKEN": "Telegram Bot Token",
        "TELEGRAM_ALLOWED_USER_IDS": "允许的Telegram用户ID"
    }

    missing = []
    for var, description in required_vars.items():
        value = os.environ.get(var)
        if value:
            # 隐藏敏感信息
            display = value[:10] + "***" if len(value) > 10 else "***"
            print(f"  ✅ {var}: {display}")
        else:
            print(f"  ❌ {var}: 未设置")
            missing.append(var)

    return len(missing) == 0


def check_resumes():
    """检查简历文件"""
    print("\n📄 检查简历文件...")

    resumes_dir = Path("input")
    if not resumes_dir.exists():
        print(f"  ❌ {resumes_dir} 目录不存在")
        return False

    resume_files = list(resumes_dir.glob("master_resume_*.md"))

    if not resume_files:
        print(f"  ⚠️  没有找到 master_resume_*.md 文件")
        print(f"      请在 {resumes_dir} 目录下创建至少一个简历文件")
        return False

    print(f"  ✅ 找到 {len(resume_files)} 个简历文件:")
    for f in resume_files:
        size = f.stat().st_size / 1024  # KB
        print(f"      - {f.name} ({size:.1f} KB)")

    return True


def test_openai_api():
    """测试OpenAI API连接"""
    print("\n🤖 测试OpenAI API...")

    try:
        from openai import OpenAI

        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            print("  ❌ OPENAI_API_KEY 未设置")
            return False

        client = OpenAI(api_key=api_key)

        response = client.chat.completions.create(
            model="gpt-5.4-nano",
            max_completion_tokens=100,
            messages=[
                {"role": "user", "content": "Say 'Hello' in one word."}
            ]
        )

        result = response.choices[0].message.content
        print(f"  ✅ API 连接成功")
        print(f"      响应: {result}")
        return True

    except Exception as e:
        print(f"  ❌ API 连接失败: {e}")
        return False


def test_telegram_api():
    """测试Telegram Bot连接"""
    print("\n📱 测试Telegram Bot...")

    try:
        from telegram import Bot
        import asyncio

        token = os.environ.get("TELEGRAM_TOKEN")
        if not token:
            print("  ❌ TELEGRAM_TOKEN 未设置")
            return False

        bot = Bot(token=token)

        async def check_bot():
            try:
                user = await bot.get_me()
                print(f"  ✅ Bot 连接成功")
                print(f"      Bot用户名: @{user.username}")
                print(f"      Bot ID: {user.id}")
                return True
            except Exception as e:
                print(f"  ❌ Bot 连接失败: {e}")
                return False

        return asyncio.run(check_bot())

    except Exception as e:
        print(f"  ❌ Telegram 测试失败: {e}")
        return False


def test_job_recommender():
    """测试职位推荐引擎"""
    print("\n🎯 测试职位推荐引擎...")

    try:
        from job_recommender import JobRecommender, format_telegram_message

        print("  ⏳ 生成职位推荐（这可能需要30秒）...")

        recommender = JobRecommender()
        data = recommender.get_daily_recommendations(top_n=3)

        recommendations = data.get('recommendations', [])
        print(f"  ✅ 推荐生成成功")
        print(f"      找到 {len(recommendations)} 个职位")

        if recommendations:
            print("\n  示例推荐：")
            for i, rec in enumerate(recommendations[:2], 1):
                print(f"      {i}. {rec.get('title', 'N/A')} @ {rec.get('company', 'N/A')}")
                print(f"         匹配度: {rec.get('match_score', 0)}%")

        print("\n  Telegram 消息预览：")
        message = format_telegram_message(data)
        lines = message.split('\n')
        for line in lines[:10]:
            print(f"      {line}")
        if len(lines) > 10:
            print(f"      ... ({len(lines) - 10} 更多行)")

        return True

    except Exception as e:
        print(f"  ❌ 推荐引擎测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    print("=" * 50)
    print("📋 md2resume Job Bot 配置检查")
    print("=" * 50)

    results = {
        "环境变量": check_env_vars(),
        "简历文件": check_resumes(),
        "OpenAI API": test_openai_api(),
        "Telegram Bot": test_telegram_api(),
        "职位推荐引擎": test_job_recommender(),
    }

    print("\n" + "=" * 50)
    print("📊 检查结果总结：")
    print("=" * 50)

    all_passed = True
    for check, result in results.items():
        status = "✅ 通过" if result else "❌ 失败"
        print(f"{check}: {status}")
        if not result:
            all_passed = False

    print("\n" + "=" * 50)

    if all_passed:
        print("✨ 所有检查通过！")
        print("\n接下来：")
        print("  1. 本地测试: python job_telegram_bot.py")
        print("  2. VPS部署: ./deploy_vps.sh")
    else:
        print("❌ 有些检查失败，请查看上面的错误信息")
        sys.exit(1)


if __name__ == "__main__":
    main()
