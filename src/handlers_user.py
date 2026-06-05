import os
import logging
from telegram import Update, Document
from telegram.ext import ContextTypes
from telegram.constants import ParseMode

from . import db, keyboards, utils

logger = logging.getLogger(__name__)
ADMIN_ID = int(os.environ["ADMIN_TELEGRAM_ID"])


async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    db.register_user(user.id, user.username, user.full_name)
    if db.is_banned(user.id):
        await update.message.reply_text("🚫 You are banned from using this bot.")
        return
    is_admin = user.id == ADMIN_ID
    await update.message.reply_text(
        f"👋 Welcome, {user.first_name}!\n\n"
        "This bot gives you access to our VPN service.\n"
        "Use the menu below to manage your subscription and download your VPN config.",
        reply_markup=keyboards.main_menu_kb(is_admin),
    )


async def cmd_help(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "ℹ️ *VPN Bot Help*\n\n"
        "📦 *My Subscription* — check your current plan & expiry\n"
        "🔑 *My VPN Config* — download your VPN configuration file\n"
        "💳 *Buy Access* — choose a plan and pay\n"
        "📊 *Usage & Status* — see your account status\n\n"
        "After purchasing, send your payment proof with /paid\n"
        "For support, contact the admin.",
        parse_mode=ParseMode.MARKDOWN,
    )


