import datetime


PLANS = {
    "monthly": {"label": "Monthly", "price": 5.00, "days": 30},
    "quarterly": {"label": "Quarterly", "price": 12.00, "days": 90},
    "annual": {"label": "Annual", "price": 40.00, "days": 365},
}

PAYMENT_DETAILS = (
    "💳 *Payment Details*\n\n"
    "Send payment to one of:\n"
    "• USDT (TRC20): `TYourWalletAddressHere`\n"
    "• BTC: `bc1YourBitcoinAddressHere`\n\n"
    "After payment, use /paid to submit your proof."
)


def fmt_subscription(sub: dict | None) -> str:
    if not sub:
        return "❌ No active subscription."
    expires = sub.get("expires_at")
    if expires:
        if isinstance(expires, str):
            expires = datetime.datetime.fromisoformat(expires)
        remaining = (expires - datetime.datetime.utcnow()).days
        exp_str = expires.strftime("%Y-%m-%d")
        return (
            f"✅ *Active* — {sub['plan'].capitalize()} plan\n"
            f"📅 Expires: {exp_str} ({remaining} days left)"
        )
    return f"✅ *Active* — {sub['plan'].capitalize()} plan (no expiry)"


def fmt_user_row(user: dict) -> str:
    uid = user["telegram_id"]
    name = user.get("full_name") or "—"
    uname = f"@{user['username']}" if user.get("username") else "no username"
    banned = " 🚫" if user.get("is_banned") else ""
    return f"• `{uid}` {name} ({uname}){banned}"
