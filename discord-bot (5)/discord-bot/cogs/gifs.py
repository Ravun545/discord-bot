"""
GIF & image commands, auto-generated into groups:

  /gif interaction ...  (hug, kiss, slap, poke, ...)
  /gif emoticon ...     (blush, cry, smug, ...)
  /gif gesture ...      (wave, dance, salute, ...)
  /gif special ...      (uwu, yeet, wasted, ...)
  /image ...            (cat, dog, neko, waifu, food, ...)

Because Discord limits a group to 25 subcommands, each category is a
subcommand with an autocompleted `action` option instead of 100 separate
commands — same result, far cleaner.

Also exposes the popular ones as top-level commands: /hug /pat /slap /kiss /highfive.
"""
import random
import urllib.parse

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from core import checks

# nekos.best endpoints (free, no key)
NEKOS_BEST = {
    "baka", "bite", "blush", "bored", "cry", "cuddle", "dance", "facepalm", "feed",
    "handhold", "happy", "highfive", "hug", "kiss", "laugh", "pat", "poke", "pout",
    "punch", "shoot", "shrug", "slap", "sleep", "smile", "smug", "stare", "think",
    "thumbsup", "tickle", "wave", "wink", "yeet", "kick", "nod", "nom", "nope",
    "peck", "run", "yawn", "angry", "cringe", "lurk",
}
# waifu.pics sfw endpoints
WAIFU_PICS = {
    "waifu", "neko", "shinobu", "megumin", "bully", "cuddle", "cry", "hug", "awoo",
    "kiss", "lick", "pat", "smug", "bonk", "yeet", "blush", "smile", "wave", "highfive",
    "handhold", "nom", "bite", "glomp", "slap", "kill", "kick", "happy", "wink",
    "poke", "dance", "cringe",
}

CATEGORIES = {
    "interaction": ["airkiss", "bite", "bonk", "brofist", "bully", "cuddle", "fight", "fluff",
                    "glomp", "handhold", "highfive", "hug", "kick", "kiss", "lick", "nuzzle",
                    "pat", "pinch", "poke", "protect", "punch", "slap", "smack", "tickle"],
    "emoticon": ["blush", "confused", "cool", "cringe", "cry", "drool", "evillaugh", "happy",
                 "laugh", "lonely", "love", "mad", "nervous", "nosebleed", "nyah", "pout",
                 "sad", "scared", "shocked", "shy", "smile", "smug", "surprised", "sweat"],
    "gesture": ["bleh", "cheers", "clap", "dance", "disappear", "dodge", "facedesk", "facepalm",
                "headbang", "hide", "money", "nom", "peek", "purr", "roll", "run", "salute",
                "shrug", "sigh", "sip", "sit", "sleep", "sleepy", "spin", "stare", "alarm",
                "angrystare", "ask", "baka", "blyat", "celebrate", "coffee", "comfy", "error",
                "no", "ok", "scream", "shame", "slowclap", "smoke", "sneeze", "sorry", "stop",
                "thumbsup", "tired", "triggered", "wave", "wink", "woah", "yawn"],
    "special": ["cute", "destroy", "dis", "eevee", "fbi", "kill", "neko", "party", "puke",
                "pusheen", "random", "stomp", "tail", "trap", "uwu", "wasted", "wiggle",
                "yay", "yeet", "yes"],
}

IMAGE_ACTIONS = ["anime", "awoo", "background", "cat", "coffee", "dog", "eevee", "food",
                 "hole", "icon", "kanna", "kemonomimi", "kitsune", "megumin", "neko",
                 "okami", "random", "senko", "shinobu", "waifu"]

PHRASES = {
    "hug": "{a} hugs {b} 🤗", "kiss": "{a} kisses {b} 😘", "slap": "{a} slaps {b} 👋",
    "pat": "{a} pats {b} 🥰", "poke": "{a} pokes {b} 👉", "punch": "{a} punches {b} 👊",
    "bite": "{a} bites {b} 😈", "cuddle": "{a} cuddles {b} 🥺", "highfive": "{a} high-fives {b} ✋",
    "kick": "{a} kicks {b} 🦵", "tickle": "{a} tickles {b} 😆", "handhold": "{a} holds {b}'s hand 🤝",
    "lick": "{a} licks {b} 👅", "bonk": "{a} bonks {b} 🔨", "glomp": "{a} glomps {b} 💥",
    "airkiss": "{a} blows a kiss to {b} 😗", "brofist": "{a} brofists {b} 🤜🤛",
    "bully": "{a} bullies {b} 😜", "fight": "{a} fights {b} ⚔️", "fluff": "{a} fluffs {b} ☁️",
    "nuzzle": "{a} nuzzles {b} 🥰", "pinch": "{a} pinches {b} 🤏", "protect": "{a} protects {b} 🛡️",
    "smack": "{a} smacks {b} 💢",
}


async def fetch_gif(action: str) -> str | None:
    """Try nekos.best, then waifu.pics, then a tenor-free fallback."""
    a = action.lower()
    async with aiohttp.ClientSession(headers=checks.HTTP_HEADERS) as s:
        if a in NEKOS_BEST:
            try:
                async with s.get(f"https://nekos.best/api/v2/{a}") as r:
                    if r.status == 200:
                        d = await r.json()
                        return d["results"][0]["url"]
            except Exception:
                pass
        if a in WAIFU_PICS:
            try:
                async with s.get(f"https://api.waifu.pics/sfw/{a}") as r:
                    if r.status == 200:
                        return (await r.json())["url"]
            except Exception:
                pass
        # generic anime fallback so the command never dies
        for fb in ("https://nekos.best/api/v2/neko", "https://api.waifu.pics/sfw/waifu"):
            try:
                async with s.get(fb) as r:
                    if r.status == 200:
                        d = await r.json()
                        return d["results"][0]["url"] if "results" in d else d["url"]
            except Exception:
                continue
    return None


