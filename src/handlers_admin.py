import os
import logging
from telegram import Update
from telegram.ext import ContextTypes
from telegram.constants import ParseMode

from . import db, keyboards, utils

logger = logging.getLogger(__name__)
ADMIN_ID = int(os.environ["ADMIN_TELEGRAM_ID"])


def admin_only(func):
    async def wrapper(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        user = update.effective_user or (update.callback_query and update.callback_query.from_user)
        if not user or user.id != ADMIN_ID:
            if update.message:
                await update.message.reply_text("🚫 Admin only.")
            elif update.callback_query:
                await update.callback_query.answer("Admin only.", show_alert=True)
            return
        return await func(update, ctx)
    return wrapper


@admin_only
async def admin_panel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🛠 *Admin Panel*\n\nChoose an action:",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=keyboards.admin_panel_kb(),
    )


@admin_only
async def admin_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "admin_stats":
        stats = db.get_stats()
        await query.edit_message_text(
            f"📈 *Bot Statistics*\n\n"
            f"👥 Total users: {stats['total_users']}\n"
            f"🚫 Banned users: {stats['banned_users']}\n"
            f"✅ Active subscriptions: {stats['active_subscriptions']}\n"
            f"💰 Pending payments: {stats['pending_payments']}",
            parse_mode=ParseMode.MARKDOWN,
        )

    elif data == "admin_users":
        users = db.list_users(50)
        if not users:
            await query.edit_message_text("No users yet.")
            return
        lines = ["👥 *Users (last 50)*\n"]
        for u in users:
            lines.append(utils.fmt_user_row(u))
        await query.edit_message_text(
            "\n".join(lines),
            parse_mode=ParseMode.MARKDOWN,
        )

    elif data == "admin_payments":
        payments = db.list_pending_payments()
        if not payments:
            await query.edit_message_text("✅ No pending payments.")
            return
        for p in payments:
            name = p.get("full_name") or "—"
            uname = f"@{p['username']}" if p.get("username") else "no username"
            plan = utils.PLANS.get(p["plan"], {})
            text = (
                f"💰 *Pending Payment #{p['id']}*\n"
                f"👤 {name} ({uname})\n"
                f"🆔 `{p['telegram_id']}`\n"
                f"📋 {plan.get('label', p['plan'])} — ${p['amount']:.2f}\n"
                f"📎 Proof: {p.get('payment_proof') or '—'}"
            )
            await ctx.bot.send_message(
                ADMIN_ID,
                text,
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=keyboards.confirm_payment_kb(p["id"]),
            )
        await query.edit_message_text(f"Sent {len(payments)} pending payment(s) above.")

    elif data == "admin_send_config":
        ctx.user_data["admin_action"] = "send_config_uid"
        await query.edit_message_text(
            "🔧 *Send Config to User*\n\n"
            "Reply with the user's Telegram ID:",
            parse_mode=ParseMode.MARKDOWN,
        )

    elif data == "admin_ban":
        ctx.user_data["admin_action"] = "ban_uid"
        await query.edit_message_text("🚫 Enter the Telegram ID to ban:")

    elif data == "admin_unban":
        ctx.user_data["admin_action"] = "unban_uid"
        await query.edit_message_text("✅ Enter the Telegram ID to unban:")


