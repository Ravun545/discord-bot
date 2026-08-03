"""Staff management: hire/fire, ranks, strikes, quota, blacklist, applications, panel."""
import time

import discord
from discord import app_commands
from discord.ext import commands

from core import checks, store

FILE = "staff"

APPLICATION_QUESTIONS = [
    "What is your name / what do you want to be called?",
    "How old are you and what timezone are you in?",
    "How many hours per day can you be active in this server?",
    "Do you have previous moderation experience? Describe it.",
    "Why do you want to join our staff team?",
    "A member is spamming and insulting others — what do you do?",
    "Two staff members are arguing publicly — how do you handle it?",
    "Anything else we should know about you?",
]


def gs(guild_id: int) -> dict:
    g = store.guild(FILE, guild_id)
    g.setdefault("members", {})       # user_id -> {rank, hired_at, strikes, quota, active, clock}
    g.setdefault("ranks", [])         # ordered list of rank names (low -> high)
    g.setdefault("rank_roles", {})    # rank -> role id
    g.setdefault("blacklist", {})     # user_id -> reason
    g.setdefault("managers", [])      # user ids
    g.setdefault("config", {})        # logs, apply_channel, accept_role, limits, quota
    return g


def rec(guild_id: int, user_id: int) -> dict:
    m = gs(guild_id)["members"]
    return m.setdefault(str(user_id), {
        "rank": None, "hired_at": None, "strikes": [], "quota": 0,
        "active": True, "clock_in": None, "minutes": 0, "warns": []
    })


async def log(guild: discord.Guild, text: str):
    cid = gs(guild.id)["config"].get("logs")
    if cid and (ch := guild.get_channel(cid)):
        try:
            await ch.send(embed=checks.embed("Staff Log", text, checks.OK))
        except discord.HTTPException:
            pass


class ReviewView(discord.ui.View):
    """Accept / Decline buttons attached to the application DM.

    Persistent (timeout=None) with the guild + applicant encoded into each
    custom_id, so the buttons keep working after the bot restarts — and work
    from inside a DM, where interaction.guild is None.
    """

    def __init__(self, guild_id: int = 0, user_id: int = 0):
        super().__init__(timeout=None)
        if guild_id:
            self.accept.custom_id = f"app:accept:{guild_id}:{user_id}"
            self.decline.custom_id = f"app:decline:{guild_id}:{user_id}"

    @discord.ui.button(label="Accept", style=discord.ButtonStyle.success,
                       emoji="✅", custom_id="app:accept:0:0")
    async def accept(self, itx: discord.Interaction, button: discord.ui.Button):
        await handle_decision(itx, True)

    @discord.ui.button(label="Decline", style=discord.ButtonStyle.danger,
                       emoji="❌", custom_id="app:decline:0:0")
    async def decline(self, itx: discord.Interaction, button: discord.ui.Button):
        await handle_decision(itx, False)


class DecisionModal(discord.ui.Modal):
    """Asks for the role (on accept) or a reason (on decline)."""

    def __init__(self, guild_id: int, user_id: int, accepted: bool):
        super().__init__(title="Accept applicant" if accepted else "Decline applicant")
        self.guild_id, self.user_id, self.accepted = guild_id, user_id, accepted
        if accepted:
            self.field = discord.ui.TextInput(
                label="Role to give (name or ID)",
                placeholder="e.g. Moderator  —  leave blank to skip",
                required=False, max_length=100)
        else:
            self.field = discord.ui.TextInput(
                label="Reason (sent to the applicant)",
                placeholder="e.g. Not enough activity yet — reapply in 30 days",
                style=discord.TextStyle.paragraph, required=False, max_length=500)
        self.add_item(self.field)

    async def on_submit(self, itx: discord.Interaction):
        bot = itx.client
        guild = bot.get_guild(self.guild_id)
        if guild is None:
            return await itx.response.send_message("❌ I'm no longer in that server.", ephemeral=True)
        member = guild.get_member(self.user_id)
        value = self.field.value.strip()

        g = gs(self.guild_id)
        apps = g.setdefault("applications", {})
        entry = apps.get(str(self.user_id), {})
        entry["status"] = "accepted" if self.accepted else "declined"
        entry["handled_by"] = itx.user.id
        entry["handled_at"] = time.time()
        entry["note"] = value
        apps[str(self.user_id)] = entry
        store.save(FILE)

        given = None
        if self.accepted and member and value:
            role = discord.utils.get(guild.roles, name=value)
            if role is None and value.isdigit():
                role = guild.get_role(int(value))
            if role:
                try:
                    await member.add_roles(role, reason=f"Application accepted by {itx.user}")
                    given = role
                except discord.Forbidden:
                    pass
            if role:
                r = rec(self.guild_id, self.user_id)
                r["rank"] = role.name
                r["hired_at"] = time.time()
                store.save(FILE)

        # tell the applicant
        delivered = True
        if member:
            try:
                if self.accepted:
                    body = f"🎉 Your staff application in **{guild.name}** was **accepted**!"
                    if given:
                        body += f"\nYou've been given the **{given.name}** role."
                    if value and not given:
                        body += f"\n{value}"
                else:
                    body = (f"Your staff application in **{guild.name}** was **declined**."
                            + (f"\n**Reason:** {value}" if value else ""))
                await member.send(embed=checks.embed(
                    "Staff Application", body, checks.OK if self.accepted else checks.BAD))
            except discord.HTTPException:
                delivered = False

        # update the original DM so the buttons can't be reused
        try:
            e = itx.message.embeds[0] if itx.message and itx.message.embeds else checks.embed("Application")
            e.color = checks.OK if self.accepted else checks.BAD
            verdict = "✅ ACCEPTED" if self.accepted else "❌ DECLINED"
            e.title = f"{verdict} — {e.title.split('— ', 1)[-1] if '— ' in (e.title or '') else ''}".strip()
            extra = f"By {itx.user.mention}"
            if given:
                extra += f" · role given: {given.mention}"
            if value and not self.accepted:
                extra += f"\nReason: {value}"
            if not delivered:
                extra += "\n⚠️ Could not DM the applicant (their DMs are closed)."
            e.add_field(name="Decision", value=extra, inline=False)
            await itx.message.edit(embed=e, view=None)
        except (discord.HTTPException, AttributeError, IndexError):
            pass

        await itx.response.send_message(
            f"{'✅ Accepted' if self.accepted else '❌ Declined'}"
            f"{' and role given' if given else ''}."
            f"{' (applicant has DMs closed)' if not delivered else ''}", ephemeral=True)


