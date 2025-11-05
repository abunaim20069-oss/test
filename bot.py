import asyncio
import json
import logging
import os
import sys
from telethon import TelegramClient, events, errors
from telethon.sessions import StringSession

# Load config
CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")
with open(CONFIG_PATH, "r", encoding="utf-8") as f:
    cfg = json.load(f)

API_ID = cfg["api_id"]
API_HASH = cfg["api_hash"]
BOT1 = cfg["bot1"]
BOT2 = cfg["bot2"]
SKIP_COMMANDS = cfg.get("skip_commands", True)
MAX_RETRIES = cfg.get("max_retries", 3)
RETRY_BACKOFF = cfg.get("retry_backoff_seconds", 2)

# Load session string from environment variable
SESSION_STRING = os.getenv("TG_SESSION")
if not SESSION_STRING:
    print("❌ Error: Environment variable TG_SESSION not set.")
    sys.exit(1)

# Setup logging
logging.basicConfig(level=logging.WARNING, format="%(asctime)s | %(message)s")
log = logging.getLogger("relay")

# Helper: Filter only plain text messages
def is_plain_text(msg):
    if msg is None or not msg.message:
        return False
    if msg.media or msg.fwd_from:
        return False
    if SKIP_COMMANDS and msg.message.strip().startswith("/"):
        return False
    return True

# Helper: Retry-safe message sender
async def safe_send(client, target, text):
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            await client.send_message(target, text)
            return None
        except errors.FloodWaitError as e:
            wait = int(e.seconds) + 1
            log.warning(f"FloodWait {wait}s — sleeping")
            await asyncio.sleep(wait)
        except Exception as e:
            log.warning(f"Attempt {attempt} failed: {e}")
            await asyncio.sleep(RETRY_BACKOFF * attempt)
            last_error = str(e)
    return last_error

# Main logic
async def main():
    client = TelegramClient(StringSession(SESSION_STRING), API_ID, API_HASH)
    await client.start()

    me = await client.get_me()
    log.info(f"✅ Logged in as {me.username or me.first_name}")

    bot1_entity = await client.get_entity(BOT1)
    bot2_entity = await client.get_entity(BOT2)

    @client.on(events.NewMessage(from_users=bot1_entity))
    async def relay_handler(event):
        msg = event.message
        if not is_plain_text(msg):
            log.info("⏩ Skipped non-text or command message")
            return
        text = msg.message.strip()
        log.info(f"📥 Received from bot1: {text}")
        error = await safe_send(client, bot2_entity, text)
        if error:
            log.error(f"❌ Failed to send to bot2: {error}")
        else:
            log.info("📤 Relayed to bot2 successfully")

    print("🚀 Relay bot running. Ctrl+C to stop.")
    await client.run_until_disconnected()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("🛑 Stopped by user")
