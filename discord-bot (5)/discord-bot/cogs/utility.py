"""Utility: ping, avatar, userinfo, serverinfo, calc, time, poll, qr, password, translate, weather..."""
import ast
import datetime
import operator
import random
import string
import urllib.parse
import zoneinfo

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from core import checks, store

OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
       ast.FloorDiv: operator.floordiv, ast.USub: operator.neg}


def safe_eval(node):
    if isinstance(node, ast.Expression):
        return safe_eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        return OPS[type(node.op)](safe_eval(node.left), safe_eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
        return OPS[type(node.op)](safe_eval(node.operand))
    raise ValueError("Unsupported expression")


class Utility(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    util_g = app_commands.Group(name="util", description="Utility tools")
    info_g = app_commands.Group(name="info", description="Server & user info")
    web_g = app_commands.Group(name="web", description="Web lookups & links")

    @app_commands.command(description="Check bot latency.")
    async def ping(self, itx: discord.Interaction):
        await itx.response.send_message(embed=checks.embed(
            "🏓 Pong!", f"Websocket: **{checks.latency_ms(self.bot)}**", checks.OK))

    @info_g.command(description="How long the bot has been online.")
    async def uptime(self, itx: discord.Interaction):
        d = discord.utils.utcnow() - self.bot.start_time
        await itx.response.send_message(embed=checks.embed(
            "⏱️ Uptime", f"Online for **{str(d).split('.')[0]}**\nStarted <t:{int(self.bot.start_time.timestamp())}:R>"))

    @info_g.command(name="untime", description="Show when the bot last restarted.")
    async def untime(self, itx: discord.Interaction):
        await itx.response.send_message(f"Bot started <t:{int(self.bot.start_time.timestamp())}:F>")

    @app_commands.command(description="Show a user's avatar.")
    async def avatar(self, itx: discord.Interaction, user: discord.Member = None):
        user = user or itx.user
        e = checks.embed(f"{user.display_name}'s avatar")
        e.set_image(url=user.display_avatar.url)
        await itx.response.send_message(embed=e)

    @info_g.command(description="Show a user's banner.")
    async def banner(self, itx: discord.Interaction, user: discord.User = None):
        user = await self.bot.fetch_user((user or itx.user).id)
        if not user.banner:
            return await itx.response.send_message("That user has no banner.", ephemeral=True)
        e = checks.embed(f"{user.display_name}'s banner")
        e.set_image(url=user.banner.url)
        await itx.response.send_message(embed=e)

    @app_commands.command(description="Info about a user.")
    async def userinfo(self, itx: discord.Interaction, user: discord.Member = None):
        user = user or itx.user
        e = checks.embed(f"👤 {user}")
        e.set_thumbnail(url=user.display_avatar.url)
        e.add_field(name="ID", value=user.id)
        e.add_field(name="Created", value=f"<t:{int(user.created_at.timestamp())}:R>")
        if user.joined_at:
            e.add_field(name="Joined", value=f"<t:{int(user.joined_at.timestamp())}:R>")
        e.add_field(name="Top role", value=user.top_role.mention)
        e.add_field(name="Roles", value=str(len(user.roles) - 1))
        e.add_field(name="Bot", value="Yes" if user.bot else "No")
        await itx.response.send_message(embed=e)

    @app_commands.command(description="Info about this server.")
    async def serverinfo(self, itx: discord.Interaction):
        g = itx.guild
        e = checks.embed(f"🏰 {g.name}")
        if g.icon:
            e.set_thumbnail(url=g.icon.url)
        e.add_field(name="Owner", value=g.owner.mention if g.owner else "?")
        e.add_field(name="Members", value=g.member_count)
        e.add_field(name="Created", value=f"<t:{int(g.created_at.timestamp())}:R>")
        e.add_field(name="Channels", value=f"{len(g.text_channels)}💬 / {len(g.voice_channels)}🔊")
        e.add_field(name="Roles", value=len(g.roles))
        e.add_field(name="Boosts", value=f"{g.premium_subscription_count} (Tier {g.premium_tier})")
        await itx.response.send_message(embed=e)

    @info_g.command(name="servericon", description="Show the server icon.")
    async def servericon(self, itx: discord.Interaction):
        if not itx.guild.icon:
            return await itx.response.send_message("No icon set.", ephemeral=True)
        e = checks.embed(f"{itx.guild.name} icon")
        e.set_image(url=itx.guild.icon.url)
        await itx.response.send_message(embed=e)

    @info_g.command(description="List the server roles.")
    async def roles(self, itx: discord.Interaction):
        rs = [r.mention for r in reversed(itx.guild.roles) if r.name != "@everyone"]
        await itx.response.send_message(embed=checks.embed(
            f"Roles ({len(rs)})", " ".join(rs)[:4000]))

    @info_g.command(description="List server boosters.")
    async def boosters(self, itx: discord.Interaction):
        bs = [m.mention for m in itx.guild.premium_subscribers]
        await itx.response.send_message(embed=checks.embed(
            f"💎 Boosters ({len(bs)})", "\n".join(bs) or "No boosters yet."))

    @info_g.command(description="Link to the first message in this channel.")
    async def firstmsg(self, itx: discord.Interaction):
        await itx.response.defer()
        async for m in itx.channel.history(limit=1, oldest_first=True):
            return await itx.followup.send(embed=checks.embed(
                "📜 First message", f"By {m.author.mention}\n[Jump]({m.jump_url})\n\n{m.content[:500]}"))
        await itx.followup.send("Nothing found.")

    @info_g.command(description="List server emojis.")
    async def emoji(self, itx: discord.Interaction):
        es = " ".join(str(e) for e in itx.guild.emojis)
        await itx.response.send_message(embed=checks.embed(
            f"Emojis ({len(itx.guild.emojis)})", es[:4000] or "None"))

    @info_g.command(name="showemojis", description="Alias of /emoji.")
    async def showemojis(self, itx: discord.Interaction):
        await self.emoji.callback(self, itx)

    @app_commands.command(description="Do math safely.")
    async def calc(self, itx: discord.Interaction, expression: str):
        try:
            result = safe_eval(ast.parse(expression, mode="eval"))
        except Exception:
            return await itx.response.send_message("❌ Invalid expression.", ephemeral=True)
        await itx.response.send_message(embed=checks.embed("🧮 Calculator", f"`{expression}` = **{result}**"))

    @app_commands.command(description="Show the current time, optionally in a timezone.")
    async def time(self, itx: discord.Interaction, timezone: str = "UTC"):
        try:
            tz = zoneinfo.ZoneInfo(timezone)
        except Exception:
            return await itx.response.send_message("Unknown timezone (e.g. `Asia/Baghdad`).", ephemeral=True)
        now = datetime.datetime.now(tz)
        await itx.response.send_message(embed=checks.embed(
            "🕐 Time", f"**{timezone}**: {now.strftime('%Y-%m-%d %H:%M:%S')}"))

    @info_g.command(name="worldclock", description="Show time in several major cities.")
    async def worldclock(self, itx: discord.Interaction):
        zones = ["UTC", "Asia/Baghdad", "Europe/London", "America/New_York", "Asia/Tokyo", "Australia/Sydney"]
        lines = []
        for z in zones:
            now = datetime.datetime.now(zoneinfo.ZoneInfo(z))
            lines.append(f"**{z}** — {now.strftime('%H:%M')}")
        await itx.response.send_message(embed=checks.embed("🌍 World Clock", "\n".join(lines)))

    @app_commands.command(description="Create a reaction poll.")
    async def poll(self, itx: discord.Interaction, question: str, options: str = None):
        if not options:
            msg = await itx.channel.send(embed=checks.embed("📊 " + question, "React 👍 / 👎"))
            for e in ("👍", "👎"):
                await msg.add_reaction(e)
        else:
            opts = [o.strip() for o in options.split(",")][:10]
            nums = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]
            body = "\n".join(f"{nums[i]} {o}" for i, o in enumerate(opts))
            msg = await itx.channel.send(embed=checks.embed("📊 " + question, body))
            for i in range(len(opts)):
                await msg.add_reaction(nums[i])
        await itx.response.send_message("Poll created ✅", ephemeral=True)

    @util_g.command(name="createpoll", description="Alias of /poll.")
    async def createpoll(self, itx: discord.Interaction, question: str, options: str = None):
        await self.poll.callback(self, itx, question, options)

    @app_commands.command(description="Generate a QR code for text or a link.")
    async def qr(self, itx: discord.Interaction, text: str):
        url = "https://api.qrserver.com/v1/create-qr-code/?size=300x300&data=" + urllib.parse.quote(text)
        e = checks.embed("🔳 QR Code", text[:200])
        e.set_image(url=url)
        await itx.response.send_message(embed=e)

    @util_g.command(name="qrgenerator", description="Alias of /qr.")
    async def qrgenerator(self, itx: discord.Interaction, text: str):
        await self.qr.callback(self, itx, text)

    @util_g.command(description="Generate a strong random password.")
    async def password(self, itx: discord.Interaction, length: app_commands.Range[int, 8, 64] = 16):
        chars = string.ascii_letters + string.digits + "!@#$%^&*()-_=+"
        pw = "".join(random.choice(chars) for _ in range(length))
        await itx.response.send_message(f"🔐 `{pw}`", ephemeral=True)

    @util_g.command(description="Show a random or specific hex color.")
    async def color(self, itx: discord.Interaction, hex_code: str = None):
        if hex_code:
            try:
                value = int(hex_code.lstrip("#"), 16)
            except ValueError:
                return await itx.response.send_message("Invalid hex.", ephemeral=True)
        else:
            value = random.randint(0, 0xFFFFFF)
        e = discord.Embed(title=f"#{value:06X}", color=value)
        e.set_thumbnail(url=f"https://singlecolorimage.com/get/{value:06X}/200x200")
        await itx.response.send_message(embed=e)

    @util_g.command(description="Random number in a range.")
    async def number(self, itx: discord.Interaction, minimum: int = 1, maximum: int = 100):
        if maximum <= minimum:
            return await itx.response.send_message("Max must be > min.", ephemeral=True)
        await itx.response.send_message(f"🔢 **{random.randint(minimum, maximum)}**")

    @util_g.command(name="randomnumber", description="Alias of /number.")
    async def randomnumber(self, itx: discord.Interaction, minimum: int = 1, maximum: int = 100):
        await self.number.callback(self, itx, minimum, maximum)

    @app_commands.command(description="Pick one from a comma-separated list.")
    async def choose(self, itx: discord.Interaction, options: str):
        opts = [o.strip() for o in options.split(",") if o.strip()]
        if len(opts) < 2:
            return await itx.response.send_message("Give at least 2 options separated by commas.", ephemeral=True)
        await itx.response.send_message(embed=checks.embed("🤷 I choose", f"**{random.choice(opts)}**"))

    @util_g.command(description="Shuffle a comma-separated list.")
    async def shuffle(self, itx: discord.Interaction, options: str):
        opts = [o.strip() for o in options.split(",") if o.strip()]
        random.shuffle(opts)
        await itx.response.send_message(embed=checks.embed("🔀 Shuffled", "\n".join(f"{i+1}. {o}" for i, o in enumerate(opts))))

    @util_g.command(description="Generate a random name.")
    async def name(self, itx: discord.Interaction):
        first = ["Shadow", "Crimson", "Silent", "Iron", "Neon", "Frost", "Ghost", "Solar"]
        second = ["Wolf", "Blade", "Fox", "Raven", "Storm", "Reaper", "Knight", "Drift"]
        await itx.response.send_message(f"🪪 **{random.choice(first)}{random.choice(second)}{random.randint(1,99)}**")

    @util_g.command(description="Split people into teams.")
    async def team(self, itx: discord.Interaction, members: str, teams: app_commands.Range[int, 2, 10] = 2):
        names = [m.strip() for m in members.split(",") if m.strip()]
        random.shuffle(names)
        buckets = [[] for _ in range(teams)]
        for i, n in enumerate(names):
            buckets[i % teams].append(n)
        body = "\n\n".join(f"**Team {i+1}:** {', '.join(b) or '—'}" for i, b in enumerate(buckets))
        await itx.response.send_message(embed=checks.embed("👥 Teams", body))

    # ---------- links / lookups ----------
    @web_g.command(description="Google search link.")
    async def google(self, itx: discord.Interaction, query: str):
        await itx.response.send_message(
            f"🔎 <https://www.google.com/search?q={urllib.parse.quote(query)}>")

    @web_g.command(description="YouTube search link.")
    async def youtube(self, itx: discord.Interaction, query: str):
        await itx.response.send_message(
            f"▶️ <https://www.youtube.com/results?search_query={urllib.parse.quote(query)}>")

    @web_g.command(description="Wikipedia summary.")
    async def wiki(self, itx: discord.Interaction, query: str):
        await itx.response.defer()
        url = "https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(query.replace(" ", "_"))
        try:
            async with aiohttp.ClientSession(headers=checks.HTTP_HEADERS) as s:
                async with s.get(url) as r:
                    d = await r.json()
            e = checks.embed(d.get("title", query), d.get("extract", "No summary.")[:2000])
            if d.get("thumbnail"):
                e.set_thumbnail(url=d["thumbnail"]["source"])
            await itx.followup.send(embed=e)
        except Exception:
            await itx.followup.send(f"<https://en.wikipedia.org/wiki/{urllib.parse.quote(query)}>")

    @web_g.command(description="Look up a GitHub user or repo.")
    async def github(self, itx: discord.Interaction, query: str):
        await itx.response.send_message(
            f"🐙 <https://github.com/search?q={urllib.parse.quote(query)}>")

    @web_g.command(description="Define a word.")
    async def define(self, itx: discord.Interaction, word: str):
        await itx.response.defer()
        try:
            async with aiohttp.ClientSession(headers=checks.HTTP_HEADERS) as s:
                async with s.get(f"https://api.dictionaryapi.dev/api/v2/entries/en/{urllib.parse.quote(word)}") as r:
                    d = await r.json()
            m = d[0]["meanings"][0]
            defs = "\n".join(f"• {x['definition']}" for x in m["definitions"][:3])
            await itx.followup.send(embed=checks.embed(f"📖 {word} ({m['partOfSpeech']})", defs))
        except Exception:
            await itx.followup.send("No definition found.")

    @web_g.command(description="Alias of /define.")
    async def dictionary(self, itx: discord.Interaction, word: str):
        await self.define.callback(self, itx, word)

    @app_commands.command(description="Translate text (via Google Translate link + quick API).")
    async def translate(self, itx: discord.Interaction, text: str, to: str = "en"):
        await itx.response.defer()
        try:
            url = ("https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto"
                   f"&tl={to}&dt=t&q={urllib.parse.quote(text)}")
            async with aiohttp.ClientSession(headers=checks.HTTP_HEADERS) as s:
                async with s.get(url) as r:
                    d = await r.json()
            out = "".join(part[0] for part in d[0])
            await itx.followup.send(embed=checks.embed("🌐 Translation", f"**Original:** {text}\n**{to}:** {out}"))
        except Exception:
            await itx.followup.send(f"<https://translate.google.com/?text={urllib.parse.quote(text)}&tl={to}>")

    @web_g.command(description="Shorten a URL.")
    async def shorten(self, itx: discord.Interaction, url: str):
        await itx.response.defer()
        try:
            async with aiohttp.ClientSession(headers=checks.HTTP_HEADERS) as s:
                async with s.get("https://tinyurl.com/api-create.php?url=" + urllib.parse.quote(url)) as r:
                    short = await r.text()
            await itx.followup.send(embed=checks.embed("🔗 Shortened", short))
        except Exception:
            await itx.followup.send("Couldn't shorten that URL.")

    @app_commands.command(description="Get the weather for a city.")
    async def weather(self, itx: discord.Interaction, city: str):
        await itx.response.defer()
        try:
            async with aiohttp.ClientSession(headers=checks.HTTP_HEADERS) as s:
                async with s.get(f"https://wttr.in/{urllib.parse.quote(city)}?format=j1") as r:
                    d = await r.json()
            c = d["current_condition"][0]
            e = checks.embed(f"🌤️ Weather — {city.title()}",
                             f"**{c['weatherDesc'][0]['value']}**\n"
                             f"🌡️ {c['temp_C']}°C (feels {c['FeelsLikeC']}°C)\n"
                             f"💧 Humidity {c['humidity']}%\n💨 Wind {c['windspeedKmph']} km/h")
            await itx.followup.send(embed=e)
        except Exception:
            await itx.followup.send("Couldn't fetch weather.")

    # ---------- reputation ----------
    @util_g.command(description="Give someone a reputation point.")
    async def rep(self, itx: discord.Interaction, user: discord.Member):
        if user.id == itx.user.id:
            return await itx.response.send_message("You can't rep yourself.", ephemeral=True)
        d = store.user("rep", user.id)
        d["points"] = d.get("points", 0) + 1
        store.save("rep")
        await itx.response.send_message(embed=checks.embed(
            "⭐ Rep", f"{user.mention} now has **{d['points']}** rep!", checks.OK))

    @app_commands.command(description="Bot invite link.")
    async def invite(self, itx: discord.Interaction):
        url = discord.utils.oauth_url(self.bot.user.id, permissions=discord.Permissions(administrator=True),
                                      scopes=("bot", "applications.commands"))
        await itx.response.send_message(embed=checks.embed("➕ Invite me", f"[Click here]({url})"))

    @util_g.command(description="Support server / contact info.")
    async def support(self, itx: discord.Interaction):
        await itx.response.send_message(embed=checks.embed(
            "🆘 Support", "Need help? Open a ticket with `/ticket panel` or contact the bot owner."))

    @app_commands.command(description="Bot statistics.")
    async def stats(self, itx: discord.Interaction):
        e = checks.embed("📊 Bot Stats")
        e.add_field(name="Servers", value=len(self.bot.guilds))
        e.add_field(name="Users", value=sum(g.member_count or 0 for g in self.bot.guilds))
        e.add_field(name="Commands", value=len(self.bot.tree.get_commands()))
        e.add_field(name="Latency", value=checks.latency_ms(self.bot))
        await itx.response.send_message(embed=e)

    @info_g.command(description="Alias of /stats.")
    async def botinfo(self, itx: discord.Interaction):
        await self.stats.callback(self, itx)


async def setup(bot):
    await bot.add_cog(Utility(bot))