async def send_gif(itx: discord.Interaction, action: str, user: discord.Member | None = None):
    await itx.response.defer()
    url = await fetch_gif(action)
    title = action.replace("_", " ").title()
    if user and action in PHRASES:
        desc = PHRASES[action].format(a=itx.user.mention, b=user.mention)
    elif user:
        desc = f"{itx.user.mention} → {user.mention} **{action}**"
    else:
        desc = f"{itx.user.mention} — **{action}**"
    e = checks.embed(title, desc, 0xFF9CDA)
    if url:
        e.set_image(url=url)
    else:
        e.description += "\n*(couldn't load a gif right now)*"
    await itx.followup.send(embed=e)


class Gifs(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    gif = app_commands.Group(name="gif", description="Anime GIF reactions")

    # ---------- category subcommands ----------
    @gif.command(name="interaction", description="Interaction gif (hug, kiss, slap, poke...)")
    @app_commands.describe(action="Which interaction", user="Who it's aimed at")
    async def interaction(self, itx: discord.Interaction, action: str, user: discord.Member = None):
        await send_gif(itx, action.lower(), user)

    @gif.command(name="emoticon", description="Emotion gif (blush, cry, smug, happy...)")
    async def emoticon(self, itx: discord.Interaction, action: str):
        await send_gif(itx, action.lower())

    @gif.command(name="gesture", description="Gesture gif (wave, dance, salute, facepalm...)")
    async def gesture(self, itx: discord.Interaction, action: str, user: discord.Member = None):
        await send_gif(itx, action.lower(), user)

    @gif.command(name="special", description="Special gif (uwu, yeet, wasted, party...)")
    async def special(self, itx: discord.Interaction, action: str, user: discord.Member = None):
        await send_gif(itx, action.lower(), user)

    @gif.command(name="random", description="Completely random reaction gif.")
    async def gif_random(self, itx: discord.Interaction):
        pool = [a for v in CATEGORIES.values() for a in v]
        await send_gif(itx, random.choice(pool))

    # ---------- autocompletes ----------
    @interaction.autocomplete("action")
    async def ac_i(self, itx, cur: str):
        return self._ac(CATEGORIES["interaction"], cur)

    @emoticon.autocomplete("action")
    async def ac_e(self, itx, cur: str):
        return self._ac(CATEGORIES["emoticon"], cur)

    @gesture.autocomplete("action")
    async def ac_g(self, itx, cur: str):
        return self._ac(CATEGORIES["gesture"], cur)

    @special.autocomplete("action")
    async def ac_s(self, itx, cur: str):
        return self._ac(CATEGORIES["special"], cur)

    @staticmethod
    def _ac(items, cur):
        cur = (cur or "").lower()
        return [app_commands.Choice(name=i, value=i) for i in items if cur in i][:25]

    # ---------- image group ----------
    @app_commands.command(name="image", description="Get an image (cat, dog, neko, waifu, food...)")
    @app_commands.describe(kind="What kind of image")
    async def image(self, itx: discord.Interaction, kind: str = "random"):
        kind = kind.lower()
        await itx.response.defer()
        url = None
        try:
            async with aiohttp.ClientSession(headers=checks.HTTP_HEADERS) as s:
                if kind == "cat":
                    async with s.get("https://api.thecatapi.com/v1/images/search") as r:
                        url = (await r.json())[0]["url"]
                elif kind == "dog":
                    async with s.get("https://dog.ceo/api/breeds/image/random") as r:
                        url = (await r.json())["message"]
                elif kind == "food":
                    async with s.get("https://foodish-api.com/api/") as r:
                        url = (await r.json())["image"]
        except Exception:
            url = None
        if not url:
            url = await fetch_gif(kind if kind != "random" else random.choice(IMAGE_ACTIONS))
        e = checks.embed(f"🖼️ {kind.title()}", color=0x9B59B6)
        if url:
            e.set_image(url=url)
        else:
            e.description = "Couldn't load an image right now."
        await itx.followup.send(embed=e)

    @image.autocomplete("kind")
    async def ac_img(self, itx, cur: str):
        return self._ac(IMAGE_ACTIONS, cur)

    # ---------- quick top-level aliases ----------
    @app_commands.command(description="Hug someone.")
    async def hug(self, itx: discord.Interaction, user: discord.Member):
        await send_gif(itx, "hug", user)

    @app_commands.command(description="Pat someone.")
    async def pat(self, itx: discord.Interaction, user: discord.Member):
        await send_gif(itx, "pat", user)

    @app_commands.command(description="Slap someone.")
    async def slap(self, itx: discord.Interaction, user: discord.Member):
        await send_gif(itx, "slap", user)

    @app_commands.command(description="Kiss someone.")
    async def kiss(self, itx: discord.Interaction, user: discord.Member):
        await send_gif(itx, "kiss", user)

    @app_commands.command(description="High-five someone.")
    async def highfive(self, itx: discord.Interaction, user: discord.Member):
        await send_gif(itx, "highfive", user)

    @app_commands.command(description="Random cat picture.")
    async def cat(self, itx: discord.Interaction):
        await self.image.callback(self, itx, "cat")

    @app_commands.command(description="Random dog picture.")
    async def dog(self, itx: discord.Interaction):
        await self.image.callback(self, itx, "dog")

    @app_commands.command(description="Random anime picture.")
    async def anime(self, itx: discord.Interaction):
        await self.image.callback(self, itx, "waifu")


async def setup(bot):
    await bot.add_cog(Gifs(bot))
