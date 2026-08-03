import os

import discord
from discord import app_commands


def owner_id() -> int:
    try:
        return int(os.getenv("OWNER_ID", "0"))
    except ValueError:
        return 0


def is_owner():
    async def pred(interaction: discord.Interaction) -> bool:
        if interaction.user.id != owner_id():
            raise app_commands.CheckFailure("Only the bot owner can use this.")
        return True

    return app_commands.check(pred)


def special_user_name() -> str:
    return os.getenv("SPECIAL_USER", "d4r1n29").lower()


def is_special(user: discord.abc.User) -> bool:
    return user.name.lower() == special_user_name() or user.id == owner_id()


def embed(title: str, desc: str = "", color: int = 0x5865F2) -> discord.Embed:
    return discord.Embed(title=title, description=desc, color=color)


USER_AGENT = "DiscordBot (https://discord.com, 2.0) all-in-one-bot"
HTTP_HEADERS = {"User-Agent": USER_AGENT}

OK = 0x57F287
BAD = 0xED4245
WARN = 0xFEE75C


def latency_ms(bot) -> str:
    """Websocket latency as a string; safe before the first heartbeat (NaN)."""
    import math
    lat = getattr(bot, "latency", float("nan"))
    if lat is None or math.isnan(lat) or math.isinf(lat):
        return "connecting…"
    return f"{round(lat * 1000)}ms"
