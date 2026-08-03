"""Ticket system with a dropdown panel (users pick a ticket type)."""
import discord
from discord import app_commands
from discord.ext import commands

from core import checks, store

FILE = "tickets"

DEFAULT_TYPES = [
    ("General Support", "Questions and general help", "❓"),
    ("Report a User", "Report rule breaking", "🚨"),
    ("Staff Application", "Apply to join the team", "📋"),
    ("Purchase / Billing", "Buy or ask about products", "💳"),
    ("Other", "Anything else", "📨"),
]


def cfg(guild_id: int) -> dict:
    g = store.guild(FILE, guild_id)
    g.setdefault("category", None)
    g.setdefault("logs", None)
    g.setdefault("support_role", None)
    g.setdefault("counter", 0)
    g.setdefault("types", [list(t) for t in DEFAULT_TYPES])
    return g


class CloseView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Close ticket", style=discord.ButtonStyle.danger,
                       emoji="🔒", custom_id="ticket:close")
    async def close(self, itx: discord.Interaction, _):
        await itx.response.send_message("🔒 Closing in 5 seconds...")
        c = cfg(itx.guild.id)
        if c["logs"] and (ch := itx.guild.get_channel(c["logs"])):
            await ch.send(embed=checks.embed(
                "Ticket closed", f"**{itx.channel.name}** closed by {itx.user.mention}", checks.WARN))
        import asyncio
        await asyncio.sleep(5)
        await itx.channel.delete(reason=f"Ticket closed by {itx.user}")


class PanelView(discord.ui.View):
    def __init__(self, guild_id: int):
        super().__init__(timeout=None)
        c = cfg(guild_id)
        options = [discord.SelectOption(label=t[0], description=t[1][:100], emoji=t[2]) for t in c["types"]]
        self.add_item(TicketSelect(options))


class TicketSelect(discord.ui.Select):
    def __init__(self, options):
        super().__init__(placeholder="Choose a ticket type…", options=options, custom_id="ticket:select")

    async def callback(self, itx: discord.Interaction):
        await open_ticket(itx, self.values[0])


async def open_ticket(itx: discord.Interaction, kind: str):
    c = cfg(itx.guild.id)
    existing = discord.utils.get(itx.guild.text_channels, topic=f"ticket:{itx.user.id}")
    if existing:
        return await itx.response.send_message(f"You already have a ticket: {existing.mention}", ephemeral=True)
    c["counter"] += 1
    store.save(FILE)
    overwrites = {
        itx.guild.default_role: discord.PermissionOverwrite(view_channel=False),
        itx.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True),
        itx.guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True),
    }
    if c["support_role"] and (role := itx.guild.get_role(c["support_role"])):
        overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True)
    category = itx.guild.get_channel(c["category"]) if c["category"] else None
    ch = await itx.guild.create_text_channel(
        name=f"ticket-{c['counter']:04d}", category=category, overwrites=overwrites,
        topic=f"ticket:{itx.user.id}", reason=f"Ticket by {itx.user}")
    await ch.send(
        content=itx.user.mention,
        embed=checks.embed(f"🎫 {kind}",
                           f"Hi {itx.user.mention}, thanks for opening a ticket.\n"
                           "Describe your issue and staff will be with you shortly.", checks.OK),
        view=CloseView())
    await itx.response.send_message(f"✅ Ticket created: {ch.mention}", ephemeral=True)


class Tickets(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        bot.add_view(CloseView())

    group = app_commands.Group(name="ticket", description="Ticket system")

    @group.command(name="setup", description="Configure the ticket system.")
    @app_commands.checks.has_permissions(administrator=True)
    async def setup_cmd(self, itx: discord.Interaction, category: discord.CategoryChannel,
                        support_role: discord.Role, log_channel: discord.TextChannel = None):
        c = cfg(itx.guild.id)
        c["category"] = category.id
        c["support_role"] = support_role.id
        c["logs"] = log_channel.id if log_channel else None
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed(
            "🎫 Ticket setup complete",
            f"Category: **{category.name}**\nSupport role: {support_role.mention}\n"
            f"Logs: {log_channel.mention if log_channel else 'none'}", checks.OK), ephemeral=True)

    @group.command(name="panel", description="Send the ticket panel with a type dropdown.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def panel(self, itx: discord.Interaction, channel: discord.TextChannel = None,
                    title: str = "🎫 Support Tickets",
                    description: str = "Select the type of ticket you'd like to open below."):
        ch = channel or itx.channel
        await ch.send(embed=checks.embed(title, description), view=PanelView(itx.guild.id))
        await itx.response.send_message("✅ Panel sent.", ephemeral=True)

    @group.command(name="types", description="Set the ticket types (format: Name|Description, Name|Description).")
    @app_commands.checks.has_permissions(administrator=True)
    async def types(self, itx: discord.Interaction, types: str):
        parsed = []
        for chunk in types.split(","):
            if "|" in chunk:
                n, d = chunk.split("|", 1)
            else:
                n, d = chunk, "Open a ticket"
            parsed.append([n.strip()[:100], d.strip()[:100], "🎫"])
        cfg(itx.guild.id)["types"] = parsed[:25]
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed(
            "Updated types", "\n".join(f"• {p[0]}" for p in parsed), checks.OK), ephemeral=True)

    @group.command(name="create", description="Open a ticket right now.")
    async def create(self, itx: discord.Interaction, reason: str = "General Support"):
        await open_ticket(itx, reason)

    @group.command(name="close", description="Close the current ticket.")
    async def close(self, itx: discord.Interaction):
        if not (itx.channel.topic or "").startswith("ticket:"):
            return await itx.response.send_message("This isn't a ticket channel.", ephemeral=True)
        await itx.response.send_message("🔒 Closing…")
        await itx.channel.delete(reason=f"Closed by {itx.user}")

    @group.command(name="add", description="Add a user to this ticket.")
    async def add(self, itx: discord.Interaction, user: discord.Member):
        await itx.channel.set_permissions(user, view_channel=True, send_messages=True)
        await itx.response.send_message(f"➕ Added {user.mention}")

    @group.command(name="remove", description="Remove a user from this ticket.")
    async def remove(self, itx: discord.Interaction, user: discord.Member):
        await itx.channel.set_permissions(user, overwrite=None)
        await itx.response.send_message(f"➖ Removed {user.mention}")

    @group.command(name="refresh", description="Re-send/refresh the panel view in this channel.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def refresh(self, itx: discord.Interaction):
        await itx.channel.send(embed=checks.embed("🎫 Support Tickets", "Select a ticket type below."),
                               view=PanelView(itx.guild.id))
        await itx.response.send_message("♻️ Refreshed.", ephemeral=True)


async def setup(bot):
    await bot.add_cog(Tickets(bot))
