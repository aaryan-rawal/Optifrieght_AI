"""Interactively exercise the production TextBee OTP service with one real SMS."""
from __future__ import annotations

import argparse
import asyncio
from getpass import getpass

from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.db import dispose_engine, get_sessionmaker
from app.services.otp_verification import (
    OTPInvalid,
    OTPNotConfigured,
    OTPRateLimited,
    OTPDeliveryFailure,
    configuration_problems,
    consume_challenge,
    normalize_phone_number,
    refresh_delivery_status,
    otp_configuration_ready,
    start_challenge,
)


async def run(phone: str) -> int:
    if settings.APP_ENV.strip().lower() in {"test", "testing", "mock", "demo"}:
        print("Refusing to send SMS while the application is in test or demo mode.")
        return 2
    if settings.effective_sms_provider != "textbee" or not settings.TEXTBEE_API_KEY.strip():
        print("Refusing to send SMS: configure TextBee as the active provider and set TEXTBEE_API_KEY.")
        return 2
    if not otp_configuration_ready():
        for problem in configuration_problems():
            print(f"Refusing to send SMS: {problem}")
        return 2

    try:
        normalized = normalize_phone_number(phone)
    except ValueError:
        print("Enter a valid phone number in international format.")
        return 2

    print("WARNING: this will send one real SMS through the configured TextBee Android device and SIM.")
    if input('Type "SEND" to continue: ').strip() != "SEND":
        print("Cancelled; no SMS was sent.")
        return 2

    try:
        async with get_sessionmaker()() as db:
            state = None
            challenge = await start_challenge(
                db,
                phone=normalized,
                purpose="manual_test",
                require_textbee=True,
            )
            print("TextBee accepted the message; checking its delivery state...")
            for _ in range(6):
                await asyncio.sleep(5)
                state = await refresh_delivery_status(db, challenge["challenge_id"])
                print(f"  delivery state: {state}")
                if state in {"sent", "delivered", "failed"}:
                    break
            if state == "failed":
                print("TextBee reports the send failed. Check the phone is online with an SMS-capable SIM.")
            code = getpass("Enter the six-digit code received by SMS: ").strip()
            await consume_challenge(
                db,
                challenge_id=challenge["challenge_id"],
                code=code,
                purpose="manual_test",
            )
            await db.commit()
        print("PASS: the production OTP service verified and consumed the code.")
        return 0
    except OTPNotConfigured as exc:
        print(f"FAILED: {exc}")
        return 1
    except OTPRateLimited as exc:
        print(f"FAILED: {exc}")
        return 1
    except OTPDeliveryFailure as exc:
        print(f"FAILED: {exc}")
        return 1
    except OTPInvalid as exc:
        print(f"FAILED: {exc}")
        return 1
    except SQLAlchemyError:
        print("FAILED: the local database operation did not complete.")
        return 1
    finally:
        await dispose_engine()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phone", nargs="?", help="mobile number in E.164 or Indian national format")
    args = parser.parse_args()
    phone = args.phone or input("Phone number to verify: ").strip()
    return asyncio.run(run(phone))


if __name__ == "__main__":
    raise SystemExit(main())
