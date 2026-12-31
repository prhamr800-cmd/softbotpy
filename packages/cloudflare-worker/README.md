# SoftBotPy Zero-VPS Telegram Relay (Cloudflare Worker)

Connect **SoftBotPy** to the Telegram Bot API without buying a VPS or running a local VPN.

## 2-Minute Setup (Free)
1. Sign up at [dash.cloudflare.com](https://dash.cloudflare.com) (free tier: 100,000 requests/day).
2. Go to **Workers & Pages → Create Worker** and paste the contents of `worker.js`.
3. *(Recommended)* In **Settings → Variables**, add `ALLOWED_BOT_ID` set to the numeric ID before `:` in your Telegram bot token so nobody else can use your Worker URL.
4. Click **Deploy**. Copy your Worker URL, e.g.:
   `https://softbotpy-telegram-relay.your-name.workers.dev`
5. Pass it as `base_url` in SoftBotPy:

```python
from softbotpy import AsyncSoftBotPyClient

client = AsyncSoftBotPyClient(
    platform="telegram",
    bot_token="YOUR_BOT_TOKEN",
    base_url="https://softbotpy-telegram-relay.your-name.workers.dev",
)
```

> Note: Cloudflare's default `workers.dev` domain works on most connections; if your ISP blocks `workers.dev`, bind a custom domain in the Worker's **Triggers** tab.