async def handle_decision(itx: discord.Interaction, accepted: bool):
    """Shared handler for the Accept/Decline buttons in the reviewer's DM."""
    try:
        _, _, gid, uid = itx.data["custom_id"].split(":")
        guild_id, user_id = int(gid), int(uid)
    except (KeyError, ValueError):
        return await itx.response.send_message("❌ Malformed button.", ephemeral=True)

    if not is_reviewer(itx.user.id, guild_id):
        return await itx.response.send_message(
            "🚫 You aren't a reviewer for that server.", ephemeral=True)

    await itx.response.send_modal(DecisionModal(guild_id, user_id, accepted))


def is_reviewer(user_id: int, guild_id: int) -> bool:
    """Bot owner, the configured reviewers, or a staff manager."""
    if user_id == checks.owner_id():
        return True
    g = gs(guild_id)
    if user_id in g.get("config", {}).get("reviewers", []):
        return True
    return user_id in g.get("managers", [])


def reviewer_ids(guild: discord.Guild) -> list[int]:
    """Everyone who should receive an application DM."""
    g = gs(guild.id)
    ids = list(g.get("config", {}).get("reviewers", []))
    if not ids:
        # default: the bot owner, falling back to the server owner
        if checks.owner_id():
            ids.append(checks.owner_id())
        elif guild.owner_id:
            ids.append(guild.owner_id)
    return list(dict.fromkeys(ids))


class ApplyPanelView(discord.ui.View):
    """Persistent public panel — anyone can click Apply to open the form.

    timeout=None + a fixed custom_id means the button keeps working forever,
    including after the bot restarts.
    """

    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Apply for Staff", style=discord.ButtonStyle.success,
                       emoji="📋", custom_id="staff:apply_panel")
    async def apply(self, itx: discord.Interaction, button: discord.ui.Button):
        blocked = await application_blocked(itx)
        if blocked:
            return await itx.response.send_message(blocked, ephemeral=True)

        # Default is the ticket flow: a private channel where the bot asks the
        # questions one at a time. Admins can switch back with /apply mode.
        mode = gs(itx.guild.id)["config"].get("apply_mode", "ticket")
        ticket_cog = itx.client.get_cog("ApplyTicket")
        if mode == "ticket" and ticket_cog is not None:
            return await ticket_cog.start_interview(itx)
        await itx.response.send_modal(ApplyModal(itx.client.get_cog("Staff")))


async def application_blocked(itx: discord.Interaction) -> str | None:
    """Returns a refusal message, or None when the user may apply."""
    if itx.guild is None:
        return "❌ Applications can only be started inside a server."
    g = gs(itx.guild.id)

    if str(itx.user.id) in g["blacklist"]:
        return "🚫 You are blacklisted from applying."

    cfg = g.get("config", {})
    if cfg.get("applications_closed"):
        return ("🔒 Staff applications are currently **closed**. "
                "Keep an eye out for when they reopen!")

    # already on the team?
    if str(itx.user.id) in g.get("members", {}):
        return "✅ You're already on the staff team!"

    existing = g.get("applications", {}).get(str(itx.user.id))
    if existing:
        status = existing.get("status", "pending")
        if status == "pending":
            return ("📋 You already have an application **awaiting review**. "
                    "Please be patient — you'll get a DM with the decision.")
        if status == "accepted":
            return "✅ Your application was already accepted!"
        if status == "declined":
            cooldown = cfg.get("reapply_days", 30)
            handled = existing.get("handled_at", 0)
            if cooldown and handled:
                ready = handled + cooldown * 86400
                if time.time() < ready:
                    return (f"❌ Your last application was declined. "
                            f"You can reapply <t:{int(ready)}:R>.")

    # minimum account / membership age
    min_days = cfg.get("min_account_days", 0)
    if min_days:
        age = (discord.utils.utcnow() - itx.user.created_at).days
        if age < min_days:
            return (f"🕐 Your Discord account must be at least **{min_days} days** old "
                    f"to apply (yours is {age}).")
    min_member = cfg.get("min_member_days", 0)
    if min_member and itx.user.joined_at:
        days = (discord.utils.utcnow() - itx.user.joined_at).days
        if days < min_member:
            return (f"🕐 You must have been in this server for at least "
                    f"**{min_member} days** to apply (you've been here {days}).")
    return None