async def my_subscription(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if db.is_banned(user.id):
        await update.message.reply_text("🚫 You are banned.")
        return
    sub = db.get_active_subscription(user.id)
    await update.message.reply_text(
        f"📦 *Your Subscription*\n\n{utils.fmt_subscription(sub)}",
        parse_mode=ParseMode.MARKDOWN,
    )


async def my_config(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if db.is_banned(user.id):
        await update.message.reply_text("🚫 You are banned.")
        return
    sub = db.get_active_subscription(user.id)
    if not sub:
        await update.message.reply_text(
            "❌ You don't have an active subscription.\n\nUse *Buy Access* to get started.",
            parse_mode=ParseMode.MARKDOWN,
        )
        return
    config = db.get_user_config(user.id)
    if not config:
        await update.message.reply_text(
            "⏳ Your VPN config hasn't been assigned yet.\n"
            "The admin will send it to you shortly after payment confirmation."
        )
        return
    config_bytes = config["config_data"].encode()
    filename = config["config_name"]
    await update.message.reply_document(
        document=config_bytes,
        filename=filename,
        caption="🔑 Your VPN configuration file.\nImport it into your VPN client.",
    )


async def buy_access(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if db.is_banned(user.id):
        await update.message.reply_text("🚫 You are banned.")
        return
    db_user = db.get_user(user.id)
    trial_available = not db_user.get("trial_used") and not db.get_active_subscription(user.id)
    msg = "💳 *Choose a Plan*\n\nSelect the subscription that works best for you:"
    if trial_available:
        msg = "💳 *Choose a Plan*\n\n🎁 You're eligible for a *free 3-day trial* — no payment needed!\n\nOr pick a paid plan below:"
    await update.message.reply_text(
        msg,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=keyboards.buy_menu_kb(trial_available),
    )


async def cmd_trial(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if db.is_banned(user.id):
        await update.message.reply_text("🚫 You are banned.")
        return
    db_user = db.get_user(user.id)
    if not db_user:
        await update.message.reply_text("Please /start the bot first.")
        return
    if db_user.get("trial_used"):
        await update.message.reply_text(
            "⚠️ You have already used your free trial.\n\nUse *Buy Access* to get a paid plan.",
            parse_mode=ParseMode.MARKDOWN,
        )
        return
    if db.get_active_subscription(user.id):
        await update.message.reply_text(
            "✅ You already have an active subscription! No trial needed.",
        )
        return
    sub = db.activate_trial(user.id)
    import datetime
    expires = sub["expires_at"]
    if isinstance(expires, str):
        expires = datetime.datetime.fromisoformat(expires)
    await update.message.reply_text(
        f"🎉 *Your 3-day free trial is now active!*\n\n"
        f"📅 Expires: {expires.strftime('%Y-%m-%d at %H:%M UTC')}\n\n"
        "The admin will assign your VPN config shortly. "
        "You can check it anytime with *My VPN Config*.",
        parse_mode=ParseMode.MARKDOWN,
    )
    try:
        from telegram.constants import ParseMode as PM
        await ctx.bot.send_message(
            int(os.environ["ADMIN_TELEGRAM_ID"]),
            f"🎁 *New Trial Activated*\n\n"
            f"👤 {db_user['full_name']} (@{db_user.get('username', '—')})\n"
            f"🆔 `{user.id}`\n"
            f"📅 Trial expires: {expires.strftime('%Y-%m-%d')}",
            parse_mode=PM.MARKDOWN,
        )
    except Exception as e:
        logger.error(f"Could not notify admin of trial: {e}")


async def trial_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user = query.from_user
    db_user = db.get_user(user.id)
    if not db_user or db_user.get("trial_used"):
        await query.edit_message_text("⚠️ You have already used your free trial.")
        return
    if db.get_active_subscription(user.id):
        await query.edit_message_text("✅ You already have an active subscription.")
        return
    sub = db.activate_trial(user.id)
    import datetime
    expires = sub["expires_at"]
    if isinstance(expires, str):
        expires = datetime.datetime.fromisoformat(expires)
    await query.edit_message_text(
        f"🎉 *Your 3-day free trial is now active!*\n\n"
        f"📅 Expires: {expires.strftime('%Y-%m-%d at %H:%M UTC')}\n\n"
        "The admin will assign your VPN config shortly. "
        "Use *My VPN Config* to download it once assigned.",
        parse_mode=ParseMode.MARKDOWN,
    )
    try:
        await ctx.bot.send_message(
            int(os.environ["ADMIN_TELEGRAM_ID"]),
            f"🎁 *New Trial Activated*\n\n"
            f"👤 {db_user['full_name']} (@{db_user.get('username', '—')})\n"
            f"🆔 `{user.id}`\n"
            f"📅 Trial expires: {expires.strftime('%Y-%m-%d')}",
            parse_mode=ParseMode.MARKDOWN,
        )
    except Exception as e:
        logger.error(f"Could not notify admin of trial: {e}")


async def usage_status(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if db.is_banned(user.id):
        await update.message.reply_text("🚫 You are banned.")
        return
    db_user = db.get_user(user.id)
    sub = db.get_active_subscription(user.id)
    config = db.get_user_config(user.id)
    lines = [
        "📊 *Your Account Status*\n",
        f"👤 Name: {db_user['full_name']}",
        f"🔖 Username: @{db_user['username']}" if db_user.get("username") else "🔖 Username: —",
        f"🆔 Telegram ID: `{user.id}`",
        "",
        utils.fmt_subscription(sub),
        "",
        f"🔑 Config: {'✅ Assigned' if config else '⏳ Not assigned yet'}",
    ]
    await update.message.reply_text(
        "\n".join(lines),
        parse_mode=ParseMode.MARKDOWN,
    )


async def plan_selected(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    plan_key = query.data.replace("plan_", "")
    plan = utils.PLANS.get(plan_key)
    if not plan:
        await query.edit_message_text("❌ Unknown plan.")
        return
    user = query.from_user
    payment = db.create_payment(user.id, plan_key, plan["price"])
    ctx.user_data["pending_payment_id"] = payment["id"]
    ctx.user_data["pending_plan"] = plan_key
    await query.edit_message_text(
        f"✅ *{plan['label']} Plan Selected* — ${plan['price']:.2f}\n\n"
        f"{utils.PAYMENT_DETAILS}\n\n"
        f"Your payment ID: `{payment['id']}`\n"
        "Once paid, send /paid with a screenshot or transaction hash.",
        parse_mode=ParseMode.MARKDOWN,
    )


async def cmd_paid(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if db.is_banned(user.id):
        await update.message.reply_text("🚫 You are banned.")
        return
    payment_id = ctx.user_data.get("pending_payment_id")
    if not payment_id:
        await update.message.reply_text(
            "ℹ️ Please use *Buy Access* first to select a plan, then send /paid.",
            parse_mode=ParseMode.MARKDOWN,
        )
        return
    ctx.user_data["awaiting_proof"] = True
    await update.message.reply_text(
        "📸 Please send a screenshot or the transaction hash/ID as proof of payment."
    )


async def handle_proof(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not ctx.user_data.get("awaiting_proof"):
        return
    payment_id = ctx.user_data.get("pending_payment_id")
    if not payment_id:
        return

    proof_text = None
    if update.message.photo:
        proof_text = f"[photo] file_id={update.message.photo[-1].file_id}"
    elif update.message.document:
        proof_text = f"[document] file_id={update.message.document.file_id}"
    elif update.message.text:
        proof_text = update.message.text

    if not proof_text:
        await update.message.reply_text("Please send a photo, document, or transaction hash.")
        return

    db.add_payment_proof(payment_id, proof_text)
    ctx.user_data["awaiting_proof"] = False

    payment = db.get_payment(payment_id)
    plan_key = payment["plan"] if payment else ctx.user_data.get("pending_plan", "monthly")
    plan = utils.PLANS.get(plan_key, {})
    db_user = db.get_user(user.id)

    admin_text = (
        f"💰 *New Payment Proof*\n\n"
        f"👤 {db_user['full_name']} (@{db_user.get('username', '—')})\n"
        f"🆔 `{user.id}`\n"
        f"📋 Plan: {plan.get('label', plan_key)} — ${plan.get('price', '?'):.2f}\n"
        f"🔖 Payment ID: `{payment_id}`\n"
        f"📎 Proof: {proof_text}"
    )
    try:
        await ctx.bot.send_message(
            ADMIN_ID,
            admin_text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=keyboards.confirm_payment_kb(payment_id),
        )
        if update.message.photo:
            await ctx.bot.send_photo(ADMIN_ID, update.message.photo[-1].file_id)
    except Exception as e:
        logger.error(f"Failed to notify admin: {e}")

    await update.message.reply_text(
        "✅ Payment proof submitted! The admin will review and confirm your subscription shortly."
    )
