"""Dynamic /help — reads the live command tree, so it can never go out of date."""
import discord
from discord import app_commands
from discord.ext import commands

from core import checks

COG_META = {
    "Moderation": ("🛡️ Moderation", "Ban, kick, mute, warn, purge, locks, snipes"),
    "Staff": ("👮 Staff Team", "Hiring, ranks, strikes, quotas, applications"),
    "Economy": ("💰 Economy", "Balance, jobs, bank, shop, items, robbing"),
    "Gambling": ("🎰 Casino", "Slots, blackjack, roulette, duels, races"),
    "Games": ("🎮 Games", "RPS, tic tac toe, hangman, quizzes, guess the number"),
    "Fun": ("😂 Fun", "8ball, jokes, roasts, ship, memes, text tools"),
    "Gifs": ("🖼️ GIFs & Images", "Anime reactions, emotions, gestures, pictures"),
    "Utility": ("🔧 Utility", "Ping, info, calc, polls, QR, weather, lookups"),
    "Tickets": ("🎫 Tickets", "Ticket panel, setup and management"),
    "Giveaways": ("🎉 Giveaways", "Start, end, reroll and edit giveaways"),
    "Levels": ("📈 Levels", "XP, ranks and leaderboards"),
    "AfkReminders": ("💤 AFK & Reminders", "AFK, reminders, birthdays, sticky, suggestions"),
    "Music": ("🎵 Music", "Play, queue, playlists, volume"),
    "ServerSetup": ("⚙️ Server Setup", "Welcome, autorole, anti-swear, embeds"),
    "KeySystem": ("🔑 Key System", "License keys, HWID, scripts"),
    "Owner": ("👑 Owner & Codes", "System control, DM relay, secret codes"),
    "Help": ("📖 Help", "This menu"),
}


def walk(cmd, prefix=""):
    if isinstance(cmd, app_commands.Group):
        for sub in cmd.commands:
            yield from walk(sub, f"{prefix}{cmd.name} ")
    else:
        yield f"/{prefix}{cmd.name}"


def collect(bot) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for cog_name, cog in bot.cogs.items():
        label = COG_META.get(cog_name, (cog_name, ""))[0]
        names = []
        for c in cog.get_app_commands():
            names.extend(walk(c))
        if names:
            out.setdefault(label, []).extend(sorted(names))
    return dict(sorted(out.items()))


class HelpSelect(discord.ui.Select):
    def __init__(self, data):
        self.data = data
        super().__init__(placeholder="Choose a category…",
                         options=[discord.SelectOption(label=k[:100], value=k) for k in data][:25])

    async def callback(self, itx: discord.Interaction):
        cat = self.values[0]
        cmds = self.data[cat]
        e = checks.embed(cat, "  ".join(f"`{c}`" for c in cmds)[:4000])
        e.set_footer(text=f"{len(cmds)} commands")
        await itx.response.edit_message(embed=e, view=self.view)


class HelpView(discord.ui.View):
    def __init__(self, data):
        super().__init__(timeout=180)
        self.add_item(HelpSelect(data))


class Help(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(description="Show every command, grouped by category.")
    @app_commands.describe(category="Jump straight to a category", search="Find commands by keyword")
    async def help(self, itx: discord.Interaction, category: str = None, search: str = None):
        data = collect(self.bot)

        if search:
            hits = [c for cmds in data.values() for c in cmds if search.lower() in c.lower()]
            return await itx.response.send_message(embed=checks.embed(
                f"🔎 Search: {search}",
                "  ".join(f"`{h}`" for h in hits[:80])[:4000] or "No matches."), ephemeral=True)

        if category:
            match = next((k for k in data if category.lower() in k.lower()), None)
            if match:
                return await itx.response.send_message(embed=checks.embed(
                    match, "  ".join(f"`{c}`" for c in data[match])[:4000]))

        total = sum(len(v) for v in data.values())
        e = checks.embed(
            "📖 Help",
            f"Hey {itx.user.mention}! I have **{total}** slash commands.\n"
            "Pick a category below, or use `/help search:<word>`.\n\n" +
            "\n".join(f"**{k}** — {len(v)} commands" for k, v in data.items()))
        e.set_footer(text="Tip: type / in chat to browse everything with autocomplete.")
        if self.bot.user and self.bot.user.avatar:
            e.set_thumbnail(url=self.bot.user.avatar.url)
        await itx.response.send_message(embed=e, view=HelpView(data))

    @help.autocomplete("category")
    async def ac(self, itx: discord.Interaction, current: str):
        data = collect(self.bot)
        cur = (current or "").lower()
        return [app_commands.Choice(name=k[:100], value=k) for k in data if cur in k.lower()][:25]


async def setup(bot):
    await bot.add_cog(Help(bot))
