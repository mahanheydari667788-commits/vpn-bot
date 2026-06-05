from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup


def main_menu_kb(is_admin: bool = False) -> ReplyKeyboardMarkup:
    rows = [
        ["📦 My Subscription", "🔑 My VPN Config"],
        ["💳 Buy Access", "📊 Usage & Status"],
        ["ℹ️ Help"],
    ]
    if is_admin:
        rows.append(["🛠 Admin Panel"])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def buy_menu_kb(trial_available: bool) -> InlineKeyboardMarkup:
    rows = []
    if trial_available:
        rows.append([InlineKeyboardButton("🎁 Free 3-Day Trial", callback_data="trial_start")])
    rows += [
        [InlineKeyboardButton("📅 Monthly — $5/mo", callback_data="plan_monthly")],
        [InlineKeyboardButton("📆 Quarterly — $12/3mo", callback_data="plan_quarterly")],
        [InlineKeyboardButton("🗓 Annual — $40/yr", callback_data="plan_annual")],
    ]
    return InlineKeyboardMarkup(rows)


def plans_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("📅 Monthly — $5/mo", callback_data="plan_monthly")],
            [InlineKeyboardButton("📆 Quarterly — $12/3mo", callback_data="plan_quarterly")],
            [InlineKeyboardButton("🗓 Annual — $40/yr", callback_data="plan_annual")],
        ]
    )


def confirm_payment_kb(payment_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ Confirm", callback_data=f"confirm_{payment_id}"),
                InlineKeyboardButton("❌ Reject", callback_data=f"reject_{payment_id}"),
            ]
        ]
    )


def admin_panel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("👥 List Users", callback_data="admin_users")],
            [InlineKeyboardButton("💰 Pending Payments", callback_data="admin_payments")],
            [InlineKeyboardButton("📈 Stats", callback_data="admin_stats")],
            [InlineKeyboardButton("🔧 Send Config to User", callback_data="admin_send_config")],
            [InlineKeyboardButton("🚫 Ban User", callback_data="admin_ban")],
            [InlineKeyboardButton("✅ Unban User", callback_data="admin_unban")],
        ]
    )
