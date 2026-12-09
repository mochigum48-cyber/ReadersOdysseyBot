# Reader's Odyssey Horror & Mystery Bot

Scheduled publisher for Telegram channel `@RO_HorrorMystery`.

## Render Cron Job settings
- Runtime: Python
- Build command: `pip install -r requirements.txt`
- Start command: `python bot.py`
- Schedule (UTC): `30 3,13 * * *` (10:00 and 20:00 Asia/Yangon)

## Required environment variables
- `OPENAI_API_KEY`: OpenAI API key
- `TELEGRAM_BOT_TOKEN`: token from BotFather
- `TELEGRAM_CHAT_ID`: `-1003302064648`
- `MONGODB_URI`: MongoDB connection string

Optional:
- `OPENAI_MODEL`: defaults to `gpt-6.2-astra`
- `OPENAI_IMAGE_MODEL`: defaults to `gpt-image-2.5-flare`
- `MONGODB_DATABASE`: defaults to `readers_odyssey`

Add the bot to the channel as an administrator with permission to post.
The MongoDB collection stores unique event slugs to prevent repeat topics.
Never commit API keys, bot tokens or database credentials.
