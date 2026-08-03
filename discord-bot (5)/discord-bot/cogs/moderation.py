import datetime

import discord
from discord import app_commands
from discord.ext import commands

from core import checks, store

FILE = "moderation"


class Moderation(commands.Cog):
    """Ban / kick / mute / warn / purge / lock / slowmode / snipe / jail."""

    def __init__(self, bot):
        self.bot = bot
        self.snipes: dict[int, discord.Message] = {}
        self.editsnipes: dict[int, tuple[str, str]] = {}

    mod_g = app_commands.Group(name="mod", description="Extra moderation tools")

    # ---------- listeners for snipe ----------
    @commands.Cog.listener()
    async def on_message_delete(self, msg: discord.Message):
        if not msg.author.bot and msg.guild:
            self.snipes[msg.channel.id] = msg

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message):
        if not before.author.bot and before.guild:
            self.editsnipes[before.channel.id] = (before.content, after.content)

    # ---------- helpers ----------
    def _warns(self, guild_id: int, user_id: int) -> list:
        g = store.guild(FILE, guild_id)
        return g.setdefault("warns", {}).setdefault(str(user_id), [])

    async def _log(self, guild: discord.Guild, text: str):
        cfg = store.guild("config", guild.id)
        cid = cfg.get("mod_log")
        if cid and (ch := guild.get_channel(cid)):
            try:
                await ch.send(embed=checks.embed("Mod Log", text, checks.WARN))
            except discord.HTTPException:
                pass

    # ---------- commands ----------
    @app_commands.command(description="Ban a member.")
    @app_commands.describe(user="Who to ban", reason="Why", days="Days of messages to delete (0-7)")
    @app_commands.checks.has_permissions(ban_members=True)
    async def ban(self, itx: discord.Interaction, user: discord.User, reason: str = "No reason", days: int = 0):
        await itx.guild.ban(user, reason=f"{itx.user}: {reason}", delete_message_days=max(0, min(7, days)))
        await itx.response.send_message(embed=checks.embed("🔨 Banned", f"{user.mention} — {reason}", checks.BAD))
        await self._log(itx.guild, f"{itx.user.mention} banned {user.mention}: {reason}")

    @mod_g.command(description="Unban a user by ID.")
    @app_commands.checks.has_permissions(ban_members=True)
    async def unban(self, itx: discord.Interaction, user_id: str, reason: str = "No reason"):
        u = discord.Object(id=int(user_id))
        await itx.guild.unban(u, reason=reason)
        await itx.response.send_message(embed=checks.embed("♻️ Unbanned", f"`{user_id}` — {reason}", checks.OK))

    @mod_g.command(description="Ban then immediately unban (deletes recent messages).")
    @app_commands.checks.has_permissions(ban_members=True)
    async def softban(self, itx: discord.Interaction, user: discord.Member, reason: str = "No reason"):
        await itx.guild.ban(user, reason=reason, delete_message_days=1)
        await itx.guild.unban(user, reason="softban")
        await itx.response.send_message(embed=checks.embed("🧹 Softbanned", user.mention, checks.WARN))

    @mod_g.command(description="Temporarily ban a member (minutes).")
    @app_commands.checks.has_permissions(ban_members=True)
    async def tempban(self, itx: discord.Interaction, user: discord.Member, minutes: int, reason: str = "No reason"):
        await itx.guild.ban(user, reason=reason)
        g = store.guild(FILE, itx.guild.id)
        until = (discord.utils.utcnow() + datetime.timedelta(minutes=minutes)).timestamp()
        g.setdefault("tempbans", {})[str(user.id)] = until
        store.save(FILE)
        await itx.response.send_message(
            embed=checks.embed("⏲️ Tempbanned", f"{user.mention} for {minutes}m", checks.BAD))

    @app_commands.command(description="Kick a member.")
    @app_commands.checks.has_permissions(kick_members=True)
    async def kick(self, itx: discord.Interaction, user: discord.Member, reason: str = "No reason"):
        await user.kick(reason=f"{itx.user}: {reason}")
        await itx.response.send_message(embed=checks.embed("👢 Kicked", f"{user.mention} — {reason}", checks.WARN))
        await self._log(itx.guild, f"{itx.user.mention} kicked {user.mention}: {reason}")

    @app_commands.command(description="Timeout (mute) a member for X minutes.")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def mute(self, itx: discord.Interaction, user: discord.Member, minutes: int = 10, reason: str = "No reason"):
        await user.timeout(datetime.timedelta(minutes=minutes), reason=reason)
        await itx.response.send_message(
            embed=checks.embed("🔇 Muted", f"{user.mention} for {minutes} minutes — {reason}", checks.WARN))

    @mod_g.command(name="tempmute", description="Alias of /mute with a duration in minutes.")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def tempmute(self, itx: discord.Interaction, user: discord.Member, minutes: int, reason: str = "No reason"):
        await user.timeout(datetime.timedelta(minutes=minutes), reason=reason)
        await itx.response.send_message(embed=checks.embed("🔇 Tempmuted", f"{user.mention} {minutes}m", checks.WARN))

    @app_commands.command(description="Remove a member's timeout.")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def unmute(self, itx: discord.Interaction, user: discord.Member):
        await user.timeout(None)
        await itx.response.send_message(embed=checks.embed("🔊 Unmuted", user.mention, checks.OK))

    @app_commands.command(description="Warn a member.")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def warn(self, itx: discord.Interaction, user: discord.Member, reason: str):
        w = self._warns(itx.guild.id, user.id)
        w.append({"by": itx.user.id, "reason": reason, "at": discord.utils.utcnow().isoformat()})
        store.save(FILE)
        try:
            await user.send(f"⚠️ You were warned in **{itx.guild.name}**: {reason}")
        except discord.HTTPException:
            pass
        await itx.response.send_message(
            embed=checks.embed("⚠️ Warned", f"{user.mention} — {reason}\nTotal warns: **{len(w)}**", checks.WARN))

    @mod_g.command(description="List a member's warnings.")
    async def warns(self, itx: discord.Interaction, user: discord.Member):
        w = self._warns(itx.guild.id, user.id)
        if not w:
            return await itx.response.send_message(f"{user.mention} has no warnings.", ephemeral=True)
        body = "\n".join(f"`{i+1}.` {x['reason']} — <@{x['by']}>" for i, x in enumerate(w[:20]))
        await itx.response.send_message(embed=checks.embed(f"Warnings — {user}", body, checks.WARN))

    @mod_g.command(description="Clear all warnings for a member.")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def clearwarns(self, itx: discord.Interaction, user: discord.Member):
        store.guild(FILE, itx.guild.id).setdefault("warns", {})[str(user.id)] = []
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed("🧽 Cleared", f"Warnings reset for {user.mention}", checks.OK))

    @app_commands.command(description="Bulk delete messages.")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def purge(self, itx: discord.Interaction, amount: app_commands.Range[int, 1, 100],
                    user: discord.Member = None):
        await itx.response.defer(ephemeral=True)
        check = (lambda m: m.author.id == user.id) if user else None
        deleted = await itx.channel.purge(limit=amount, check=check)
        await itx.followup.send(f"🧹 Deleted **{len(deleted)}** messages.", ephemeral=True)

    @app_commands.command(description="Lock the current channel.")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def lock(self, itx: discord.Interaction, reason: str = "Locked by staff"):
        await itx.channel.set_permissions(itx.guild.default_role, send_messages=False)
        await itx.response.send_message(embed=checks.embed("🔒 Locked", reason, checks.BAD))

    @app_commands.command(description="Unlock the current channel.")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def unlock(self, itx: discord.Interaction):
        await itx.channel.set_permissions(itx.guild.default_role, send_messages=None)
        await itx.response.send_message(embed=checks.embed("🔓 Unlocked", "Channel reopened.", checks.OK))

    @mod_g.command(description="Lock every text channel in the server.")
    @app_commands.checks.has_permissions(administrator=True)
    async def lockdown(self, itx: discord.Interaction):
        await itx.response.defer()
        n = 0
        for ch in itx.guild.text_channels:
            try:
                await ch.set_permissions(itx.guild.default_role, send_messages=False)
                n += 1
            except discord.HTTPException:
                pass
        await itx.followup.send(embed=checks.embed("🚨 Lockdown", f"Locked {n} channels.", checks.BAD))

    @mod_g.command(description="Lift a server-wide lockdown.")
    @app_commands.checks.has_permissions(administrator=True)
    async def unlockdown(self, itx: discord.Interaction):
        await itx.response.defer()
        n = 0
        for ch in itx.guild.text_channels:
            try:
                await ch.set_permissions(itx.guild.default_role, send_messages=None)
                n += 1
            except discord.HTTPException:
                pass
        await itx.followup.send(embed=checks.embed("✅ Lockdown lifted", f"Unlocked {n} channels.", checks.OK))

    @app_commands.command(description="Set channel slowmode in seconds.")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def slowmode(self, itx: discord.Interaction, seconds: app_commands.Range[int, 0, 21600]):
        await itx.channel.edit(slowmode_delay=seconds)
        await itx.response.send_message(embed=checks.embed("🐌 Slowmode", f"Set to **{seconds}s**", checks.OK))

    @mod_g.command(description="Hide this channel from @everyone.")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def hidechannel(self, itx: discord.Interaction):
        await itx.channel.set_permissions(itx.guild.default_role, view_channel=False)
        await itx.response.send_message("🙈 Channel hidden.", ephemeral=True)

    @mod_g.command(description="Show this channel to @everyone.")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def showchannel(self, itx: discord.Interaction):
        await itx.channel.set_permissions(itx.guild.default_role, view_channel=None)
        await itx.response.send_message("👀 Channel visible.", ephemeral=True)

    @mod_g.command(description="Change a member's nickname.")
    @app_commands.checks.has_permissions(manage_nicknames=True)
    async def nick(self, itx: discord.Interaction, user: discord.Member, nickname: str):
        await user.edit(nick=nickname)
        await itx.response.send_message(embed=checks.embed("✏️ Nickname", f"{user.mention} → **{nickname}**", checks.OK))

    @mod_g.command(description="Reset a member's nickname.")
    @app_commands.checks.has_permissions(manage_nicknames=True)
    async def resetnick(self, itx: discord.Interaction, user: discord.Member):
        await user.edit(nick=None)
        await itx.response.send_message(embed=checks.embed("✏️ Nickname reset", user.mention, checks.OK))

    @mod_g.command(description="Give a member the jail role.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def jail(self, itx: discord.Interaction, user: discord.Member, reason: str = "No reason"):
        role = discord.utils.get(itx.guild.roles, name="Jailed")
        if role is None:
            role = await itx.guild.create_role(name="Jailed", reason="jail system")
            for ch in itx.guild.channels:
                try:
                    await ch.set_permissions(role, send_messages=False, speak=False)
                except discord.HTTPException:
                    pass
        await user.add_roles(role, reason=reason)
        await itx.response.send_message(embed=checks.embed("🚔 Jailed", f"{user.mention} — {reason}", checks.BAD))

    @mod_g.command(description="Remove the jail role.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def unjail(self, itx: discord.Interaction, user: discord.Member):
        role = discord.utils.get(itx.guild.roles, name="Jailed")
        if role:
            await user.remove_roles(role)
        await itx.response.send_message(embed=checks.embed("🕊️ Unjailed", user.mention, checks.OK))

    @mod_g.command(description="Show the last deleted message here.")
    async def snipe(self, itx: discord.Interaction):
        m = self.snipes.get(itx.channel.id)
        if not m:
            return await itx.response.send_message("Nothing to snipe.", ephemeral=True)
        e = checks.embed(f"Sniped — {m.author}", m.content or "*no text*")
        e.set_thumbnail(url=m.author.display_avatar.url)
        await itx.response.send_message(embed=e)

    @mod_g.command(description="Show the last edited message here.")
    async def editsnipe(self, itx: discord.Interaction):
        pair = self.editsnipes.get(itx.channel.id)
        if not pair:
            return await itx.response.send_message("Nothing to snipe.", ephemeral=True)
        await itx.response.send_message(
            embed=checks.embed("Edit sniped", f"**Before:** {pair[0]}\n**After:** {pair[1]}"))

    @mod_g.command(description="Joke ban message (does nothing real).")
    async def fakeban(self, itx: discord.Interaction, user: discord.Member):
        await itx.response.send_message(f"🔨 **{user}** has been banned from the server.")

    @mod_g.command(description="Joke mute message (does nothing real).")
    async def fakemute(self, itx: discord.Interaction, user: discord.Member):
        await itx.response.send_message(f"🔇 **{user}** has been muted.")


async def setup(bot):
    await bot.add_cog(Moderation(bot))
