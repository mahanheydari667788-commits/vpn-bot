import os
import psycopg2
from psycopg2.extras import RealDictCursor
from contextlib import contextmanager

DATABASE_URL = os.environ["DATABASE_URL"]


@contextmanager
def get_conn():
    conn = psycopg2.connect(DATABASE_URL)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_cursor(conn):
    return conn.cursor(cursor_factory=RealDictCursor)


def register_user(telegram_id: int, username: str | None, full_name: str) -> dict:
    with get_conn() as conn:
        cur = get_cursor(conn)
        cur.execute(
            """
            INSERT INTO users (telegram_id, username, full_name)
            VALUES (%s, %s, %s)
            ON CONFLICT (telegram_id) DO UPDATE
              SET username = EXCLUDED.username,
                  full_name = EXCLUDED.full_name
            RETURNING *
            """,
            (telegram_id, username, full_name),
        )
        return dict(cur.fetchone())


def get_user(telegram_id: int) -> dict | None:
    with get_conn() as conn:
        cur = get_cursor(conn)
        cur.execute("SELECT * FROM users WHERE telegram_id = %s", (telegram_id,))
        row = cur.fetchone()
        return dict(row) if row else None


def is_banned(telegram_id: int) -> bool:
    user = get_user(telegram_id)
    return bool(user and user["is_banned"])


def ban_user(telegram_id: int) -> bool:
    with get_conn() as conn:
        cur = get_cursor(conn)
        cur.execute(
            "UPDATE users SET is_banned = TRUE WHERE telegram_id = %s RETURNING telegram_id",
            (telegram_id,),
        )
        return cur.fetchone() is not None


def unban_user(telegram_id: int) -> bool:
    with get_conn() as conn:
        cur = get_cursor(conn)
        cur.execute(
            "UPDATE users SET is_banned = FALSE WHERE telegram_id = %s RETURNING telegram_id",
            (telegram_id,),
        )
        return cur.fetchone() is not None


def list_users(limit: int = 50) -> list[dict]:
    with get_conn() as conn:
        cur = get_cursor(conn)
        cur.execute(
            "SELECT * FROM users ORDER BY joined_at DESC LIMIT %s", (limit,)
        )
        return [dict(r) for r in cur.fetchall()]


def get_active_subscription(telegram_id: int) -> dict | None:
    with get_conn() as conn:
        cur = get_cursor(conn)
        cur.execute(
            """
            SELECT * FROM subscriptions
            WHERE telegram_id = %s
              AND status = 'active'
              AND (expires_at IS NULL OR expires_at > NOW())
            ORDER BY expires_at DESC NULLS LAST
            LIMIT 1
            """,
            (telegram_id,),
        )
        row = cur.fetchone()
        return dict(row) if row else None


def create_payment(telegram_id: int, plan: str, amount: float) -> dict:
    with get_conn() as conn:
        cur = get_cursor(conn)
        cur.execute(
            """
            INSERT INTO payments (telegram_id, plan, amount, status)
            VALUES (%s, %s, %s, 'pending')
            RETURNING *
            """,
            (telegram_id, plan, amount),
        )
        return dict(cur.fetchone())


def add_payment_proof(payment_id: int, proof: str) -> dict | None:
    with get_conn() as conn:
        cur = get_cursor(conn)
        cur.execute(
            "UPDATE payments SET payment_proof = %s WHERE id = %s RETURNING *",
            (proof, payment_id),
        )
        row = cur.fetchone()
        return dict(row) if row else None


def list_pending_payments() -> list[dict]:
    with get_conn() as conn:
        cur = get_cursor(conn)
        cur.execute(
            """
            SELECT p.*, u.username, u.full_name
            FROM payments p
            JOIN users u ON u.telegram_id = p.telegram_id
            WHERE p.status = 'pending'
            ORDER BY p.created_at ASC
            """
        )
        return [dict(r) for r in cur.fetchall()]


def get_payment(payment_id: int) -> dict | None:
    with get_conn() as conn:
        cur = get_cursor(conn)
        cur.execute("SELECT * FROM payments WHERE id = %s", (payment_id,))
        row = cur.fetchone()
        return dict(row) if row else None


def confirm_payment(payment_id: int, plan: str, telegram_id: int) -> dict:
    import datetime

    durations = {"monthly": 30, "quarterly": 90, "annual": 365}
    days = durations.get(plan, 30)
    now = datetime.datetime.utcnow()
    expires = now + datetime.timedelta(days=days)

    with get_conn() as conn:
        cur = get_cursor(conn)
        cur.execute(
            "UPDATE payments SET status = 'confirmed', confirmed_at = NOW() WHERE id = %s",
            (payment_id,),
        )
        cur.execute(
            """
            INSERT INTO subscriptions (telegram_id, plan, status, started_at, expires_at)
            VALUES (%s, %s, 'active', %s, %s)
            RETURNING *
            """,
            (telegram_id, plan, now, expires),
        )
        return dict(cur.fetchone())


def reject_payment(payment_id: int) -> None:
    with get_conn() as conn:
        cur = get_cursor(conn)
        cur.execute(
            "UPDATE payments SET status = 'rejected' WHERE id = %s", (payment_id,)
        )


def assign_config(telegram_id: int, config_name: str, config_data: str) -> dict:
    with get_conn() as conn:
        cur = get_cursor(conn)
        cur.execute(
            "UPDATE vpn_configs SET is_active = FALSE WHERE telegram_id = %s",
            (telegram_id,),
        )
        cur.execute(
            """
            INSERT INTO vpn_configs (telegram_id, config_name, config_data)
            VALUES (%s, %s, %s)
            RETURNING *
            """,
            (telegram_id, config_name, config_data),
        )
        return dict(cur.fetchone())


def get_user_config(telegram_id: int) -> dict | None:
    with get_conn() as conn:
        cur = get_cursor(conn)
        cur.execute(
            "SELECT * FROM vpn_configs WHERE telegram_id = %s AND is_active = TRUE ORDER BY assigned_at DESC LIMIT 1",
            (telegram_id,),
        )
        row = cur.fetchone()
        return dict(row) if row else None


def activate_trial(telegram_id: int) -> dict:
    import datetime

    now = datetime.datetime.utcnow()
    expires = now + datetime.timedelta(days=3)
    with get_conn() as conn:
        cur = get_cursor(conn)
        cur.execute(
            "UPDATE users SET trial_used = TRUE, trial_started_at = %s WHERE telegram_id = %s",
            (now, telegram_id),
        )
        cur.execute(
            """
            INSERT INTO subscriptions (telegram_id, plan, status, started_at, expires_at)
            VALUES (%s, 'trial', 'active', %s, %s)
            RETURNING *
            """,
            (telegram_id, now, expires),
        )
        return dict(cur.fetchone())


def get_stats() -> dict:
    with get_conn() as conn:
        cur = get_cursor(conn)
        cur.execute("SELECT COUNT(*) AS total FROM users")
        total = cur.fetchone()["total"]
        cur.execute("SELECT COUNT(*) AS banned FROM users WHERE is_banned = TRUE")
        banned = cur.fetchone()["banned"]
        cur.execute(
            "SELECT COUNT(*) AS active FROM subscriptions WHERE status = 'active' AND (expires_at IS NULL OR expires_at > NOW())"
        )
        active_subs = cur.fetchone()["active"]
        cur.execute("SELECT COUNT(*) AS pending FROM payments WHERE status = 'pending'")
        pending = cur.fetchone()["pending"]
        return {
            "total_users": total,
            "banned_users": banned,
            "active_subscriptions": active_subs,
            "pending_payments": pending,
        }
