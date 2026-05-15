import asyncio
import logging
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from telegram import Update
from telegram.ext import Application, ContextTypes, MessageHandler, filters
from telegram.error import TelegramError
from dotenv import load_dotenv
from job_recommender import JobRecommender, format_telegram_message

load_dotenv()

logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

class JobRecommendationBot:
    def __init__(self):
        self.token = os.environ.get("JOB_BOT_TOKEN")
        self.allowed_user_ids = [
            int(uid.strip())
            for uid in os.environ.get("TELEGRAM_ALLOWED_USER_IDS", "").split(",")
            if uid.strip()
        ]
        self.timezone = os.environ.get("TIMEZONE", "America/Los_Angeles")
        self.recommendation_hour = int(os.environ.get("JOB_RECOMMENDATION_HOUR", 7))
        self.application = None
        self.recommender = JobRecommender()
        self.last_recommendation_date = None

    def initialize(self):
        """初始化Telegram Bot"""
        if not self.token:
            raise ValueError("JOB_BOT_TOKEN not set in environment")

        self.application = Application.builder().token(self.token).build()

        # 注册消息处理器
        self.application.add_handler(
            MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message)
        )

        # 注册启动和定时任务
        self.application.post_init = self._post_init

        logger.info("Job Recommendation Bot initialized")

    async def _post_init(self, application):
        """Bot启动后的初始化"""
        bot = application.bot
        bot_user = await bot.get_me()
        logger.info(f"Bot logged in as @{bot_user.username} (ID: {bot_user.id})")

        # 添加定时职位推荐任务
        application.job_queue.run_daily(
            self.daily_recommendation,
            time=datetime.now(ZoneInfo(self.timezone)).replace(
                hour=self.recommendation_hour,
                minute=0,
                second=0,
                microsecond=0
            ).time(),
            days=tuple(range(7)),
            name="daily_job_recommendation"
        )
        logger.info(f"Daily recommendation scheduled for {self.recommendation_hour}:00 {self.timezone}")

        # 启动后给所有允许的用户发个招呼
        for user_id in self.allowed_user_ids:
            try:
                await bot.send_message(
                    chat_id=user_id,
                    text="🚀 *职位推荐机器人已启动并运行中！*\n\n"
                         "你可以发送 \"推荐\" 来获取当前最匹配的职位。",
                    parse_mode="Markdown"
                )
                logger.info(f"Sent startup notification to {user_id}")
            except Exception as e:
                logger.error(f"Failed to send startup notification to {user_id}: {e}")

    def run(self):
        """运行Bot"""
        if not self.application:
            raise RuntimeError("Bot not initialized. Call initialize() first.")

        logger.info("Starting Job Recommendation Bot...")
        # run_polling 是阻塞式的，会自动调用 initialize() 和 start()
        self.application.run_polling(
            allowed_updates=Update.ALL_TYPES,
            drop_pending_updates=True
        )

    async def stop(self):
        """停止Bot"""
        if self.application:
            await self.application.updater.stop()
            await self.application.stop()
            await self.application.shutdown()
            logger.info("Bot stopped")

    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """处理用户消息"""
        message = update.message
        if not message or not message.text:
            return

        user_id = message.from_user.id
        if user_id not in self.allowed_user_ids:
            logger.info(f"Ignored unauthorized user: {message.from_user.username or user_id}")
            return

        text = message.text.lower()

        # 处理不同的命令
        if text in ["推荐", "求职", "职位", "jobs", "recommend"]:
            await self.send_job_recommendations(message.chat_id, context)
        elif text in ["帮助", "help", "?"]:
            await message.reply_text(
                "🤖 求职推荐Bot\n\n"
                "命令：\n"
                "• 推荐 - 获取今日职位推荐\n"
                "• 更新 - 手动更新推荐（会立即扫描新职位）\n"
                "• 帮助 - 显示此菜单\n\n"
                "💡 提示：每天早上7点会自动推送职位推荐"
            )
        elif text in ["更新", "update"]:
            await message.reply_text("⏳ 正在扫描新职位...")
            await self.send_job_recommendations(message.chat_id, context)
        else:
            await message.reply_text(
                "👋 输入 \"推荐\" 获取职位推荐，或 \"帮助\" 查看完整命令"
            )

    async def send_job_recommendations(self, chat_id: int, context: ContextTypes.DEFAULT_TYPE):
        """发送职位推荐"""
        try:
            logger.info(f"Generating job recommendations for chat {chat_id}")

            # 获取推荐
            data = self.recommender.get_daily_recommendations(top_n=5)
            message = format_telegram_message(data)

            # 分段发送（Telegram最大4096字符）
            max_length = 4096
            if len(message) <= max_length:
                await context.bot.send_message(
                    chat_id=chat_id,
                    text=message,
                    parse_mode="Markdown"
                )
            else:
                for i in range(0, len(message), max_length):
                    chunk = message[i:i + max_length]
                    await context.bot.send_message(
                        chat_id=chat_id,
                        text=chunk,
                        parse_mode="Markdown"
                    )
                    await asyncio.sleep(0.1)

            logger.info(f"Successfully sent recommendations to {chat_id}")

        except Exception as e:
            logger.error(f"Error sending recommendations: {e}", exc_info=True)
            try:
                await context.bot.send_message(
                    chat_id=chat_id,
                    text="❌ 抱歉，生成推荐时出错。请稍后重试。"
                )
            except:
                logger.error(f"Also failed to send error message to {chat_id}")

    async def daily_recommendation(self, context: ContextTypes.DEFAULT_TYPE):
        """每日定时推荐任务"""
        logger.info("Running daily job recommendation task")

        for user_id in self.allowed_user_ids:
            try:
                logger.info(f"Sending daily recommendation to user {user_id}")
                data = self.recommender.get_daily_recommendations(top_n=5)
                message = format_telegram_message(data)

                # 分段发送
                max_length = 4096
                if len(message) <= max_length:
                    await context.bot.send_message(
                        chat_id=user_id,
                        text=message,
                        parse_mode="Markdown"
                    )
                else:
                    for i in range(0, len(message), max_length):
                        chunk = message[i:i + max_length]
                        await context.bot.send_message(
                            chat_id=user_id,
                            text=chunk,
                            parse_mode="Markdown"
                        )
                        await asyncio.sleep(0.1)

            except TelegramError as e:
                logger.error(f"Telegram error sending to {user_id}: {e}")
            except Exception as e:
                logger.error(f"Error sending daily recommendation to {user_id}: {e}", exc_info=True)

        logger.info("Daily recommendation task completed")


if __name__ == "__main__":
    try:
        bot = JobRecommendationBot()
        bot.initialize()
        bot.run()
    except KeyboardInterrupt:
        logger.info("Bot interrupted by user")
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
    except KeyboardInterrupt:
        logger.info("Bot interrupted by user")
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