@admin_only
async def confirm_payment_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data.startswith("confirm_"):
        payment_id = int(data.split("_")[1])
        payment = db.get_payment(payment_id)
        if not payment:
            await query.edit_message_text("❌ Payment not found.")
            return
        if payment["status"] != "pending":
            await query.edit_message_text(f"⚠️ Payment already {payment['status']}.")
            return
        sub = db.confirm_payment(payment_id, payment["plan"], payment["telegram_id"])
        plan = utils.PLANS.get(payment["plan"], {})
        await query.edit_message_text(
            f"✅ Payment #{payment_id} confirmed!\n"
            f"Subscription active until: {sub['expires_at'].strftime('%Y-%m-%d') if sub.get('expires_at') else 'unlimited'}",
        )
        try:
            await ctx.bot.send_message(
                payment["telegram_id"],
                f"🎉 *Your payment has been confirmed!*\n\n"
                f"✅ {plan.get('label', payment['plan'])} plan is now active.\n"
                f"Use *My VPN Config* to download your configuration file.",
                parse_mode=ParseMode.MARKDOWN,
            )
        except Exception as e:
            logger.error(f"Could not notify user {payment['telegram_id']}: {e}")

    elif data.startswith("reject_"):
        payment_id = int(data.split("_")[1])
        payment = db.get_payment(payment_id)
        if not payment:
            await query.edit_message_text("❌ Payment not found.")
            return
        db.reject_payment(payment_id)
        await query.edit_message_text(f"❌ Payment #{payment_id} rejected.")
        try:
            await ctx.bot.send_message(
                payment["telegram_id"],
                "❌ Your payment proof was rejected. Please contact the admin for assistance.",
            )
        except Exception as e:
            logger.error(f"Could not notify user {payment['telegram_id']}: {e}")


@admin_only
async def admin_text_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    action = ctx.user_data.get("admin_action")
    if not action:
        return False

    text = update.message.text.strip()

    if action == "ban_uid":
        try:
            uid = int(text)
        except ValueError:
            await update.message.reply_text("❌ Invalid ID. Send a numeric Telegram ID.")
            return True
        ok = db.ban_user(uid)
        ctx.user_data.pop("admin_action", None)
        if ok:
            await update.message.reply_text(f"🚫 User `{uid}` banned.", parse_mode=ParseMode.MARKDOWN)
            try:
                await ctx.bot.send_message(uid, "🚫 You have been banned from this bot.")
            except Exception:
                pass
        else:
            await update.message.reply_text("❌ User not found.")
        return True

    elif action == "unban_uid":
        try:
            uid = int(text)
        except ValueError:
            await update.message.reply_text("❌ Invalid ID.")
            return True
        ok = db.unban_user(uid)
        ctx.user_data.pop("admin_action", None)
        if ok:
            await update.message.reply_text(f"✅ User `{uid}` unbanned.", parse_mode=ParseMode.MARKDOWN)
            try:
                await ctx.bot.send_message(uid, "✅ You have been unbanned. You can use the bot again.")
            except Exception:
                pass
        else:
            await update.message.reply_text("❌ User not found.")
        return True

    elif action == "send_config_uid":
        try:
            uid = int(text)
        except ValueError:
            await update.message.reply_text("❌ Invalid ID.")
            return True
        ctx.user_data["admin_action"] = "send_config_file"
        ctx.user_data["config_target_uid"] = uid
        await update.message.reply_text(
            f"📎 Now send the VPN config file for user `{uid}`.",
            parse_mode=ParseMode.MARKDOWN,
        )
        return True

    return False


@admin_only
async def admin_doc_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    action = ctx.user_data.get("admin_action")
    if action != "send_config_file":
        return False
    uid = ctx.user_data.get("config_target_uid")
    if not uid:
        return False

    doc: Document = update.message.document
    if not doc:
        await update.message.reply_text("Please send a file document.")
        return True

    file = await ctx.bot.get_file(doc.file_id)
    config_bytes = await file.download_as_bytearray()
    config_text = config_bytes.decode("utf-8", errors="replace")
    config_name = doc.file_name or f"vpn_{uid}.conf"

    db.assign_config(uid, config_name, config_text)
    ctx.user_data.pop("admin_action", None)
    ctx.user_data.pop("config_target_uid", None)

    await update.message.reply_text(f"✅ Config *{config_name}* assigned to user `{uid}`.", parse_mode=ParseMode.MARKDOWN)
    try:
        await ctx.bot.send_document(
            uid,
            document=config_bytes,
            filename=config_name,
            caption="🔑 Your VPN configuration file is ready!\nImport it into your VPN client.",
        )
    except Exception as e:
        logger.error(f"Could not send config to user {uid}: {e}")
        await update.message.reply_text(f"⚠️ Config saved but could not deliver to user: {e}")

    return True