class ApplyModal(discord.ui.Modal):
    """Discord modals allow max 5 inputs, so questions are split into two pages."""

    def __init__(self, cog, page: int = 1, previous: dict | None = None):
        super().__init__(title=f"Staff Application ({page}/2)")
        self.cog = cog
        self.page = page
        self.previous = previous or {}
        qs = APPLICATION_QUESTIONS[:4] if page == 1 else APPLICATION_QUESTIONS[4:]
        self.qs = qs
        for q in qs:
            self.add_item(discord.ui.TextInput(
                label=q[:45], placeholder=q[:100],
                style=discord.TextStyle.paragraph, required=True, max_length=500))

    async def on_submit(self, itx: discord.Interaction):
        answers = dict(self.previous)
        for q, item in zip(self.qs, self.children):
            answers[q] = item.value

        if self.page == 1:
            view = discord.ui.View(timeout=300)
            btn = discord.ui.Button(label="Continue to part 2", style=discord.ButtonStyle.primary)

            async def cb(i: discord.Interaction):
                await i.response.send_modal(ApplyModal(self.cog, 2, answers))

            btn.callback = cb
            view.add_item(btn)
            return await itx.response.send_message("Part 1 saved ✅", view=view, ephemeral=True)

        guild = itx.guild
        g = gs(guild.id)

        # build the application embed
        e = checks.embed(f"📋 Staff Application — {itx.user}", color=checks.WARN)
        e.set_thumbnail(url=itx.user.display_avatar.url)
        e.add_field(name="Applicant", value=f"{itx.user.mention} (`{itx.user.id}`)", inline=False)
        e.add_field(name="Server", value=f"{guild.name} (`{guild.id}`)", inline=False)
        acct_age = discord.utils.format_dt(itx.user.created_at, "R")
        joined = discord.utils.format_dt(itx.user.joined_at, "R") if itx.user.joined_at else "?"
        e.add_field(name="Account created", value=acct_age)
        e.add_field(name="Joined server", value=joined)
        for q, a in answers.items():
            e.add_field(name=q[:256], value=a[:1024], inline=False)
        e.set_footer(text="Use the buttons below to accept or decline.")

        # store it
        g.setdefault("applications", {})[str(itx.user.id)] = {
            "answers": answers, "at": time.time(), "status": "pending",
            "guild": guild.id,
        }
        store.save(FILE)

        # DM every reviewer
        targets = reviewer_ids(guild)
        sent, failed = 0, []
        for uid in targets:
            user = itx.client.get_user(uid) or await _safe_fetch_user(itx.client, uid)
            if user is None:
                failed.append(uid)
                continue
            try:
                await user.send(embed=e, view=ReviewView(guild.id, itx.user.id))
                sent += 1
            except discord.HTTPException:
                failed.append(uid)

        if sent:
            await itx.response.send_message(
                "✅ Application submitted! It's been sent privately to the staff team — "
                "you'll get a DM with the decision.", ephemeral=True)
        else:
            # nobody could be reached: fall back to the channel if one is configured
            ch = guild.get_channel(g["config"].get("apply_channel", 0))
            if ch:
                await ch.send(embed=e, view=ReviewView(guild.id, itx.user.id))
                await itx.response.send_message(
                    "✅ Application submitted!", ephemeral=True)
            else:
                await itx.response.send_message(
                    "⚠️ Your application was saved, but I couldn't reach a reviewer. "
                    "Please contact an admin — they may need to open their DMs.",
                    ephemeral=True)


async def _safe_fetch_user(client, uid: int):
    try:
        return await client.fetch_user(uid)
    except discord.HTTPException:
        return None


