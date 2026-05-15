# 🤖 职位推荐Telegram Bot 设置指南

自动每天早上7点（PST）推送符合你背景的职位推荐到Telegram。

## 📋 前置要求

1. **Telegram Bot Token** — 从 [@BotFather](https://t.me/BotFather) 创建
2. **Telegram User ID** — 用 [@userinfobot](https://t.me/userinfobot) 查询
3. **Anthropic API Key** — 用于职位分析
4. **VPS** (可选) — 用于24/7运行

## 🚀 本地测试（Windows/Mac/Linux）

### 1. 安装依赖
```bash
pip install -r requirements.txt
```

### 2. 配置.env
```bash
cp .env.example .env
```

编辑 `.env`，填入：
```env
OPENAI_API_KEY=sk-proj-xxx
TELEGRAM_TOKEN=123456:ABCDefg
TELEGRAM_ALLOWED_USER_IDS=987654321
TIMEZONE=America/Los_Angeles
JOB_RECOMMENDATION_HOUR=7
```

**获取这些信息：**
- `TELEGRAM_TOKEN`: [@BotFather](https://t.me/BotFather) → `/newbot`
- `TELEGRAM_ALLOWED_USER_IDS`: 与任何bot聊天，然后用 [@userinfobot](https://t.me/userinfobot) 查ID
- `OPENAI_API_KEY`: https://platform.openai.com/api-keys

### 3. 测试bot
```bash
python job_telegram_bot.py
```

在Telegram中给你的bot发送消息：
- `推荐` - 获取今日职位推荐
- `帮助` - 显示帮助菜单

### 4. 手动触发推荐（测试）
```bash
python job_recommender.py
```

## 🌐 VPS部署（自动运行）

### 1. SSH连接到VPS
```bash
ssh user@your-vps-ip
cd /path/to/md2resume
```

### 2. 运行部署脚本
```bash
chmod +x deploy_vps.sh
./deploy_vps.sh
```

### 3. 配置.env
```bash
nano .env
# 填入你的Token和User ID
```

### 4. 启动服务
```bash
sudo systemctl start md2resume-job-bot
```

### 5. 检查状态
```bash
sudo systemctl status md2resume-job-bot
sudo journalctl -u md2resume-job-bot -f  # 实时日志
```

## 📊 工作原理

1. **分析简历** — 扫描 `input/master_resume_*.md` 文件
2. **生成画像** — 使用Claude分析你的职位偏好和技能
3. **爬取职位** — 从Indeed/LinkedIn/Adzuna爬取最新职位
4. **智能过滤** — 排除不匹配的职位（电池、初创等）
5. **排序推荐** — 返回最匹配的前5个职位
6. **推送Telegram** — 简洁的消息格式，包含职位链接

## ⚙️ 自定义配置

### 改变推荐时间
编辑 `.env`：
```env
JOB_RECOMMENDATION_HOUR=8  # 改为8点而不是7点
```

### 改变推荐数量
编辑 `job_telegram_bot.py`：
```python
await self.send_job_recommendations(message.chat_id, context, top_n=10)  # 改为10个
```

### 改变分析模型
编辑 `job_recommender.py`：
```python
self.model = "gpt-5.4"  # 用更强的模型（成本会增加）
```

## 🔧 故障排查

### "TELEGRAM_TOKEN not set"
- 检查 `.env` 文件是否存在且有TELEGRAM_TOKEN
- 确保Token正确无误

### "Telegram connection failed"
- 检查网络连接
- VPS可能需要科学上网访问Telegram API

### Bot不在早上7点推送
- 检查 `JOB_RECOMMENDATION_HOUR` 设置
- 检查 `TIMEZONE` 是否正确（PST = America/Los_Angeles）
- 查看日志：`sudo journalctl -u md2resume-job-bot`

### 推荐质量不好
- 确保 `input/` 目录下有至少一个 `master_resume_*.md` 文件
- Claude需要最近投过的简历来生成准确的画像
- 更多最近的简历 = 更准确的推荐

## 📝 日志查看

```bash
# 实时日志
sudo journalctl -u md2resume-job-bot -f

# 最后100行
sudo journalctl -u md2resume-job-bot -n 100

# 今天的日志
sudo journalctl -u md2resume-job-bot --since today
```

## 💡 提示

1. **增加推荐准确度**: 定期更新你在 `input/` 中的简历
2. **节省成本**: GPT-5.4 nano模型很便宜，足以完成这个任务
3. **可靠性**: systemd会自动重启失败的进程
4. **多用户**: 修改 `TELEGRAM_ALLOWED_USER_IDS` 可支持多个用户

## 🎯 下一步

- [ ] 获取Telegram Bot Token
- [ ] 获取Telegram User ID
- [ ] 获取Anthropic API Key
- [ ] 配置.env
- [ ] 本地测试
- [ ] VPS部署
- [ ] 确认每天早上收到推荐

祝求职顺利！☕
