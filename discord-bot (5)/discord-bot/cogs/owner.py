"""
Owner-only: system control, DM relay, control center, and the secret codes.

SECRET CODES
------------
/code use darin
    • Anyone can use it. Grants 1,000,000 coins. Usable once every 5 days.

/code use <private codes>
    • Only the user configured in SPECIAL_USER (default: d4r1n29) may use these.
      Those give the ability to run:
          .give @user <amount>    (also /give-admin)
          .remove @user <amount>  (also /remove-admin)
"""
import os
import sys
import time

import discord
from discord import app_commands
from discord.ext import commands

from core import checks, economy as eco, store

PUBLIC_CODE = "darin"
PUBLIC_CODE_REWARD = 1_000_000
PUBLIC_CODE_COOLDOWN = 5 * 86400  # 5 days

# The two extra codes only the special user may redeem.
PRIVATE_CODES = {
    "d4r1n29-give": "give",
    "d4r1n29-remove": "remove",
}


class Owner(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.dm_relay_target = None  # channel id for incoming DM relay

    admin_g = app_commands.Group(name="admin", description="Restricted admin tools")

    code_g = app_commands.Group(name="code", description="Redeem secret codes")
    sys_g = app_commands.Group(name="system", description="Bot system control (owner only)")

    # ================= codes =================
    @code_g.command(name="use", description="Redeem a secret code.")
    async def code_use(self, itx: discord.Interaction, code: str):
        c = code.strip().lower()
        a = eco.acc(itx.user.id)

        if c == PUBLIC_CODE:
            last = a["codes"].get(PUBLIC_CODE, 0)
            left = (last + PUBLIC_CODE_COOLDOWN) - time.time()
            if left > 0:
                return await itx.response.send_message(
                    f"⏳ You can use code `{PUBLIC_CODE}` again in **{eco.fmt_time(left)}**.", ephemeral=True)
            a["codes"][PUBLIC_CODE] = time.time()
            eco.add(itx.user.id, PUBLIC_CODE_REWARD)
            return await itx.response.send_message(embed=checks.embed(
                "🎟️ Code redeemed!",
                f"Code `{PUBLIC_CODE}` gave you **{eco.money(PUBLIC_CODE_REWARD)}**!\n"
                "Usable again in 5 days.", checks.OK))

        if c in PRIVATE_CODES:
            if not checks.is_special(itx.user):
                return await itx.response.send_message("🚫 This code isn't for you.", ephemeral=True)
            perms = store.user("code_perms", itx.user.id)
            perms[PRIVATE_CODES[c]] = True
            store.save("code_perms")
            return await itx.response.send_message(embed=checks.embed(
                "🔓 Private code accepted",
                f"You unlocked the **{PRIVATE_CODES[c]}** power.\n"
                f"Use `.{PRIVATE_CODES[c]} @user <amount>` or "
                f"`/{PRIVATE_CODES[c]}-admin`.", checks.OK), ephemeral=True)

        await itx.response.send_message("❌ Invalid code.", ephemeral=True)

    def _can_admin_money(self, user: discord.abc.User) -> bool:
        if user.id == checks.owner_id():
            return True
        if not checks.is_special(user):
            return False
        return True

    @admin_g.command(name="give-admin", description="[Restricted] Add money to a user out of thin air.")
    async def give_admin(self, itx: discord.Interaction, user: discord.Member, amount: int):
        if not self._can_admin_money(itx.user):
            return await itx.response.send_message("🚫 You don't have permission.", ephemeral=True)
        eco.add(user.id, amount)
        await itx.response.send_message(embed=checks.embed(
            "💰 Money granted", f"{user.mention} received **{eco.money(amount)}**\n"
                                f"New balance: {eco.money(eco.balance(user.id))}", checks.OK))

    @admin_g.command(name="remove-admin", description="[Restricted] Remove money from a user.")
    async def remove_admin(self, itx: discord.Interaction, user: discord.Member, amount: int):
        if not self._can_admin_money(itx.user):
            return await itx.response.send_message("🚫 You don't have permission.", ephemeral=True)
        eco.add(user.id, -abs(amount))
        await itx.response.send_message(embed=checks.embed(
            "💸 Money removed", f"{user.mention} lost **{eco.money(abs(amount))}**\n"
                                f"New balance: {eco.money(eco.balance(user.id))}", checks.BAD))

    # ---- prefix versions: .give @user 1000 / .remove @user 1000 ----
    @commands.command(name="give")
    async def prefix_give(self, ctx: commands.Context, member: discord.Member, amount: int):
        if not self._can_admin_money(ctx.author):
            return await ctx.reply("🚫 You don't have permission.")
        eco.add(member.id, amount)
        await ctx.reply(embed=checks.embed(
            "💰 Money granted", f"{member.mention} +**{eco.money(amount)}** "
                                f"(now {eco.money(eco.balance(member.id))})", checks.OK))

    @commands.command(name="remove")
    async def prefix_remove(self, ctx: commands.Context, member: discord.Member, amount: int):
        if not self._can_admin_money(ctx.author):
            return await ctx.reply("🚫 You don't have permission.")
        eco.add(member.id, -abs(amount))
        await ctx.reply(embed=checks.embed(
            "💸 Money removed", f"{member.mention} -**{eco.money(abs(amount))}** "
                                f"(now {eco.money(eco.balance(member.id))})", checks.BAD))

    # ================= DM relay =================
    @app_commands.command(name="dm", description="DM a user anonymously; their replies are forwarded to you.")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def dm(self, itx: discord.Interaction, user: discord.Member, message: str):
        try:
            await user.send(embed=checks.embed(f"📨 Message from {itx.guild.name}", message))
        except discord.HTTPException:
            return await itx.response.send_message("❌ Couldn't DM that user.", ephemeral=True)
        d = store.load("dm_relay", {})
        d[str(user.id)] = {"to": itx.user.id, "guild": itx.guild.id}
        store.save("dm_relay")
        await itx.response.send_message(
            embed=checks.embed("✅ DM sent", f"To {user.mention}:\n> {message}\n\n"
                                            "Their replies will be forwarded to your DMs.", checks.OK),
            ephemeral=True)

    @commands.Cog.listener()
    async def on_message(self, msg: discord.Message):
        # forward DMs sent to the bot back to whoever initiated the relay
        if msg.guild or msg.author.bot:
            return
        d = store.load("dm_relay", {})
        entry = d.get(str(msg.author.id))
        targets = set()
        if entry:
            targets.add(entry["to"])
        if checks.owner_id():
            targets.add(checks.owner_id())
        for tid in targets:
            u = self.bot.get_user(tid)
            if not u:
                continue
            try:
                e = checks.embed(f"📩 DM from {msg.author}", msg.content or "*no text*")
                e.set_thumbnail(url=msg.author.display_avatar.url)
                e.set_footer(text=f"User ID: {msg.author.id}")
                await u.send(embed=e)
            except discord.HTTPException:
                pass

    @admin_g.command(name="dmreply", description="Reply to a user who DM'd the bot.")
    @checks.is_owner()
    async def dmreply(self, itx: discord.Interaction, user_id: str, message: str):
        u = self.bot.get_user(int(user_id)) or await self.bot.fetch_user(int(user_id))
        try:
            await u.send(embed=checks.embed("📨 Reply", message))
            await itx.response.send_message("✅ Sent.", ephemeral=True)
        except discord.HTTPException:
            await itx.response.send_message("❌ Couldn't DM them.", ephemeral=True)

    # ================= system =================
    @sys_g.command(name="restart", description="Restart the bot process.")
    @checks.is_owner()
    async def restart(self, itx: discord.Interaction):
        await itx.response.send_message("♻️ Restarting…")
        await self.bot.close()
        os.execv(sys.executable, [sys.executable] + sys.argv)

    @sys_g.command(name="shutdown", description="Shut the bot down.")
    @checks.is_owner()
    async def shutdown(self, itx: discord.Interaction):
        await itx.response.send_message("🛑 Shutting down…")
        await self.bot.close()

    @sys_g.command(name="wake", description="Wake the bot / set it back online.")
    @checks.is_owner()
    async def wake(self, itx: discord.Interaction):
        await self.bot.change_presence(status=discord.Status.online,
                                       activity=discord.Activity(type=discord.ActivityType.watching, name="/help"))
        await itx.response.send_message("☀️ Bot is awake.", ephemeral=True)

    @sys_g.command(name="sync", description="Re-sync slash commands.")
    @checks.is_owner()
    async def sync(self, itx: discord.Interaction, global_sync: bool = False):
        await itx.response.defer(ephemeral=True)
        if global_sync:
            n = await self.bot.tree.sync()
        else:
            self.bot.tree.copy_global_to(guild=itx.guild)
            n = await self.bot.tree.sync(guild=itx.guild)
        await itx.followup.send(f"✅ Synced **{len(n)}** commands.", ephemeral=True)

    @app_commands.command(name="controlcenter", description="Owner control center overview.")
    @checks.is_owner()
    async def controlcenter(self, itx: discord.Interaction):
        e = checks.embed("🎛️ Control Center")
        e.add_field(name="Servers", value=len(self.bot.guilds))
        e.add_field(name="Users", value=sum(g.member_count or 0 for g in self.bot.guilds))
        e.add_field(name="Latency", value=checks.latency_ms(self.bot))
        e.add_field(name="Uptime", value=f"<t:{int(self.bot.start_time.timestamp())}:R>")
        e.add_field(name="Cogs", value=len(self.bot.cogs))
        e.add_field(name="Commands", value=len(self.bot.tree.get_commands()))
        e.description = ("`/system restart` `/system shutdown` `/system wake` `/system sync`\n"
                         "`/key generate` `/script list` `/give-admin` `/remove-admin`")
        await itx.response.send_message(embed=e, ephemeral=True)

    @admin_g.command(name="commandtoggle", description="Enable/disable a command in this server.")
    @app_commands.checks.has_permissions(administrator=True)
    async def commandtoggle(self, itx: discord.Interaction, command: str, enabled: bool):
        g = store.guild("cmd_toggle", itx.guild.id)
        g[command.lower()] = enabled
        store.save("cmd_toggle")
        await itx.response.send_message(
            f"{'✅ Enabled' if enabled else '🚫 Disabled'} `/{command}`", ephemeral=True)

    @admin_g.command(name="commandview", description="View disabled commands.")
    async def commandview(self, itx: discord.Interaction):
        g = store.guild("cmd_toggle", itx.guild.id)
        off = [c for c, v in g.items() if not v]
        await itx.response.send_message(embed=checks.embed(
            "🔧 Disabled commands", "\n".join(f"`/{c}`" for c in off) or "None."), ephemeral=True)


async def setup(bot):
    await bot.add_cog(Owner(bot))