class Staff(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        # keeps Accept/Decline + Apply buttons alive across restarts
        bot.add_view(ReviewView())
        bot.add_view(ApplyPanelView())

    group = app_commands.Group(name="staff", description="Staff team management")
    setup_g = app_commands.Group(name="setup", description="Staff setup", parent=group)
    strike_g = app_commands.Group(name="strike", description="Staff strikes", parent=group)
    app_g = app_commands.Group(name="application", description="Staff applications", parent=group)
    time_g = app_commands.Group(name="shift", description="Shifts & activity", parent=group)

    # ---------- hire / fire ----------
    @group.command(name="hire", description="Hire a user and give them a staff role.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def hire(self, itx: discord.Interaction, user: discord.Member, role: discord.Role, rank: str = "Trial"):
        if str(user.id) in gs(itx.guild.id)["blacklist"]:
            return await itx.response.send_message("🚫 That user is blacklisted from staff.", ephemeral=True)
        r = rec(itx.guild.id, user.id)
        r["rank"] = rank
        r["hired_at"] = time.time()
        store.save(FILE)
        await user.add_roles(role, reason=f"Hired by {itx.user}")
        await itx.response.send_message(
            embed=checks.embed("🎉 Hired", f"{user.mention} joined the staff team as **{rank}** ({role.mention})", checks.OK))
        await log(itx.guild, f"{itx.user.mention} hired {user.mention} as {rank}")

    @group.command(name="fire", description="Fire a staff member and give them the blacklist role.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def fire(self, itx: discord.Interaction, user: discord.Member, blacklist_role: discord.Role,
                   reason: str = "No reason"):
        g = gs(itx.guild.id)
        g["members"].pop(str(user.id), None)
        g["blacklist"][str(user.id)] = reason
        store.save(FILE)
        await user.add_roles(blacklist_role, reason=f"Fired by {itx.user}")
        await itx.response.send_message(
            embed=checks.embed("🔥 Fired", f"{user.mention} — {reason}", checks.BAD))
        await log(itx.guild, f"{itx.user.mention} fired {user.mention}: {reason}")

    @group.command(name="discharge", description="Remove someone from staff without blacklisting.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def discharge(self, itx: discord.Interaction, user: discord.Member, reason: str = "Resigned"):
        gs(itx.guild.id)["members"].pop(str(user.id), None)
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed("📤 Discharged", f"{user.mention} — {reason}", checks.WARN))

    @group.command(name="list", description="List all staff members.")
    async def list_staff(self, itx: discord.Interaction):
        m = gs(itx.guild.id)["members"]
        if not m:
            return await itx.response.send_message("No staff recorded yet.", ephemeral=True)
        lines = [f"<@{uid}> — **{d.get('rank') or 'N/A'}** {'🟢' if d.get('active') else '🔴'}"
                 for uid, d in m.items()]
        await itx.response.send_message(embed=checks.embed(f"Staff Team ({len(m)})", "\n".join(lines[:40])))

    @group.command(name="profile", description="View a staff member's profile.")
    async def profile(self, itx: discord.Interaction, user: discord.Member = None):
        user = user or itx.user
        r = rec(itx.guild.id, user.id)
        e = checks.embed(f"Staff Profile — {user}")
        e.set_thumbnail(url=user.display_avatar.url)
        e.add_field(name="Rank", value=r.get("rank") or "None")
        e.add_field(name="Status", value="Active 🟢" if r.get("active") else "Inactive 🔴")
        e.add_field(name="Strikes", value=str(len(r.get("strikes", []))))
        e.add_field(name="Quota progress", value=str(r.get("quota", 0)))
        e.add_field(name="Logged minutes", value=str(r.get("minutes", 0)))
        if r.get("hired_at"):
            e.add_field(name="Hired", value=f"<t:{int(r['hired_at'])}:R>")
        await itx.response.send_message(embed=e)

    # ---------- ranks ----------
    @group.command(name="promote", description="Promote a staff member one rank up.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def promote(self, itx: discord.Interaction, user: discord.Member):
        g = gs(itx.guild.id)
        ranks = g["ranks"]
        if not ranks:
            return await itx.response.send_message("Set the rank ladder first: `/staff setup rank`.", ephemeral=True)
        r = rec(itx.guild.id, user.id)
        i = ranks.index(r["rank"]) if r["rank"] in ranks else -1
        if i + 1 >= len(ranks):
            return await itx.response.send_message("Already at the highest rank.", ephemeral=True)
        r["rank"] = ranks[i + 1]
        store.save(FILE)
        await self._sync_role(itx.guild, user, r["rank"])
        await itx.response.send_message(embed=checks.embed("⬆️ Promoted", f"{user.mention} → **{r['rank']}**", checks.OK))
        await log(itx.guild, f"{user.mention} promoted to {r['rank']}")

    @group.command(name="demote", description="Demote a staff member one rank down.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def demote(self, itx: discord.Interaction, user: discord.Member):
        g = gs(itx.guild.id)
        ranks = g["ranks"]
        r = rec(itx.guild.id, user.id)
        if r["rank"] not in ranks or ranks.index(r["rank"]) == 0:
            return await itx.response.send_message("Cannot demote further.", ephemeral=True)
        r["rank"] = ranks[ranks.index(r["rank"]) - 1]
        store.save(FILE)
        await self._sync_role(itx.guild, user, r["rank"])
        await itx.response.send_message(embed=checks.embed("⬇️ Demoted", f"{user.mention} → **{r['rank']}**", checks.WARN))

    @group.command(name="set-rank", description="Set a staff member's rank directly.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def set_rank(self, itx: discord.Interaction, user: discord.Member, rank: str):
        rec(itx.guild.id, user.id)["rank"] = rank
        store.save(FILE)
        await self._sync_role(itx.guild, user, rank)
        await itx.response.send_message(embed=checks.embed("🎖️ Rank set", f"{user.mention} → **{rank}**", checks.OK))

    @group.command(name="edit-rank", description="Rename a rank in the ladder.")
    @app_commands.checks.has_permissions(administrator=True)
    async def edit_rank(self, itx: discord.Interaction, old: str, new: str):
        g = gs(itx.guild.id)
        if old not in g["ranks"]:
            return await itx.response.send_message("Rank not found.", ephemeral=True)
        g["ranks"][g["ranks"].index(old)] = new
        for r in g["members"].values():
            if r.get("rank") == old:
                r["rank"] = new
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed("✏️ Rank renamed", f"{old} → {new}", checks.OK))

    async def _sync_role(self, guild, user, rank):
        rid = gs(guild.id)["rank_roles"].get(rank)
        if rid and (role := guild.get_role(rid)):
            try:
                await user.add_roles(role)
            except discord.HTTPException:
                pass

    # ---------- activity ----------
    @time_g.command(name="active", description="Mark yourself/someone as active.")
    async def active(self, itx: discord.Interaction, user: discord.Member = None):
        user = user or itx.user
        rec(itx.guild.id, user.id)["active"] = True
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed("🟢 Active", f"{user.mention} is now active.", checks.OK))

    @time_g.command(name="inactive", description="Mark yourself/someone as inactive (LOA).")
    async def inactive(self, itx: discord.Interaction, reason: str = "LOA", user: discord.Member = None):
        user = user or itx.user
        rec(itx.guild.id, user.id)["active"] = False
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed("🔴 Inactive", f"{user.mention} — {reason}", checks.WARN))

    @group.command(name="quota", description="View or add to a staff member's quota progress.")
    async def quota(self, itx: discord.Interaction, user: discord.Member = None, add: int = 0):
        user = user or itx.user
        r = rec(itx.guild.id, user.id)
        r["quota"] = r.get("quota", 0) + add
        store.save(FILE)
        target = gs(itx.guild.id)["config"].get("quota", 10)
        await itx.response.send_message(embed=checks.embed(
            "📊 Quota", f"{user.mention}: **{r['quota']}/{target}**", checks.OK))

    @time_g.command(name="clock-in", description="Start a staff shift.")
    async def clock_in(self, itx: discord.Interaction):
        rec(itx.guild.id, itx.user.id)["clock_in"] = time.time()
        store.save(FILE)
        await itx.response.send_message("🕐 Clocked in. Good luck!", ephemeral=True)

    @time_g.command(name="clock-out", description="End a staff shift.")
    async def clock_out(self, itx: discord.Interaction):
        r = rec(itx.guild.id, itx.user.id)
        if not r.get("clock_in"):
            return await itx.response.send_message("You're not clocked in.", ephemeral=True)
        mins = int((time.time() - r["clock_in"]) / 60)
        r["minutes"] = r.get("minutes", 0) + mins
        r["clock_in"] = None
        store.save(FILE)
        await itx.response.send_message(f"🕔 Clocked out — **{mins}** minutes logged.", ephemeral=True)

    @time_g.command(name="leaderboard", description="Staff leaderboard by logged minutes.")
    async def leaderboard(self, itx: discord.Interaction):
        m = gs(itx.guild.id)["members"]
        rows = sorted(m.items(), key=lambda kv: kv[1].get("minutes", 0), reverse=True)[:10]
        body = "\n".join(f"`#{i+1}` <@{uid}> — {d.get('minutes',0)} min" for i, (uid, d) in enumerate(rows))
        await itx.response.send_message(embed=checks.embed("🏆 Staff Leaderboard", body or "No data."))

    # ---------- strikes / discipline ----------
    @strike_g.command(name="add", description="Add a strike to a staff member.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def strike_add(self, itx: discord.Interaction, user: discord.Member, reason: str):
        r = rec(itx.guild.id, user.id)
        r["strikes"].append({"reason": reason, "by": itx.user.id, "at": time.time()})
        store.save(FILE)
        limit = gs(itx.guild.id)["config"].get("strike_limit", 3)
        extra = "\n⚠️ **Strike limit reached!**" if len(r["strikes"]) >= limit else ""
        await itx.response.send_message(embed=checks.embed(
            "❗ Strike added", f"{user.mention} — {reason}\nTotal: **{len(r['strikes'])}/{limit}**{extra}", checks.BAD))

    @strike_g.command(name="list", description="List strikes.")
    async def strike_list(self, itx: discord.Interaction, user: discord.Member):
        r = rec(itx.guild.id, user.id)
        if not r["strikes"]:
            return await itx.response.send_message("No strikes 🎉", ephemeral=True)
        body = "\n".join(f"`{i+1}.` {s['reason']} — <@{s['by']}>" for i, s in enumerate(r["strikes"]))
        await itx.response.send_message(embed=checks.embed(f"Strikes — {user}", body, checks.WARN))

    @strike_g.command(name="remove", description="Remove a strike by number.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def strike_remove(self, itx: discord.Interaction, user: discord.Member, number: int):
        r = rec(itx.guild.id, user.id)
        if not 1 <= number <= len(r["strikes"]):
            return await itx.response.send_message("Invalid strike number.", ephemeral=True)
        s = r["strikes"].pop(number - 1)
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed("✅ Strike removed", s["reason"], checks.OK))

    @group.command(name="suspend", description="Suspend a staff member for X days.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def suspend(self, itx: discord.Interaction, user: discord.Member, days: int = 7, reason: str = "No reason"):
        r = rec(itx.guild.id, user.id)
        r["suspended_until"] = time.time() + days * 86400
        r["active"] = False
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed(
            "⛔ Suspended", f"{user.mention} for **{days}d** — {reason}", checks.BAD))

    @group.command(name="unsuspend", description="Lift a suspension.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def unsuspend(self, itx: discord.Interaction, user: discord.Member):
        r = rec(itx.guild.id, user.id)
        r.pop("suspended_until", None)
        r["active"] = True
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed("✅ Unsuspended", user.mention, checks.OK))

    @group.command(name="blacklist", description="Blacklist a user from ever being staff.")
    @app_commands.checks.has_permissions(administrator=True)
    async def blacklist(self, itx: discord.Interaction, user: discord.User, reason: str = "No reason"):
        gs(itx.guild.id)["blacklist"][str(user.id)] = reason
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed("🚫 Blacklisted", f"{user.mention} — {reason}", checks.BAD))

    @group.command(name="unblacklist", description="Remove a staff blacklist.")
    @app_commands.checks.has_permissions(administrator=True)
    async def unblacklist(self, itx: discord.Interaction, user: discord.User):
        gs(itx.guild.id)["blacklist"].pop(str(user.id), None)
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed("✅ Unblacklisted", user.mention, checks.OK))

    # ---------- managers / comms ----------
    @group.command(name="manager-add", description="Add a staff manager.")
    @app_commands.checks.has_permissions(administrator=True)
    async def manager_add(self, itx: discord.Interaction, user: discord.Member):
        g = gs(itx.guild.id)
        if user.id not in g["managers"]:
            g["managers"].append(user.id)
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed("👑 Manager added", user.mention, checks.OK))

    @group.command(name="manager-remove", description="Remove a staff manager.")
    @app_commands.checks.has_permissions(administrator=True)
    async def manager_remove(self, itx: discord.Interaction, user: discord.Member):
        g = gs(itx.guild.id)
        if user.id in g["managers"]:
            g["managers"].remove(user.id)
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed("Manager removed", user.mention, checks.WARN))

    @group.command(name="meeting", description="Announce a staff meeting and ping the staff role.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def meeting(self, itx: discord.Interaction, when: str, topic: str, staff_role: discord.Role = None):
        e = checks.embed("📣 Staff Meeting", f"**When:** {when}\n**Topic:** {topic}", checks.WARN)
        e.set_footer(text=f"Called by {itx.user}")
        await itx.response.send_message(content=staff_role.mention if staff_role else None, embed=e)

    @group.command(name="notify", description="DM every staff member a message.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def notify(self, itx: discord.Interaction, message: str):
        await itx.response.defer(ephemeral=True)
        sent = failed = 0
        for uid in gs(itx.guild.id)["members"]:
            member = itx.guild.get_member(int(uid))
            if not member:
                continue
            try:
                await member.send(embed=checks.embed(f"Staff Notice — {itx.guild.name}", message))
                sent += 1
            except discord.HTTPException:
                failed += 1
        await itx.followup.send(f"📨 Sent to **{sent}** staff ({failed} failed).", ephemeral=True)

    # ---------- applications ----------
    @app_g.command(name="submit", description="Apply for staff.")
    async def apply(self, itx: discord.Interaction):
        blocked = await application_blocked(itx)
        if blocked:
            return await itx.response.send_message(blocked, ephemeral=True)
        mode = gs(itx.guild.id)["config"].get("apply_mode", "ticket")
        ticket_cog = self.bot.get_cog("ApplyTicket")
        if mode == "ticket" and ticket_cog is not None:
            return await ticket_cog.start_interview(itx)
        await itx.response.send_modal(ApplyModal(self))

    @app_g.command(name="reviewer", description="Add or remove someone who receives applications by DM.")
    @app_commands.describe(user="Who should get the DMs", remove="Remove them instead of adding")
    @app_commands.checks.has_permissions(administrator=True)
    async def reviewer(self, itx: discord.Interaction, user: discord.Member, remove: bool = False):
        cfg = gs(itx.guild.id)["config"]
        lst = cfg.setdefault("reviewers", [])
        if remove:
            if user.id in lst:
                lst.remove(user.id)
            msg = f"✅ {user.mention} will no longer receive applications."
        else:
            if user.id not in lst:
                lst.append(user.id)
            msg = (f"✅ {user.mention} will now receive staff applications by DM.\n"
                   "⚠️ They must allow DMs from server members for this to work.")
        store.save(FILE)
        await itx.response.send_message(msg, ephemeral=True)

    @app_g.command(name="reviewers", description="Show who currently receives application DMs.")
    async def reviewers(self, itx: discord.Interaction):
        ids = reviewer_ids(itx.guild)
        cfg = gs(itx.guild.id)["config"]
        explicit = cfg.get("reviewers", [])
        body = "\n".join(f"• <@{i}>" for i in ids) or "Nobody!"
        note = ("" if explicit else
                "\n\n*(default — no reviewers set, so the bot owner receives them. "
                "Use `/staff application reviewer` to choose who gets them.)*")
        fallback = cfg.get("apply_channel")
        if fallback:
            note += f"\n\nFallback channel if DMs fail: <#{fallback}>"
        await itx.response.send_message(
            embed=checks.embed("📬 Application reviewers", body + note), ephemeral=True)

    @app_g.command(name="fallback-channel",
                   description="Optional channel used only if reviewer DMs fail.")
    @app_commands.checks.has_permissions(administrator=True)
    async def fallback_channel(self, itx: discord.Interaction, channel: discord.TextChannel = None):
        cfg = gs(itx.guild.id)["config"]
        cfg["apply_channel"] = channel.id if channel else None
        store.save(FILE)
        await itx.response.send_message(
            f"✅ Fallback channel {'→ ' + channel.mention if channel else 'cleared'}", ephemeral=True)

    @app_g.command(name="list", description="View pending staff applications.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def app_list(self, itx: discord.Interaction, status: str = "pending"):
        apps = gs(itx.guild.id).get("applications", {})
        rows = [(uid, a) for uid, a in apps.items()
                if status == "all" or a.get("status") == status]
        if not rows:
            return await itx.response.send_message(f"No **{status}** applications.", ephemeral=True)
        body = "\n".join(
            f"<@{uid}> — **{a.get('status','?')}** <t:{int(a.get('at',0))}:R>"
            for uid, a in rows[:20])
        await itx.response.send_message(
            embed=checks.embed(f"📋 Applications ({status})", body), ephemeral=True)

    @app_g.command(name="view", description="Re-read a specific application (sent to your DMs).")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def app_view(self, itx: discord.Interaction, user: discord.Member):
        a = gs(itx.guild.id).get("applications", {}).get(str(user.id))
        if not a:
            return await itx.response.send_message("No application from that user.", ephemeral=True)
        e = checks.embed(f"📋 Staff Application — {user}", color=checks.WARN)
        e.set_thumbnail(url=user.display_avatar.url)
        e.add_field(name="Applicant", value=f"{user.mention} (`{user.id}`)", inline=False)
        e.add_field(name="Status", value=a.get("status", "pending"), inline=False)
        for q, ans in a.get("answers", {}).items():
            e.add_field(name=q[:256], value=str(ans)[:1024], inline=False)
        view = ReviewView(itx.guild.id, user.id) if a.get("status") == "pending" else None
        try:
            await itx.user.send(embed=e, view=view)
            await itx.response.send_message("📬 Sent to your DMs.", ephemeral=True)
        except discord.HTTPException:
            await itx.response.send_message(embed=e, ephemeral=True)

    @app_g.command(name="accept", description="Accept an application and give the role.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def accept(self, itx: discord.Interaction, user: discord.Member, role: discord.Role, note: str = ""):
        await user.add_roles(role, reason=f"Application accepted by {itx.user}")
        r = rec(itx.guild.id, user.id)
        r["rank"] = role.name
        r["hired_at"] = time.time()
        store.save(FILE)
        try:
            await user.send(embed=checks.embed(
                "🎉 Application Accepted",
                f"You've been accepted as **{role.name}** in **{itx.guild.name}**!\n{note}", checks.OK))
        except discord.HTTPException:
            pass
        await itx.response.send_message(embed=checks.embed("✅ Accepted", f"{user.mention} → {role.mention}", checks.OK))

    @app_g.command(name="decline", description="Decline an application.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def decline(self, itx: discord.Interaction, user: discord.Member, reason: str = "Not a good fit right now"):
        try:
            await user.send(embed=checks.embed(
                "Application Declined", f"Your staff application in **{itx.guild.name}** was declined.\n**Reason:** {reason}", checks.BAD))
        except discord.HTTPException:
            pass
        await itx.response.send_message(embed=checks.embed("❌ Declined", f"{user.mention} — {reason}", checks.BAD))

    # ---------- setup ----------
    @setup_g.command(name="logs", description="Set the staff log channel.")
    @app_commands.checks.has_permissions(administrator=True)
    async def setup_logs(self, itx: discord.Interaction, channel: discord.TextChannel):
        gs(itx.guild.id)["config"]["logs"] = channel.id
        store.save(FILE)
        await itx.response.send_message(f"✅ Staff logs → {channel.mention}", ephemeral=True)

    @setup_g.command(name="rank", description="Set the rank ladder (comma separated, lowest first).")
    @app_commands.checks.has_permissions(administrator=True)
    async def setup_rank(self, itx: discord.Interaction, ranks: str):
        gs(itx.guild.id)["ranks"] = [r.strip() for r in ranks.split(",") if r.strip()]
        store.save(FILE)
        await itx.response.send_message(
            embed=checks.embed("🎖️ Rank ladder", " → ".join(gs(itx.guild.id)["ranks"]), checks.OK))

    @setup_g.command(name="roles", description="Link a rank name to a Discord role.")
    @app_commands.checks.has_permissions(administrator=True)
    async def setup_roles(self, itx: discord.Interaction, rank: str, role: discord.Role):
        gs(itx.guild.id)["rank_roles"][rank] = role.id
        store.save(FILE)
        await itx.response.send_message(f"✅ **{rank}** → {role.mention}", ephemeral=True)

    @setup_g.command(name="limits", description="Set strike limit and quota target.")
    @app_commands.checks.has_permissions(administrator=True)
    async def setup_limits(self, itx: discord.Interaction, strike_limit: int = 3, quota: int = 10):
        cfg = gs(itx.guild.id)["config"]
        cfg["strike_limit"] = strike_limit
        cfg["quota"] = quota
        store.save(FILE)
        await itx.response.send_message(
            embed=checks.embed("⚙️ Limits set", f"Strike limit: **{strike_limit}**\nQuota: **{quota}**", checks.OK))


    # ---------- public application panel ----------
    panel_g = app_commands.Group(name="panel", description="Public panels members can click")

    @panel_g.command(name="staff-application",
                     description="Post a panel with an Apply button anyone can click.")
    @app_commands.describe(
        channel="Where to post it (default: here)",
        title="Panel heading",
        description="Panel body text — use \\n for a new line",
        colour="Hex colour, e.g. 5865F2",
        image="Optional banner image URL",
        mention="Optional role to ping with the panel")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def panel_staff_application(
            self, itx: discord.Interaction,
            channel: discord.TextChannel = None,
            title: str = "📋 Staff Applications",
            description: str = None,
            colour: str = "5865F2",
            image: str = None,
            mention: discord.Role = None):
        ch = channel or itx.channel

        if description is None:
            description = (
                "Think you'd make a great addition to our staff team?\n"
                "Press the button below to open the application form.\n\n"
                "**What to expect**\n"
                "• 8 short questions, split over two pages\n"
                "• Your answers are sent **privately** to the staff team\n"
                "• You'll receive a DM with the decision\n\n"
                "Take your time and answer honestly — good luck! 🍀")

        try:
            c = int(colour.lstrip("#"), 16)
        except ValueError:
            c = 0x5865F2

        e = discord.Embed(title=title, description=description.replace("\\n", "\n"), color=c)
        if image:
            e.set_image(url=image)
        if itx.guild.icon:
            e.set_thumbnail(url=itx.guild.icon.url)

        cfg = gs(itx.guild.id)["config"]
        reqs = []
        if cfg.get("min_account_days"):
            reqs.append(f"Account at least **{cfg['min_account_days']} days** old")
        if cfg.get("min_member_days"):
            reqs.append(f"Member here for **{cfg['min_member_days']} days**")
        if reqs:
            e.add_field(name="Requirements", value="\n".join(f"• {r}" for r in reqs), inline=False)
        if cfg.get("applications_closed"):
            e.add_field(name="⚠️ Status", value="Applications are currently **CLOSED**.", inline=False)
        e.set_footer(text=f"{itx.guild.name} • one application per person")

        try:
            msg = await ch.send(content=mention.mention if mention else None,
                                embed=e, view=ApplyPanelView())
        except discord.Forbidden:
            return await itx.response.send_message(
                f"🚫 I can't post in {ch.mention} — check my permissions.", ephemeral=True)

        cfg["panel"] = {"channel": ch.id, "message": msg.id}
        store.save(FILE)
        await itx.response.send_message(
            f"✅ Application panel posted in {ch.mention}.\n"
            "Members can now apply by clicking the button — no slash command needed.",
            ephemeral=True)

    @panel_g.command(name="toggle", description="Open or close staff applications.")
    @app_commands.describe(open="True to accept applications, False to close them")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def panel_toggle(self, itx: discord.Interaction, open: bool):
        cfg = gs(itx.guild.id)["config"]
        cfg["applications_closed"] = not open
        store.save(FILE)
        await self._refresh_panel(itx.guild)
        await itx.response.send_message(
            embed=checks.embed(
                "📋 Applications " + ("OPEN" if open else "CLOSED"),
                "Members can apply now." if open else
                "The Apply button will politely turn people away.",
                checks.OK if open else checks.BAD), ephemeral=True)

    @panel_g.command(name="requirements",
                     description="Set who is allowed to apply (0 to disable a check).")
    @app_commands.describe(account_age_days="Minimum Discord account age",
                           member_days="Minimum days in this server",
                           reapply_days="Wait time after being declined")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def panel_requirements(self, itx: discord.Interaction,
                                 account_age_days: int = None,
                                 member_days: int = None,
                                 reapply_days: int = None):
        cfg = gs(itx.guild.id)["config"]
        if account_age_days is not None:
            cfg["min_account_days"] = max(0, account_age_days)
        if member_days is not None:
            cfg["min_member_days"] = max(0, member_days)
        if reapply_days is not None:
            cfg["reapply_days"] = max(0, reapply_days)
        store.save(FILE)
        await self._refresh_panel(itx.guild)
        await itx.response.send_message(embed=checks.embed(
            "⚙️ Application requirements",
            f"Account age: **{cfg.get('min_account_days', 0)}** days\n"
            f"Member for: **{cfg.get('min_member_days', 0)}** days\n"
            f"Reapply after decline: **{cfg.get('reapply_days', 30)}** days",
            checks.OK), ephemeral=True)

    async def _refresh_panel(self, guild: discord.Guild):
        """Re-render the stored panel message so it reflects new settings."""
        cfg = gs(guild.id)["config"]
        p = cfg.get("panel")
        if not p:
            return
        ch = guild.get_channel(p.get("channel", 0))
        if not ch:
            return
        try:
            msg = await ch.fetch_message(p["message"])
        except (discord.HTTPException, KeyError):
            return
        if not msg.embeds:
            return
        e = msg.embeds[0]
        e.clear_fields()
        reqs = []
        if cfg.get("min_account_days"):
            reqs.append(f"Account at least **{cfg['min_account_days']} days** old")
        if cfg.get("min_member_days"):
            reqs.append(f"Member here for **{cfg['min_member_days']} days**")
        if reqs:
            e.add_field(name="Requirements", value="\n".join(f"• {r}" for r in reqs), inline=False)
        if cfg.get("applications_closed"):
            e.add_field(name="⚠️ Status", value="Applications are currently **CLOSED**.", inline=False)
        try:
            await msg.edit(embed=e, view=ApplyPanelView())
        except discord.HTTPException:
            pass


async def setup(bot):
    await bot.add_cog(Staff(bot))
