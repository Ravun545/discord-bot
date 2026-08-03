"""Giveaway system with a join button."""
import asyncio
import random
import time

import discord
from discord import app_commands
from discord.ext import commands

from core import checks, store

FILE = "giveaways"


def parse_duration(text: str) -> int:
    import re
    total = 0
    for v, u in re.findall(r"(\d+)\s*([smhdw])", text.lower()):
        total += int(v) * {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[u]
    return total


class JoinView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Join 🎉", style=discord.ButtonStyle.success, custom_id="gw:join")
    async def join(self, itx: discord.Interaction, _):
        g = store.guild(FILE, itx.guild.id).setdefault("active", {})
        gw = g.get(str(itx.message.id))
        if not gw:
            return await itx.response.send_message("This giveaway has ended.", ephemeral=True)
        if itx.user.id in gw["entries"]:
            gw["entries"].remove(itx.user.id)
            store.save(FILE)
            return await itx.response.send_message("You left the giveaway.", ephemeral=True)
        gw["entries"].append(itx.user.id)
        store.save(FILE)
        await itx.response.send_message(f"✅ Entered! ({len(gw['entries'])} total)", ephemeral=True)


class Giveaways(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        bot.add_view(JoinView())

    group = app_commands.Group(name="giveaway", description="Giveaways")

    @group.command(name="start", description="Start a giveaway.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def start(self, itx: discord.Interaction, prize: str, duration: str,
                    winners: app_commands.Range[int, 1, 20] = 1, channel: discord.TextChannel = None):
        secs = parse_duration(duration)
        if secs <= 0:
            return await itx.response.send_message("Duration like `1h`, `30m`, `2d`.", ephemeral=True)
        ch = channel or itx.channel
        ends = int(time.time() + secs)
        e = checks.embed("🎉 GIVEAWAY 🎉",
                         f"**Prize:** {prize}\n**Winners:** {winners}\n"
                         f"**Ends:** <t:{ends}:R>\n**Host:** {itx.user.mention}", checks.OK)
        msg = await ch.send(embed=e, view=JoinView())
        store.guild(FILE, itx.guild.id).setdefault("active", {})[str(msg.id)] = {
            "prize": prize, "winners": winners, "ends": ends, "entries": [],
            "channel": ch.id, "host": itx.user.id}
        store.save(FILE)
        await itx.response.send_message(f"✅ Giveaway started in {ch.mention}", ephemeral=True)
        await asyncio.sleep(secs)
        await self._end(itx.guild, str(msg.id))

    async def _end(self, guild, msg_id):
        g = store.guild(FILE, guild.id).setdefault("active", {})
        gw = g.pop(msg_id, None)
        store.save(FILE)
        if not gw:
            return
        ch = guild.get_channel(gw["channel"])
        if not ch:
            return
        if not gw["entries"]:
            return await ch.send(embed=checks.embed("🎉 Giveaway ended", f"**{gw['prize']}** — no entries 😢", checks.BAD))
        winners = random.sample(gw["entries"], min(gw["winners"], len(gw["entries"])))
        await ch.send(embed=checks.embed(
            "🎉 Giveaway ended",
            f"**Prize:** {gw['prize']}\n**Winners:** " + ", ".join(f"<@{w}>" for w in winners), checks.OK))

    @group.command(name="end", description="End a giveaway now (message ID).")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def end(self, itx: discord.Interaction, message_id: str):
        await self._end(itx.guild, message_id)
        await itx.response.send_message("✅ Ended.", ephemeral=True)

    @group.command(name="reroll", description="Reroll a finished giveaway from its entries.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def reroll(self, itx: discord.Interaction, message_id: str, winners: int = 1):
        gw = store.guild(FILE, itx.guild.id).get("active", {}).get(message_id)
        if not gw or not gw["entries"]:
            return await itx.response.send_message("No entries stored for that giveaway.", ephemeral=True)
        picks = random.sample(gw["entries"], min(winners, len(gw["entries"])))
        await itx.response.send_message(embed=checks.embed(
            "🔁 Reroll", "New winner(s): " + ", ".join(f"<@{p}>" for p in picks), checks.OK))

    @group.command(name="edit", description="Edit a running giveaway's prize or winner count.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def edit(self, itx: discord.Interaction, message_id: str, prize: str = None, winners: int = None):
        gw = store.guild(FILE, itx.guild.id).get("active", {}).get(message_id)
        if not gw:
            return await itx.response.send_message("Giveaway not found.", ephemeral=True)
        if prize:
            gw["prize"] = prize
        if winners:
            gw["winners"] = winners
        store.save(FILE)
        await itx.response.send_message("✏️ Updated.", ephemeral=True)

    @group.command(name="list", description="List running giveaways.")
    async def list_gw(self, itx: discord.Interaction):
        g = store.guild(FILE, itx.guild.id).get("active", {})
        body = "\n".join(f"`{mid}` **{d['prize']}** — ends <t:{d['ends']}:R> ({len(d['entries'])} entries)"
                         for mid, d in g.items()) or "None running."
        await itx.response.send_message(embed=checks.embed("🎁 Giveaways", body))


async def setup(bot):
    await bot.add_cog(Giveaways(bot))
