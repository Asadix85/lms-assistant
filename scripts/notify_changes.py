"""Legacy change notifier.

Disabled intentionally: the old implementation sent multiple users' personal
LMS data to one global TELEGRAM_CHAT_ID. Re-enable only after per-user Telegram
identity mapping, preferences and idempotent delivery are implemented.
"""

def main() -> None:
    print("⏸️ Change notifications are paused until per-user Telegram delivery is available.")


if __name__ == "__main__":
    main()
