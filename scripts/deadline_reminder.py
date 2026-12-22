"""Legacy deadline reminder sender.

Disabled intentionally: the old implementation sent multiple users' personal
LMS data to one global TELEGRAM_CHAT_ID. Re-enable only after per-user Telegram
identity mapping and delivery are implemented and tested.
"""

def main() -> None:
    print("⏸️ Deadline reminders are paused until per-user Telegram delivery is available.")


if __name__ == "__main__":
    main()
