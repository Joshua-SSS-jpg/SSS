"""
Call-screening receptionist using Twilio.

FLOW:
1. Every call to your Twilio number hits /voice first.
2. If the caller's number is in the allow-list -> connect straight to your
   phone, no screening, no greeting.
3. If not -> play your greeting (a recording of your own voice if you've
   uploaded one, otherwise an AI voice reading GREETING_TEXT below), ask
   them to press 1 (work) or 2 (personal), then connect the call either way.
4. If they don't press anything (many robocallers won't), the call ends
   without ever reaching your phone.

ADDING NUMBERS BY TEXT:
Text your OWN Twilio number "ADD 0412345678" (any Australian format works)
from your real phone, and it's added to the allow-list instantly - no
redeploy needed. Text "REMOVE 0412345678" to take a number off the list.
Only texts from YOUR_PHONE_NUMBER are accepted, so no one else can add
themselves.

SETUP:
1. pip install -r requirements.txt
2. Set the environment variables listed in .env.example
3. (Optional) Record a short greeting as an audio file, host it somewhere
   with a public URL (e.g. upload to your hosting provider or a free file
   host), and set GREETING_AUDIO_URL to that link. If left blank, an AI
   voice reads GREETING_TEXT instead.
4. Deploy this somewhere ALWAYS-ON (a free/sleeping tier risks 10-30s of
   dead air on the first call after idle time - use a paid always-on tier).
5. In your Twilio console:
   - Set your number's "A call comes in" webhook to https://YOUR-URL/voice
   - Set your number's "A message comes in" webhook to https://YOUR-URL/sms
6. Forward your real mobile number to your Twilio number UNCONDITIONALLY
   (all calls, not just missed) via your telco.

PERSISTENCE NOTE:
The allow-list is stored in allowlist.json on disk. Some hosting providers
(e.g. Railway/Render free tiers) wipe the filesystem on every redeploy or
restart - check your provider's docs for a "persistent volume" or "disk"
option and mount it at this app's folder so your allow-list survives.
"""

import os
import re
import json
from pathlib import Path
from flask import Flask, request, Response
from twilio.twiml.voice_response import VoiceResponse, Gather
from twilio.twiml.messaging_response import MessagingResponse

app = Flask(__name__)

# Your real mobile number, in E.164 format, e.g. "+61412345678"
YOUR_PHONE_NUMBER = os.environ.get("YOUR_PHONE_NUMBER")

# The Twilio number itself (used as caller ID when we dial you), e.g. "+61212345678"
TWILIO_NUMBER = os.environ.get("TWILIO_NUMBER")

# What the AI voice says if you haven't uploaded a recording of yourself.
GREETING_TEXT = os.environ.get(
    "GREETING_TEXT",
    "Thanks for calling. If this is about work, press 1. "
    "If this is a personal call, press 2.",
)

# Public URL to an audio file (mp3/wav) of you saying the greeting.
# Leave blank to use the AI voice reading GREETING_TEXT instead.
GREETING_AUDIO_URL = os.environ.get("GREETING_AUDIO_URL", "")

ALLOWLIST_FILE = Path(__file__).parent / "allowlist.json"


def load_allowlist() -> set:
    if ALLOWLIST_FILE.exists():
        with open(ALLOWLIST_FILE) as f:
            return set(json.load(f))
    # Fall back to an env var for first-time setup.
    return set(
        n.strip() for n in os.environ.get("ALLOWLIST", "").split(",") if n.strip()
    )


def save_allowlist(numbers: set) -> None:
    with open(ALLOWLIST_FILE, "w") as f:
        json.dump(sorted(numbers), f)


def normalise_au_number(raw: str) -> str:
    """Turn '0412 345 678' or '0412345678' into '+61412345678'."""
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("0"):
        digits = "61" + digits[1:]
    elif digits.startswith("61"):
        pass
    return "+" + digits


def is_allowed(caller_number: str) -> bool:
    return caller_number in load_allowlist()


@app.route("/voice", methods=["POST"])
def voice():
    caller = request.form.get("From", "")
    response = VoiceResponse()

    if is_allowed(caller):
        # Known number: connect straight through, no greeting, no screening.
        # Pass through the real caller's number so it shows on your phone.
        # NOTE: some carriers reject unverified caller IDs and may override
        # this back to the Twilio number, or flag the call as suspicious.
        response.dial(YOUR_PHONE_NUMBER, caller_id=caller)
        return Response(str(response), mimetype="text/xml")

    # Unknown number: screen with a short menu.
    gather = Gather(
        num_digits=1,
        action="/gather",
        method="POST",
        timeout=6,  # seconds to wait for a keypress
    )
    if GREETING_AUDIO_URL:
        gather.play(GREETING_AUDIO_URL)
    else:
        gather.say(GREETING_TEXT, voice="Polly.Olivia")
    response.append(gather)

    # If they don't press anything, end the call without ringing you.
    response.say("Sorry, I didn't get a response. Goodbye.", voice="Polly.Olivia")
    response.hangup()

    return Response(str(response), mimetype="text/xml")


@app.route("/gather", methods=["POST"])
def gather():
    digit = request.form.get("Digits")
    caller = request.form.get("From", "")
    response = VoiceResponse()

    if digit in ("1", "2"):
        reason = "work" if digit == "1" else "personal"
        print(f"Call from {caller} - reason: {reason}")  # basic logging
        response.say("Connecting you now.", voice="Polly.Olivia")
        response.dial(YOUR_PHONE_NUMBER, caller_id=TWILIO_NUMBER)
    else:
        response.say("Sorry, I didn't understand that. Goodbye.", voice="Polly.Olivia")
        response.hangup()

    return Response(str(response), mimetype="text/xml")


@app.route("/sms", methods=["POST"])
def sms():
    sender = request.form.get("From", "")
    body = (request.form.get("Body") or "").strip()
    response = MessagingResponse()

    # Security: only YOU can manage the allow-list, so only accept commands
    # from your own real phone number.
    if sender != YOUR_PHONE_NUMBER:
        return Response(str(response), mimetype="text/xml")  # silently ignore

    parts = body.split(maxsplit=1)
    command = parts[0].upper() if parts else ""
    target_raw = parts[1] if len(parts) > 1 else ""

    allowlist = load_allowlist()

    if command == "ADD" and target_raw:
        number = normalise_au_number(target_raw)
        allowlist.add(number)
        save_allowlist(allowlist)
        response.message(f"Added {number} to your allow-list.")
    elif command == "REMOVE" and target_raw:
        number = normalise_au_number(target_raw)
        allowlist.discard(number)
        save_allowlist(allowlist)
        response.message(f"Removed {number} from your allow-list.")
    elif command == "LIST":
        numbers = ", ".join(sorted(allowlist)) or "(empty)"
        response.message(f"Allow-list: {numbers}")
    else:
        response.message(
            "Commands: ADD <number>, REMOVE <number>, LIST"
        )

    return Response(str(response), mimetype="text/xml")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
