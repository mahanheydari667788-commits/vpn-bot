import os
import logging
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
    ContextTypes,
)

from .handlers_user import (
    cmd_start,
    cmd_help,
    my_subscription,
    my_config,
    buy_access,
    usage_status,
    plan_selected,
    cmd_paid,
    handle_proof,
    cmd_trial,
    trial_callback,
)
from .handlers_admin import (
    admin_panel,
    admin_callback,
    confirm_payment_callback,
    admin_text_handler,
    admin_doc_handler,
)
from .notifications import check_expiring_subscriptions

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

ADMIN_ID = int(os.environ["ADMIN_TELEGRAM_ID"])


async def text_router(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = update.message.text if update.message else ""

    if update.effective_user.id == ADMIN_ID:
        handled = await admin_text_handler(update, ctx)
        if handled:
            return

    if text == "📦 My Subscription":
        await my_subscription(update, ctx)
    elif text == "🔑 My VPN Config":
        await my_config(update, ctx)
    elif text == "💳 Buy Access":
        await buy_access(update, ctx)
    elif text == "📊 Usage & Status":
        await usage_status(update, ctx)
    elif text == "ℹ️ Help":
        await cmd_help(update, ctx)
    elif text == "🛠 Admin Panel":
        await admin_panel(update, ctx)
    else:
        if ctx.user_data.get("awaiting_proof"):
            await handle_proof(update, ctx)


async def doc_router(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id == ADMIN_ID:
        handled = await admin_doc_handler(update, ctx)
        if handled:
            return
    if ctx.user_data.get("awaiting_proof"):
        await handle_proof(update, ctx)


async def photo_router(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if ctx.user_data.get("awaiting_proof"):
        await handle_proof(update, ctx)


async def callback_router(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    data = update.callback_query.data
    if data == "trial_start":
        await trial_callback(update, ctx)
    elif data.startswith("plan_"):
        await plan_selected(update, ctx)
    elif data.startswith("confirm_") or data.startswith("reject_"):
        await confirm_payment_callback(update, ctx)
    elif data.startswith("admin_"):
        await admin_callback(update, ctx)


def build_app() -> Application:
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    app = Application.builder().token(token).build()

    job_queue = app.job_queue
    if job_queue:
        import datetime
        job_queue.run_daily(
            check_expiring_subscriptions,
            time=datetime.time(hour=9, minute=0, tzinfo=datetime.timezone.utc),
            name="expiry_check",
        )
        logger.info("Scheduled daily expiry notification check at 09:00 UTC")

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("paid", cmd_paid))
    app.add_handler(CommandHandler("trial", cmd_trial))

    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))
    app.add_handler(MessageHandler(filters.Document.ALL, doc_router))
    app.add_handler(MessageHandler(filters.PHOTO, photo_router))
    app.add_handler(CallbackQueryHandler(callback_router))

    return app
