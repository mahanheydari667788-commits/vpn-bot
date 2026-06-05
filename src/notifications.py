import logging
from telegram.ext import ContextTypes
from telegram.constants import ParseMode
from . import db

logger = logging.getLogger(__name__)


async def check_expiring_subscriptions(ctx: ContextTypes.DEFAULT_TYPE):
    """Runs daily. Notifies users whose subscription expires in ~2 days or on the day of expiry."""
    logger.info("Running expiry notification check...")
    with db.get_conn() as conn:
        cur = db.get_cursor(conn)
        cur.execute(
            """
            SELECT s.telegram_id, s.plan, s.expires_at,
                   EXTRACT(EPOCH FROM (s.expires_at - NOW())) / 86400 AS days_left
            FROM subscriptions s
            WHERE s.status = 'active'
              AND s.expires_at IS NOT NULL
              AND s.expires_at > NOW()
              AND (
                (s.expires_at - NOW()) BETWEEN INTERVAL '2 days' AND INTERVAL '2 days 1 hour'
                OR
                (s.expires_at - NOW()) BETWEEN INTERVAL '0 seconds' AND INTERVAL '1 hour'
              )
            """
        )
        rows = [dict(r) for r in cur.fetchall()]

    logger.info(f"Found {len(rows)} subscriptions needing expiry notification.")

    for row in rows:
        telegram_id = row["telegram_id"]
        plan = row["plan"].capitalize()
        expires_at = row["expires_at"]
        days_left = float(row["days_left"])

        if days_left < 0.1:
            msg = (
                f"⏰ *Your VPN subscription has expired!*\n\n"
                f"Plan: {plan}\n\n"
                "Renew now to keep your VPN access — use *Buy Access* in the menu."
            )
        else:
            days_str = "2 days" if days_left >= 1.5 else "tomorrow"
            exp_str = expires_at.strftime("%Y-%m-%d") if hasattr(expires_at, "strftime") else str(expires_at)[:10]
            msg = (
                f"⚠️ *Your VPN subscription expires {days_str}!*\n\n"
                f"Plan: {plan}\n"
                f"Expires: {exp_str}\n\n"
                "Renew before it expires to avoid losing access — use *Buy Access* in the menu."
            )

        try:
            await ctx.bot.send_message(
                chat_id=telegram_id,
                text=msg,
                parse_mode=ParseMode.MARKDOWN,
            )
            logger.info(f"Sent expiry notification to {telegram_id} (days_left={days_left:.1f})")
        except Exception as e:
            logger.error(f"Failed to notify {telegram_id}: {e}")
