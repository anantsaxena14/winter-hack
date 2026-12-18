"""Authorized administrative CLI to seed or reset the dedicated Firebase + DynamoDB hackathon demo account.

Usage:
  python scripts/seed_demo.py --mode aws --profile komal --region ap-southeast-2
  python scripts/seed_demo.py --mode aws --reset
  python scripts/seed_demo.py --mode local
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import string
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.repositories.dynamodb_repo import DynamoEventStore, InMemoryEventStore
from backend.services.demo_seed import DEMO_DEFAULT_EMAIL, DEMO_DEFAULT_UID, seed_demo_account
from backend.services.firebase_auth import FirebaseAuthService


def _generate_strong_password(length: int = 16) -> str:
    lower = string.ascii_lowercase
    upper = string.ascii_uppercase
    digits = string.digits
    symbols = "!@#$%^&*"
    chars = [
        secrets.choice(lower),
        secrets.choice(upper),
        secrets.choice(digits),
        secrets.choice(symbols),
    ] + [secrets.choice(lower + upper + digits + symbols) for _ in range(max(8, length) - 4)]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def _discover_firebase_secret_arn(secrets_client) -> str:
    env_arn = os.getenv("FIREBASE_SECRET_ARN", "").strip()
    if env_arn:
        return env_arn
    resp = secrets_client.list_secrets(MaxResults=50)
    for sec in resp.get("SecretList", []):
        if "firebase-admin" in str(sec.get("Name", "")):
            return str(sec["ARN"])
    raise RuntimeError(
        "Could not locate Firebase Admin secret in Secrets Manager. Pass --firebase-secret-arn or set FIREBASE_SECRET_ARN."
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed or reset the Shaadi Seating Solver hackathon demo account.")
    parser.add_argument("--mode", choices=["aws", "local"], default="aws")
    parser.add_argument("--profile", default="komal")
    parser.add_argument("--region", default="ap-southeast-2")
    parser.add_argument("--table", default="shaadi-seating-dev")
    parser.add_argument("--bucket", default="")
    parser.add_argument("--firebase-secret-arn", default="")
    parser.add_argument("--email", default=os.getenv("DEMO_ORGANIZER_EMAIL", DEMO_DEFAULT_EMAIL))
    parser.add_argument("--password", default=os.getenv("DEMO_ORGANIZER_PASSWORD", ""))
    parser.add_argument("--reset", action="store_true", help="Reset and re-seed the isolated demo event cleanly.")
    args = parser.parse_args()

    password = args.password.strip() or _generate_strong_password()

    if args.mode == "local":
        store = InMemoryEventStore()
        res = seed_demo_account(
            store,
            organizer_id=DEMO_DEFAULT_UID,
            organizer_email=args.email,
            reset=args.reset,
        )
        print(json.dumps({**res, "mode": "local"}, indent=2))
        return 0

    import boto3

    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    ddb = session.resource("dynamodb", region_name=args.region)
    s3 = session.client("s3", region_name=args.region)
    secrets_client = session.client("secretsmanager", region_name=args.region)

    secret_arn = args.firebase_secret_arn.strip() or _discover_firebase_secret_arn(secrets_client)
    fb = FirebaseAuthService(secret_arn=secret_arn, secrets_client=secrets_client)
    demo_fb_user = fb.upsert_demo_user(
        email=args.email,
        password=password,
        display_name="Hackathon Judge Demo",
        preferred_uid=DEMO_DEFAULT_UID,
    )

    bucket_name = args.bucket.strip() or f"shaadi-seating-artifacts-dev-{session.client('sts').get_caller_identity()['Account']}"
    store = DynamoEventStore(
        table_name=args.table,
        bucket_name=bucket_name,
        dynamodb_resource=ddb,
        s3_client=s3,
    )
    res = seed_demo_account(
        store,
        organizer_id=demo_fb_user.uid,
        organizer_email=demo_fb_user.email,
        reset=args.reset,
    )

    print("\n=== DEMO ACCOUNT READY (DO NOT COMMIT CREDENTIALS TO GIT) ===")
    print(f"Email:    {demo_fb_user.email}")
    print(f"Password: {password}")
    print(f"UID:      {demo_fb_user.uid}")
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
