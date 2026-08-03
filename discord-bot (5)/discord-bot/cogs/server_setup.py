"""Welcome system, autorole, anti-swear, embeds builder, server config, status rotation."""
import re

import discord
from discord import app_commands
from discord.ext import commands

from core import checks, store

FILE = "config"

DEFAULT_BADWORDS = ["badword1", "badword2"]  # edit with /antiswear add


def cfg(guild_id: int) -> dict:
    g = store.guild(FILE, guild_id)
    g.setdefault("welcome", {})
    g.setdefault("autorole", None)
    g.setdefault("antiswear", {"enabled": False, "words": list(DEFAULT_BADWORDS),
                               "exempt_roles": [], "exempt_channels": []})
    g.setdefault("autonick", None)
    g.setdefault("statuses", [])
    return g


class ServerSetup(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    welcome_g = app_commands.Group(name="welcome", description="Welcome system & autorole")

    antiswear_g = app_commands.Group(name="antiswear", description="Anti-swear filter")
    embed_g = app_commands.Group(name="embed", description="Embed builder")
    setup_g = app_commands.Group(name="setup", description="Server setup")

    # ================= welcome =================
    @welcome_g.command(description="Set the welcome message. Use {user} {server} {count}.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def setwelcome(self, itx: discord.Interaction, message: str):
        cfg(itx.guild.id)["welcome"]["message"] = message
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed("👋 Welcome message set", message, checks.OK))

    @welcome_g.command(description="Set the welcome image URL.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def setwelcomeimage(self, itx: discord.Interaction, image_url: str):
        cfg(itx.guild.id)["welcome"]["image"] = image_url
        store.save(FILE)
        await itx.response.send_message("🖼️ Welcome image set.", ephemeral=True)

    @welcome_g.command(description="Set the welcome channel.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def setwelcomechannel(self, itx: discord.Interaction, channel: discord.TextChannel):
        cfg(itx.guild.id)["welcome"]["channel"] = channel.id
        store.save(FILE)
        await itx.response.send_message(f"✅ Welcome channel → {channel.mention}", ephemeral=True)

    @welcome_g.command(description="Preview the welcome message.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def testwelcome(self, itx: discord.Interaction):
        await itx.response.send_message(embed=self._welcome_embed(itx.user), ephemeral=True)

    def _welcome_embed(self, member: discord.Member) -> discord.Embed:
        w = cfg(member.guild.id)["welcome"]
        msg = (w.get("message") or "Welcome {user} to **{server}**! You are member #{count}.") \
            .replace("{user}", member.mention).replace("{server}", member.guild.name) \
            .replace("{count}", str(member.guild.member_count))
        e = checks.embed("👋 Welcome!", msg, checks.OK)
        e.set_thumbnail(url=member.display_avatar.url)
        if w.get("image"):
            e.set_image(url=w["image"])
        return e

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        c = cfg(member.guild.id)
        w = c["welcome"]
        if w.get("channel") and (ch := member.guild.get_channel(w["channel"])):
            try:
                await ch.send(embed=self._welcome_embed(member))
            except discord.HTTPException:
                pass
        if c.get("autorole") and (role := member.guild.get_role(c["autorole"])):
            try:
                await member.add_roles(role, reason="autorole")
            except discord.HTTPException:
                pass
        if c.get("autonick"):
            try:
                await member.edit(nick=c["autonick"].replace("{user}", member.name)[:32])
            except discord.HTTPException:
                pass

    @welcome_g.command(description="Set a role automatically given to new members.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def autorole(self, itx: discord.Interaction, role: discord.Role = None):
        cfg(itx.guild.id)["autorole"] = role.id if role else None
        store.save(FILE)
        await itx.response.send_message(
            f"✅ Autorole {'→ ' + role.mention if role else 'disabled'}", ephemeral=True)

    # ================= anti-swear =================
    @antiswear_g.command(name="toggle", description="Enable/disable the swear filter.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def as_toggle(self, itx: discord.Interaction, enabled: bool):
        cfg(itx.guild.id)["antiswear"]["enabled"] = enabled
        store.save(FILE)
        await itx.response.send_message(f"🧼 Anti-swear **{'enabled' if enabled else 'disabled'}**.", ephemeral=True)

    @antiswear_g.command(name="config", description="View / set the filtered word list.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def as_config(self, itx: discord.Interaction, words: str = None):
        a = cfg(itx.guild.id)["antiswear"]
        if words:
            a["words"] = [w.strip().lower() for w in words.split(",") if w.strip()]
            store.save(FILE)
        await itx.response.send_message(embed=checks.embed(
            "🧼 Anti-swear config",
            f"Enabled: **{a['enabled']}**\nWords: **{len(a['words'])}**\n"
            f"Exempt roles: {len(a['exempt_roles'])}\nExempt channels: {len(a['exempt_channels'])}"),
            ephemeral=True)

    @antiswear_g.command(name="add-exempt", description="Exempt a role or channel from the filter.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def as_add_exempt(self, itx: discord.Interaction, role: discord.Role = None,
                            channel: discord.TextChannel = None):
        a = cfg(itx.guild.id)["antiswear"]
        if role:
            a["exempt_roles"].append(role.id)
        if channel:
            a["exempt_channels"].append(channel.id)
        store.save(FILE)
        await itx.response.send_message("✅ Exemption added.", ephemeral=True)

    @antiswear_g.command(name="remove-exempt", description="Remove an exemption.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def as_remove_exempt(self, itx: discord.Interaction, role: discord.Role = None,
                               channel: discord.TextChannel = None):
        a = cfg(itx.guild.id)["antiswear"]
        if role and role.id in a["exempt_roles"]:
            a["exempt_roles"].remove(role.id)
        if channel and channel.id in a["exempt_channels"]:
            a["exempt_channels"].remove(channel.id)
        store.save(FILE)
        await itx.response.send_message("✅ Exemption removed.", ephemeral=True)

    @commands.Cog.listener()
    async def on_message(self, msg: discord.Message):
        if msg.author.bot or not msg.guild:
            return
        a = cfg(msg.guild.id)["antiswear"]
        if not a["enabled"]:
            return
        if msg.channel.id in a["exempt_channels"]:
            return
        if any(r.id in a["exempt_roles"] for r in getattr(msg.author, "roles", [])):
            return
        low = msg.content.lower()
        if any(re.search(rf"\b{re.escape(w)}\b", low) for w in a["words"]):
            try:
                await msg.delete()
                await msg.channel.send(f"🧼 {msg.author.mention}, watch your language.", delete_after=8)
            except discord.HTTPException:
                pass

    # ================= embeds =================
    @embed_g.command(name="create", description="Post a custom embed.")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def embed_create(self, itx: discord.Interaction, title: str, description: str,
                           color: str = "5865F2", channel: discord.TextChannel = None,
                           image: str = None, thumbnail: str = None, footer: str = None):
        try:
            c = int(color.lstrip("#"), 16)
        except ValueError:
            c = 0x5865F2
        e = discord.Embed(title=title, description=description.replace("\\n", "\n"), color=c)
        if image:
            e.set_image(url=image)
        if thumbnail:
            e.set_thumbnail(url=thumbnail)
        if footer:
            e.set_footer(text=footer)
        await (channel or itx.channel).send(embed=e)
        await itx.response.send_message("✅ Embed sent.", ephemeral=True)

    @embed_g.command(name="announce", description="Post an embed announcement with an optional ping.")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def embed_announce(self, itx: discord.Interaction, title: str, description: str,
                             channel: discord.TextChannel = None, ping: discord.Role = None):
        e = checks.embed("📢 " + title, description.replace("\\n", "\n"), checks.WARN)
        e.set_footer(text=f"Announced by {itx.user}")
        await (channel or itx.channel).send(content=ping.mention if ping else None, embed=e)
        await itx.response.send_message("✅ Announced.", ephemeral=True)

    @embed_g.command(name="save", description="Save an embed template by name.")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def embed_save(self, itx: discord.Interaction, name: str, title: str, description: str):
        g = store.guild("embeds", itx.guild.id)
        g[name] = {"title": title, "description": description}
        store.save("embeds")
        await itx.response.send_message(f"💾 Saved template **{name}**.", ephemeral=True)

    @embed_g.command(name="view", description="View / post a saved embed template.")
    async def embed_view(self, itx: discord.Interaction, name: str):
        t = store.guild("embeds", itx.guild.id).get(name)
        if not t:
            return await itx.response.send_message("Template not found.", ephemeral=True)
        await itx.response.send_message(embed=checks.embed(t["title"], t["description"]))

    @embed_g.command(name="delete", description="Delete a saved embed template.")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def embed_delete(self, itx: discord.Interaction, name: str):
        store.guild("embeds", itx.guild.id).pop(name, None)
        store.save("embeds")
        await itx.response.send_message("🗑️ Deleted.", ephemeral=True)

    # ================= server config / status =================
    @setup_g.command(name="serverconfig", description="View or set core server config values.")
    @app_commands.checks.has_permissions(administrator=True)
    async def serverconfig(self, itx: discord.Interaction, mod_log: discord.TextChannel = None,
                           general: discord.TextChannel = None, mute_role: discord.Role = None):
        c = cfg(itx.guild.id)
        if mod_log:
            c["mod_log"] = mod_log.id
        if general:
            c["general"] = general.id
        if mute_role:
            c["mute_role"] = mute_role.id
        store.save(FILE)
        ml = f"<#{c['mod_log']}>" if c.get("mod_log") else "—"
        gen = f"<#{c['general']}>" if c.get("general") else "—"
        mr = f"<@&{c['mute_role']}>" if c.get("mute_role") else "—"
        await itx.response.send_message(embed=checks.embed(
            "⚙️ Server Config", f"Mod log: {ml}\nGeneral: {gen}\nMute role: {mr}"), ephemeral=True)

    @setup_g.command(name="autonickname", description="Set an auto nickname format for new members ({user}).")
    @app_commands.checks.has_permissions(manage_nicknames=True)
    async def autonickname(self, itx: discord.Interaction, format: str = None):
        cfg(itx.guild.id)["autonick"] = format
        store.save(FILE)
        await itx.response.send_message(f"✅ Auto nickname: `{format or 'disabled'}`", ephemeral=True)

    @setup_g.command(name="status", description="Add, view or clear rotating bot statuses (owner only).")
    @checks.is_owner()
    async def status(self, itx: discord.Interaction, add: str = None, clear: bool = False):
        c = cfg(itx.guild.id)
        if clear:
            c["statuses"] = []
        if add:
            c["statuses"].append(add)
            await self.bot.change_presence(
                activity=discord.Activity(type=discord.ActivityType.playing, name=add))
        store.save(FILE)
        body = "\n".join(f"• {s}" for s in c["statuses"]) or "No statuses set."
        await itx.response.send_message(embed=checks.embed("🎬 Bot statuses", body), ephemeral=True)


async def setup(bot):
    await bot.add_cog(ServerSetup(bot))
