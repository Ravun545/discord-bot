"""AFK system, reminders/timers, birthdays, sticky messages, suggestions."""
import asyncio
import datetime
import re
import time

import discord
from discord import app_commands
from discord.ext import commands

from core import checks, store


def parse_duration(text: str) -> int:
    """'1h30m', '45s', '2d' -> seconds"""
    total = 0
    for value, unit in re.findall(r"(\d+)\s*([smhdw])", text.lower()):
        total += int(value) * {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[unit]
    return total


class AfkReminders(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.sticky_cache = {}

    tool_g = app_commands.Group(name="tool", description="Timers, sticky and more")

    afk_g = app_commands.Group(name="afk", description="AFK system")
    bday_g = app_commands.Group(name="birthday", description="Birthdays")
    sug_g = app_commands.Group(name="suggestion", description="Suggestions")

    # ================= AFK =================
    @afk_g.command(name="set", description="Set yourself AFK.")
    async def afk_set(self, itx: discord.Interaction, reason: str = "AFK"):
        store.user("afk", itx.user.id).update({"reason": reason, "since": time.time()})
        store.save("afk")
        await itx.response.send_message(embed=checks.embed("💤 AFK", f"You're now AFK: *{reason}*", checks.WARN))

    @afk_g.command(name="remove", description="Remove your AFK status.")
    async def afk_remove(self, itx: discord.Interaction):
        d = store.load("afk", {})
        d.pop(str(itx.user.id), None)
        store.save("afk")
        await itx.response.send_message("✅ Welcome back! AFK removed.", ephemeral=True)

    @afk_g.command(name="list", description="List AFK users.")
    async def afk_list(self, itx: discord.Interaction):
        d = store.load("afk", {})
        body = "\n".join(f"<@{uid}> — {v['reason']} (<t:{int(v['since'])}:R>)" for uid, v in d.items())
        await itx.response.send_message(embed=checks.embed("💤 AFK Users", body or "Nobody is AFK."))

    @commands.Cog.listener()
    async def on_message(self, msg: discord.Message):
        if msg.author.bot or not msg.guild:
            return
        d = store.load("afk", {})
        if str(msg.author.id) in d:
            info = d.pop(str(msg.author.id))
            store.save("afk")
            try:
                await msg.channel.send(
                    f"👋 Welcome back {msg.author.mention}! You were AFK <t:{int(info['since'])}:R>.",
                    delete_after=15)
            except discord.HTTPException:
                pass
        for m in msg.mentions:
            if str(m.id) in d:
                info = d[str(m.id)]
                try:
                    await msg.channel.send(
                        f"💤 **{m.display_name}** is AFK: *{info['reason']}* (<t:{int(info['since'])}:R>)",
                        delete_after=15)
                except discord.HTTPException:
                    pass
        await self._handle_sticky(msg)

    # ================= reminders =================
    @app_commands.command(description="Remind yourself later. e.g. 1h30m")
    async def remind(self, itx: discord.Interaction, duration: str, message: str):
        secs = parse_duration(duration)
        if secs <= 0:
            return await itx.response.send_message("Use a duration like `10m`, `2h`, `1d`.", ephemeral=True)
        when = int(time.time() + secs)
        await itx.response.send_message(embed=checks.embed(
            "⏰ Reminder set", f"I'll remind you <t:{when}:R>:\n> {message}", checks.OK))
        await asyncio.sleep(secs)
        try:
            await itx.user.send(embed=checks.embed("⏰ Reminder", message, checks.WARN))
        except discord.HTTPException:
            try:
                await itx.channel.send(f"{itx.user.mention} ⏰ {message}")
            except discord.HTTPException:
                pass

    @tool_g.command(description="Countdown timer in this channel.")
    async def timer(self, itx: discord.Interaction, duration: str, label: str = "Timer"):
        secs = parse_duration(duration)
        if secs <= 0:
            return await itx.response.send_message("Use e.g. `90s`, `5m`.", ephemeral=True)
        await itx.response.send_message(embed=checks.embed(
            f"⏳ {label}", f"Ends <t:{int(time.time()+secs)}:R>"))
        await asyncio.sleep(secs)
        await itx.followup.send(f"⏰ {itx.user.mention} **{label}** finished!")

    # ================= birthdays =================
    @bday_g.command(name="set", description="Set your birthday (DD-MM).")
    async def bday_set(self, itx: discord.Interaction, day: app_commands.Range[int, 1, 31],
                       month: app_commands.Range[int, 1, 12]):
        store.user("birthdays", itx.user.id).update({"day": day, "month": month})
        store.save("birthdays")
        await itx.response.send_message(embed=checks.embed(
            "🎂 Birthday saved", f"{day:02d}/{month:02d}", checks.OK))

    @bday_g.command(name="remove", description="Remove your birthday.")
    async def bday_remove(self, itx: discord.Interaction):
        d = store.load("birthdays", {})
        d.pop(str(itx.user.id), None)
        store.save("birthdays")
        await itx.response.send_message("🗑️ Birthday removed.", ephemeral=True)

    @bday_g.command(name="check", description="Check someone's birthday.")
    async def bday_check(self, itx: discord.Interaction, user: discord.Member = None):
        user = user or itx.user
        d = store.load("birthdays", {}).get(str(user.id))
        if not d:
            return await itx.response.send_message("No birthday set.", ephemeral=True)
        await itx.response.send_message(embed=checks.embed(
            "🎂 Birthday", f"{user.mention} — **{d['day']:02d}/{d['month']:02d}**"))

    @bday_g.command(name="upcoming", description="Upcoming birthdays.")
    async def bday_upcoming(self, itx: discord.Interaction):
        today = datetime.date.today()
        rows = []
        for uid, d in store.load("birthdays", {}).items():
            try:
                nxt = datetime.date(today.year, d["month"], d["day"])
            except ValueError:
                continue
            if nxt < today:
                nxt = datetime.date(today.year + 1, d["month"], d["day"])
            rows.append((nxt, uid))
        rows.sort()
        body = "\n".join(f"<@{uid}> — {dt.strftime('%d %B')}" for dt, uid in rows[:10]) or "None set."
        await itx.response.send_message(embed=checks.embed("🎉 Upcoming Birthdays", body))

    # ================= sticky =================
    @tool_g.command(description="Set a sticky message in this channel (empty text to clear).")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def sticky(self, itx: discord.Interaction, text: str = ""):
        g = store.guild("sticky", itx.guild.id)
        if not text:
            g.pop(str(itx.channel.id), None)
            store.save("sticky")
            return await itx.response.send_message("🧹 Sticky removed.", ephemeral=True)
        g[str(itx.channel.id)] = {"text": text, "last": None}
        store.save("sticky")
        await itx.response.send_message("📌 Sticky set.", ephemeral=True)
        msg = await itx.channel.send(embed=checks.embed("📌 Sticky", text))
        g[str(itx.channel.id)]["last"] = msg.id
        store.save("sticky")

    async def _handle_sticky(self, msg):
        g = store.guild("sticky", msg.guild.id)
        s = g.get(str(msg.channel.id))
        if not s:
            return
        if s.get("last"):
            try:
                old = await msg.channel.fetch_message(s["last"])
                await old.delete()
            except discord.HTTPException:
                pass
        try:
            new = await msg.channel.send(embed=checks.embed("📌 Sticky", s["text"]))
            s["last"] = new.id
            store.save("sticky")
        except discord.HTTPException:
            pass

    # ================= suggestions =================
    @sug_g.command(name="add", description="Submit a suggestion.")
    async def sug_add(self, itx: discord.Interaction, suggestion: str):
        g = store.guild("suggestions", itx.guild.id)
        g.setdefault("items", {})
        g["counter"] = g.get("counter", 0) + 1
        sid = g["counter"]
        cid = g.get("channel")
        ch = itx.guild.get_channel(cid) if cid else itx.channel
        msg = await ch.send(embed=checks.embed(
            f"💡 Suggestion #{sid}", f"{suggestion}\n\n— {itx.user.mention}"))
        for e in ("👍", "👎"):
            await msg.add_reaction(e)
        g["items"][str(sid)] = {"text": suggestion, "author": itx.user.id,
                                "msg": msg.id, "channel": ch.id, "status": "pending"}
        store.save("suggestions")
        await itx.response.send_message(f"✅ Suggestion #{sid} submitted.", ephemeral=True)

    @sug_g.command(name="channel", description="Set the suggestions channel.")
    @app_commands.checks.has_permissions(administrator=True)
    async def sug_channel(self, itx: discord.Interaction, channel: discord.TextChannel):
        store.guild("suggestions", itx.guild.id)["channel"] = channel.id
        store.save("suggestions")
        await itx.response.send_message(f"✅ Suggestions → {channel.mention}", ephemeral=True)

    @sug_g.command(name="status", description="Update a suggestion's status.")
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.choices(status=[
        app_commands.Choice(name="Approved", value="approved"),
        app_commands.Choice(name="Denied", value="denied"),
        app_commands.Choice(name="Implemented", value="implemented"),
        app_commands.Choice(name="Considering", value="considering")])
    async def sug_status(self, itx: discord.Interaction, id: int, status: str, note: str = ""):
        g = store.guild("suggestions", itx.guild.id)
        item = g.get("items", {}).get(str(id))
        if not item:
            return await itx.response.send_message("Suggestion not found.", ephemeral=True)
        item["status"] = status
        store.save("suggestions")
        color = {"approved": checks.OK, "denied": checks.BAD}.get(status, checks.WARN)
        await itx.response.send_message(embed=checks.embed(
            f"Suggestion #{id} — {status.title()}", f"{item['text']}\n\n{note}", color))

    @sug_g.command(name="delete", description="Delete a suggestion.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def sug_delete(self, itx: discord.Interaction, id: int):
        g = store.guild("suggestions", itx.guild.id)
        g.get("items", {}).pop(str(id), None)
        store.save("suggestions")
        await itx.response.send_message(f"🗑️ Suggestion #{id} deleted.", ephemeral=True)


async def setup(bot):
    await bot.add_cog(AfkReminders(bot))
