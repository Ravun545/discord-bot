"""
Main bot entrypoint.

Run:  python bot.py
Everything is slash commands (/), grouped like /staff hire, /music play, /gif hug ...
"""
import asyncio
import logging
import os
import pathlib
import sys
import traceback
from logging.handlers import RotatingFileHandler

_BOOT_DIR = pathlib.Path(__file__).parent


def _boot_error(msg: str) -> None:
    """Report a fatal startup problem even when running with no console."""
    (_BOOT_DIR / "logs").mkdir(exist_ok=True)
    with open(_BOOT_DIR / "logs" / "bot.log", "a", encoding="utf-8") as f:
        f.write(f"\n[STARTUP ERROR] {msg}\n")
    try:
        print(msg)
    except Exception:
        pass


try:
    import discord
    from discord import app_commands
    from discord.ext import commands
    from dotenv import load_dotenv
except ImportError as exc:
    _boot_error(
        f"Missing dependency: {exc.name or exc}\n"
        "Install the requirements first:\n"
        "    pip install -r requirements.txt")
    raise SystemExit(1)

load_dotenv()

# ---------------------------------------------------------------- logging
# When running hidden (pythonw / start_hidden) there is no console, so every
# message is written to logs/bot.log instead. The file rotates at 5 MB.
LOG_DIR = pathlib.Path(__file__).parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

_handlers: list[logging.Handler] = [
    RotatingFileHandler(LOG_DIR / "bot.log", maxBytes=5_000_000,
                        backupCount=3, encoding="utf-8")
]
# Attach a console handler unless we are running windowless (pythonw.exe),
# where sys.stdout does not exist and writing to it would raise.
_HIDDEN = (sys.stdout is None
           or os.path.basename(sys.executable).lower().startswith("pythonw"))
if not _HIDDEN:
    _handlers.append(logging.StreamHandler(sys.stdout))

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                    handlers=_handlers)
log = logging.getLogger("bot")


def _log_crash(exc_type, exc_value, exc_tb):
    """Make sure crashes land in the log file when there is no console."""
    log.critical("Uncaught exception", exc_info=(exc_type, exc_value, exc_tb))


sys.excepthook = _log_crash

TOKEN = os.getenv("DISCORD_TOKEN")
DEV_GUILD_ID = os.getenv("DEV_GUILD_ID") or None

intents = discord.Intents.default()
intents.members = True          # enable "Server Members Intent" in the dev portal
intents.message_content = True  # enable "Message Content Intent" in the dev portal
intents.voice_states = True


class Bot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix=".", intents=intents, help_command=None)
        self.start_time = discord.utils.utcnow()

    async def setup_hook(self):
        cog_dir = pathlib.Path(__file__).parent / "cogs"
        for file in sorted(cog_dir.glob("*.py")):
            if file.stem.startswith("_"):
                continue
            try:
                await self.load_extension(f"cogs.{file.stem}")
                log.info("Loaded cog %s", file.stem)
            except Exception:
                log.error("Failed to load %s\n%s", file.stem, traceback.format_exc())

        if DEV_GUILD_ID:
            g = discord.Object(id=int(DEV_GUILD_ID))
            self.tree.copy_global_to(guild=g)
            synced = await self.tree.sync(guild=g)
            log.info("Synced %d commands to dev guild %s", len(synced), DEV_GUILD_ID)
        else:
            synced = await self.tree.sync()
            log.info("Synced %d global commands (may take up to 1h to appear)", len(synced))

    async def on_ready(self):
        log.info("Logged in as %s (%s)", self.user, self.user.id)
        await self.change_presence(
            activity=discord.Activity(type=discord.ActivityType.watching, name="/help")
        )


bot = Bot()


@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.CommandOnCooldown):
        msg = f"⏳ Slow down — try again in {error.retry_after:.1f}s."
    elif isinstance(error, (app_commands.MissingPermissions, app_commands.CheckFailure)):
        msg = f"🚫 {error}"
    else:
        log.error("Command error", exc_info=error)
        msg = f"⚠️ Something went wrong: `{type(error).__name__}: {error}`"
    try:
        if interaction.response.is_done():
            await interaction.followup.send(msg, ephemeral=True)
        else:
            await interaction.response.send_message(msg, ephemeral=True)
    except discord.HTTPException:
        pass


async def main():
    (pathlib.Path(__file__).parent / "bot.pid").write_text(str(os.getpid()))
    if not TOKEN or TOKEN.startswith("your_bot_token"):
        log.critical("DISCORD_TOKEN is missing or still the placeholder. "
                     "Open .env and paste your real bot token.")
        raise SystemExit(1)
    try:
        async with bot:
            await bot.start(TOKEN)
    except discord.LoginFailure:
        log.critical("Discord rejected the token (401 Unauthorized). "
                     "Check DISCORD_TOKEN in .env — copy it again from the "
                     "Developer Portal > Bot > Reset Token.")
        raise SystemExit(1)
    except discord.PrivilegedIntentsRequired:
        log.critical("Privileged intents are not enabled. In the Developer Portal "
                     "open your app > Bot and switch ON 'Server Members Intent' "
                     "and 'Message Content Intent'.")
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    finally:
        try:
            (pathlib.Path(__file__).parent / "bot.pid").unlink(missing_ok=True)
        except Exception:
            pass
