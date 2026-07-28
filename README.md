# DIY Call Screening Receptionist

Screens incoming calls: known numbers pass straight through, unknown numbers
get a short "press 1 for work, press 2 for personal" menu before connecting.
Callers who don't press anything (many robocallers) never reach your phone.
You manage the allow-list by texting your own Twilio number.

## What you need

1. A Twilio account (twilio.com) — free to sign up, pay-as-you-go after
2. A place to host this app 24/7 — Railway.app or Render.com both work well
3. Your telco set up to forward ALL calls (not just missed ones) to your
   new Twilio number
4. (Optional) A short voice recording of yourself for the greeting

## Step-by-step setup

### 1. Twilio account and number
- Sign up at twilio.com
- Buy an Australian phone number (Console → Phone Numbers → Buy a Number)

### 2. (Optional) Record your own greeting
- Record a short voice memo, e.g. "Thanks for calling. If this is about
  work, press 1. If this is a personal call, press 2."
- Upload it somewhere with a public link (your hosting provider's static
  files, or any file host that gives a direct link ending in .mp3 or .wav)
- Set GREETING_AUDIO_URL to that link. If you skip this, the app uses an
  AI voice reading GREETING_TEXT instead — both work, this is just a
  preference.

### 3. Deploy this app
Using Railway (easiest for a first-timer):
- Create a Railway.app account
- New Project → Deploy from GitHub (push this folder to a repo first) or
  use Railway's CLI to deploy the folder directly
- **Add a persistent volume** mounted at this app's folder — this is
  important, because allowlist.json needs to survive restarts/redeploys.
  Check Railway's "Volumes" docs for your plan.
- In Railway's "Variables" tab, set the environment variables from
  `.env.example` with your real numbers
- Choose a paid always-on tier, not a free sleeping one — a sleeping app
  can take 10-30 seconds to wake up, meaning dead air for the first caller
  after any quiet period, which isn't acceptable on a business line
- Railway will give you a public URL like `https://your-app.up.railway.app`

### 4. Point Twilio at your app
In the Twilio Console, open your phone number's settings:
- Under "Voice Configuration" → "A call comes in": Webhook,
  `https://your-app.up.railway.app/voice`, HTTP POST
- Under "Messaging Configuration" → "A message comes in": Webhook,
  `https://your-app.up.railway.app/sms`, HTTP POST

### 5. Forward your real number to Twilio
- Contact your mobile carrier and set up UNCONDITIONAL call forwarding
  (all calls, not "when busy" or "when unanswered") to your Twilio number.
  Every call needs to hit Twilio first so it can check the allow-list
  before your phone ever rings.

### 6. Test it
- Call from a number NOT on your allow-list — you should hear the greeting
  and menu, then get connected after pressing 1 or 2
- Call from a number that IS on the allow-list — should ring straight
  through, no menu, no delay beyond the normal forwarding hop
- Text your Twilio number "LIST" from your real phone to see the current
  allow-list

## Managing the allow-list by text

Text your Twilio number from YOUR_PHONE_NUMBER only (any other sender is
silently ignored, so no one else can add themselves):

- `ADD 0412345678` — adds a number
- `REMOVE 0412345678` — removes a number
- `LIST` — texts you back the current allow-list

Numbers can be texted in normal Australian format (04XX XXX XXX) — the app
converts them to the +61 format automatically.

## Ongoing costs (approximate, AUD)

| Item | Cost |
|---|---|
| Twilio AU phone number | ~$3-5/month |
| Twilio voice minutes | ~$1-5/month at normal call volume |
| Twilio SMS (for ADD/REMOVE/LIST) | <$1/month |
| Hosting (paid always-on tier) | ~$5-7/month |
| **Total** | **~$10-18/month** |

## Known limitations / things to keep an eye on

- The allow-list file (allowlist.json) must live on a persistent volume,
  or it resets every time the app restarts or redeploys.
- If you use a recorded greeting, re-record and re-upload if you ever want
  to change the wording — the AI-voice option is quicker to tweak since
  it's just text in an environment variable.
- The 1/2 menu currently just logs which the caller pressed (visible in
  your hosting provider's logs) — both connect the call the same way. If
  you want an SMS summary sent to you after each screened call instead of
  just a log line, that's a small next addition.
