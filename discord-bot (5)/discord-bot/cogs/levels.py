"""XP / leveling system with weekly XP tracking."""
import math
import random
import time

import discord
from discord import app_commands
from discord.ext import commands

from core import checks, store

FILE = "levels"


def xp_for_level(level: int) -> int:
    return 5 * level ** 2 + 50 * level + 100


def level_from_xp(xp: int) -> int:
    lvl, total = 0, 0
    while total + xp_for_level(lvl) <= xp:
        total += xp_for_level(lvl)
        lvl += 1
    return lvl


def rec(guild_id, user_id) -> dict:
    g = store.guild(FILE, guild_id)
    u = g.setdefault("users", {}).setdefault(str(user_id), {})
    u.setdefault("xp", 0)
    u.setdefault("weekly", 0)
    u.setdefault("last", 0)
    return u


class Levels(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    group = app_commands.Group(name="level", description="XP and leveling")

    @commands.Cog.listener()
    async def on_message(self, msg: discord.Message):
        if msg.author.bot or not msg.guild:
            return
        u = rec(msg.guild.id, msg.author.id)
        if time.time() - u["last"] < 60:
            return
        u["last"] = time.time()
        before = level_from_xp(u["xp"])
        gain = random.randint(15, 25)
        u["xp"] += gain
        u["weekly"] += gain
        store.save(FILE)
        after = level_from_xp(u["xp"])
        if after > before:
            try:
                await msg.channel.send(embed=checks.embed(
                    "🎉 Level Up!", f"{msg.author.mention} reached level **{after}**!", checks.OK))
            except discord.HTTPException:
                pass

    @app_commands.command(description="Show your level and rank.")
    async def rank(self, itx: discord.Interaction, user: discord.Member = None):
        user = user or itx.user
        u = rec(itx.guild.id, user.id)
        lvl = level_from_xp(u["xp"])
        need = xp_for_level(lvl)
        have = u["xp"] - sum(xp_for_level(i) for i in range(lvl))
        bar_len = int(have / need * 15)
        e = checks.embed(f"📈 {user.display_name}",
                         f"**Level:** {lvl}\n**XP:** {u['xp']}\n"
                         f"`{'█'*bar_len}{'░'*(15-bar_len)}` {have}/{need}")
        e.set_thumbnail(url=user.display_avatar.url)
        await itx.response.send_message(embed=e)

    @group.command(name="leaderboard", description="XP leaderboard.")
    async def leaderboard(self, itx: discord.Interaction):
        users = store.guild(FILE, itx.guild.id).get("users", {})
        rows = sorted(users.items(), key=lambda kv: kv[1].get("xp", 0), reverse=True)[:10]
        body = "\n".join(f"`#{i+1}` <@{uid}> — level {level_from_xp(d['xp'])} ({d['xp']} xp)"
                         for i, (uid, d) in enumerate(rows)) or "No data yet."
        await itx.response.send_message(embed=checks.embed("🏆 XP Leaderboard", body))

    @group.command(name="weeklyxp", description="Weekly XP leaderboard.")
    async def weeklyxp(self, itx: discord.Interaction):
        users = store.guild(FILE, itx.guild.id).get("users", {})
        rows = sorted(users.items(), key=lambda kv: kv[1].get("weekly", 0), reverse=True)[:10]
        body = "\n".join(f"`#{i+1}` <@{uid}> — {d.get('weekly',0)} xp"
                         for i, (uid, d) in enumerate(rows)) or "No data yet."
        await itx.response.send_message(embed=checks.embed("📅 Weekly XP", body))

    @group.command(name="givexp", description="Give XP to a member.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def givexp(self, itx: discord.Interaction, user: discord.Member, amount: int):
        u = rec(itx.guild.id, user.id)
        u["xp"] += amount
        u["weekly"] += amount
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed(
            "➕ XP", f"{user.mention} +{amount} XP (level {level_from_xp(u['xp'])})", checks.OK))

    @group.command(name="removexp", description="Remove XP from a member.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def removexp(self, itx: discord.Interaction, user: discord.Member, amount: int):
        u = rec(itx.guild.id, user.id)
        u["xp"] = max(0, u["xp"] - amount)
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed(
            "➖ XP", f"{user.mention} -{amount} XP (level {level_from_xp(u['xp'])})", checks.WARN))

    @group.command(name="xpforlevel", description="How much total XP a level needs.")
    async def xpforlevel_cmd(self, itx: discord.Interaction, level: app_commands.Range[int, 0, 500]):
        total = sum(xp_for_level(i) for i in range(level))
        await itx.response.send_message(embed=checks.embed(
            "📐 XP required", f"Level **{level}** requires **{total:,}** total XP."))


async def setup(bot):
    await bot.add_cog(Levels(bot))
