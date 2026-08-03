"""
Ticket-based staff applications.

Clicking the panel button opens a **private channel** where the bot asks the
application questions one at a time, in chat. When the last one is answered the
completed application is DM'd to the reviewers and the ticket is closed.

Why a ticket instead of a modal:
  • no 500-character limit per answer
  • the applicant can take their time, edit, or attach screenshots
  • more than 5 questions without splitting into pages
"""
import asyncio
import time

import discord
from discord import app_commands
from discord.ext import commands

from core import checks, store
from cogs.staff import (APPLICATION_QUESTIONS, FILE, ReviewView, application_blocked,
                        gs, rec, reviewer_ids)

# how long an idle interview survives before being auto-closed (seconds)
IDLE_TIMEOUT = 60 * 60


def questions_for(guild_id: int) -> list[str]:
    """Per-guild question list, falling back to the built-in defaults."""
    qs = gs(guild_id)["config"].get("questions")
    return qs if qs else list(APPLICATION_QUESTIONS)


def sessions(guild_id: int) -> dict:
    """channel_id -> {user, answers, index, started}"""
    return gs(guild_id).setdefault("interviews", {})


class InterviewControls(discord.ui.View):
    """Buttons inside the interview channel."""

    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Skip question", style=discord.ButtonStyle.secondary,
                       emoji="⏭️", custom_id="apply:skip")
    async def skip(self, itx: discord.Interaction, _):
        cog = itx.client.get_cog("ApplyTicket")
        s = sessions(itx.guild.id).get(str(itx.channel.id))
        if not s:
            return await itx.response.send_message("No active application here.", ephemeral=True)
        if itx.user.id != s["user"]:
            return await itx.response.send_message("This isn't your application.", ephemeral=True)
        q = questions_for(itx.guild.id)[s["index"]]
        s["answers"][q] = "*(skipped)*"
        s["index"] += 1
        store.save(FILE)
        await itx.response.defer()
        await cog.advance(itx.channel, s)

    @discord.ui.button(label="Cancel application", style=discord.ButtonStyle.danger,
                       emoji="🗑️", custom_id="apply:cancel")
    async def cancel(self, itx: discord.Interaction, _):
        s = sessions(itx.guild.id).get(str(itx.channel.id))
        if not s:
            return await itx.response.send_message("No active application here.", ephemeral=True)
        if itx.user.id != s["user"] and not itx.user.guild_permissions.manage_channels:
            return await itx.response.send_message("This isn't your application.", ephemeral=True)
        sessions(itx.guild.id).pop(str(itx.channel.id), None)
        store.save(FILE)
        await itx.response.send_message(
            embed=checks.embed("🗑️ Cancelled", "This channel will be deleted in 5 seconds.", checks.BAD))
        await asyncio.sleep(5)
        try:
            await itx.channel.delete(reason="Application cancelled")
        except discord.HTTPException:
            pass


class ApplyTicket(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        bot.add_view(InterviewControls())

    # ------------------------------------------------------------------
    async def start_interview(self, itx: discord.Interaction):
        """Create the private channel and ask question 1."""
        guild = itx.guild
        cfg = gs(guild.id)["config"]

        # already has an open interview?
        for cid, s in list(sessions(guild.id).items()):
            if s["user"] == itx.user.id:
                ch = guild.get_channel(int(cid))
                if ch:
                    return await itx.response.send_message(
                        f"📋 You already have an application open: {ch.mention}", ephemeral=True)
                sessions(guild.id).pop(cid, None)

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            itx.user: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True,
                attach_files=True, embed_links=True),
            guild.me: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, manage_channels=True,
                read_message_history=True, embed_links=True),
        }
        # let reviewers peek if they want
        for uid in reviewer_ids(guild):
            m = guild.get_member(uid)
            if m:
                overwrites[m] = discord.PermissionOverwrite(
                    view_channel=True, send_messages=True, read_message_history=True)

        category = guild.get_channel(cfg.get("apply_category", 0))
        name = f"apply-{itx.user.name}".lower().replace(" ", "-")[:90]
        try:
            ch = await guild.create_text_channel(
                name=name, category=category, overwrites=overwrites,
                topic=f"staffapply:{itx.user.id}",
                reason=f"Staff application by {itx.user}")
        except discord.Forbidden:
            return await itx.response.send_message(
                "🚫 I need the **Manage Channels** permission to open your application.",
                ephemeral=True)
        except discord.HTTPException as e:
            return await itx.response.send_message(f"❌ Couldn't create the channel: {e}", ephemeral=True)

        sessions(guild.id)[str(ch.id)] = {
            "user": itx.user.id, "answers": {}, "index": 0,
            "started": time.time(), "last": time.time(),
        }
        store.save(FILE)

        await itx.response.send_message(
            f"📋 Your application has been opened: {ch.mention}", ephemeral=True)

        intro = checks.embed(
            "📋 Staff Application",
            f"Hi {itx.user.mention}, welcome!\n\n"
            f"I'll ask you **{len(questions_for(guild.id))} questions** one at a time — "
            "just type your answer in this channel and press Enter.\n\n"
            "• Take as long as you need, there's no character limit\n"
            "• Use the buttons below to skip a question or cancel\n"
            "• When you're done, your application is sent privately to the staff team\n\n"
            "Good luck! 🍀", checks.OK)
        await ch.send(content=itx.user.mention, embed=intro, view=InterviewControls())
        await self.ask(ch, sessions(guild.id)[str(ch.id)])

    # ------------------------------------------------------------------
    async def ask(self, channel: discord.TextChannel, s: dict):
        qs = questions_for(channel.guild.id)
        i = s["index"]
        total = len(qs)
        bar = "🟩" * i + "⬜" * (total - i)
        e = checks.embed(f"Question {i + 1} of {total}",
                         f"**{qs[i]}**\n\n{bar}", checks.WARN)
        e.set_footer(text="Type your answer below · or use the buttons to skip/cancel")
        await channel.send(embed=e)

    async def advance(self, channel: discord.TextChannel, s: dict):
        """Ask the next question, or finish if we're done."""
        if s["index"] >= len(questions_for(channel.guild.id)):
            await self.finish(channel, s)
        else:
            await self.ask(channel, s)

    # ------------------------------------------------------------------
    async def finish(self, channel: discord.TextChannel, s: dict):
        guild = channel.guild
        member = guild.get_member(s["user"])
        answers = s["answers"]

        e = checks.embed(f"📋 Staff Application — {member or s['user']}", color=checks.WARN)
        if member:
            e.set_thumbnail(url=member.display_avatar.url)
            e.add_field(name="Applicant", value=f"{member.mention} (`{member.id}`)", inline=False)
            e.add_field(name="Account created",
                        value=discord.utils.format_dt(member.created_at, "R"))
            if member.joined_at:
                e.add_field(name="Joined server",
                            value=discord.utils.format_dt(member.joined_at, "R"))
        e.add_field(name="Server", value=f"{guild.name} (`{guild.id}`)", inline=False)
        took = int(time.time() - s["started"])
        e.add_field(name="Time taken", value=f"{took // 60}m {took % 60}s")

        # embeds allow max 25 fields; questions may need a second embed
        embeds = [e]
        for q, a in answers.items():
            target = embeds[-1]
            if len(target.fields) >= 24:
                target = checks.embed(f"📋 Application (cont.) — {member}", color=checks.WARN)
                embeds.append(target)
            target.add_field(name=q[:256], value=(a or "*(blank)*")[:1024], inline=False)
        embeds[-1].set_footer(text="Use the buttons below to accept or decline.")

        # save
        g = gs(guild.id)
        g.setdefault("applications", {})[str(s["user"])] = {
            "answers": answers, "at": time.time(), "status": "pending",
            "guild": guild.id, "via": "ticket",
        }
        sessions(guild.id).pop(str(channel.id), None)
        store.save(FILE)

        # DM the reviewers
        sent = 0
        for uid in reviewer_ids(guild):
            user = self.bot.get_user(uid)
            if user is None:
                try:
                    user = await self.bot.fetch_user(uid)
                except discord.HTTPException:
                    continue
            try:
                await user.send(embeds=embeds, view=ReviewView(guild.id, s["user"]))
                sent += 1
            except discord.HTTPException:
                continue

        if sent:
            note = "Your application has been sent to the staff team. You'll get a DM with the decision."
            colour = checks.OK
        else:
            fallback = guild.get_channel(gs(guild.id)["config"].get("apply_channel", 0))
            if fallback:
                try:
                    await fallback.send(embeds=embeds, view=ReviewView(guild.id, s["user"]))
                    note = "Your application has been submitted to the staff team."
                    colour = checks.OK
                except discord.HTTPException:
                    note = "Your answers were saved, but I couldn't reach a reviewer — please ping an admin."
                    colour = checks.WARN
            else:
                note = "Your answers were saved, but I couldn't reach a reviewer — please ping an admin."
                colour = checks.WARN

        await channel.send(embed=checks.embed(
            "✅ Application complete!",
            f"{note}\n\nThis channel will be deleted in **30 seconds**.", colour))
        await asyncio.sleep(30)
        try:
            await channel.delete(reason="Application submitted")
        except discord.HTTPException:
            pass

    # ------------------------------------------------------------------
    @commands.Cog.listener()
    async def on_message(self, msg: discord.Message):
        if msg.author.bot or not msg.guild:
            return
        s = sessions(msg.guild.id).get(str(msg.channel.id))
        if not s or msg.author.id != s["user"]:
            return
        if msg.content.startswith(("/", ".", "!")):
            return  # let commands through

        answer = msg.content.strip()
        if msg.attachments:
            answer += "\n" + "\n".join(a.url for a in msg.attachments)
        if not answer:
            return

        qs = questions_for(msg.guild.id)
        if s["index"] >= len(qs):
            return
        q = qs[s["index"]]
        s["answers"][q] = answer[:1024]
        s["index"] += 1
        s["last"] = time.time()
        store.save(FILE)

        try:
            await msg.add_reaction("✅")
        except discord.HTTPException:
            pass
        await self.advance(msg.channel, s)

    async def cog_load(self):
        """Drop interviews whose channel no longer exists or that went stale."""
        data = store.load(FILE, {})
        changed = False
        for gid, g in data.items():
            for cid, sess in list(g.get("interviews", {}).items()):
                stale = time.time() - sess.get("last", sess.get("started", 0)) > IDLE_TIMEOUT
                if stale:
                    g["interviews"].pop(cid, None)
                    changed = True
        if changed:
            store.save(FILE)

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel):
        """Clean up if someone deletes the channel manually."""
        if isinstance(channel, discord.TextChannel):
            if sessions(channel.guild.id).pop(str(channel.id), None):
                store.save(FILE)

    # ------------------------------------------------------------------
    apply_g = app_commands.Group(name="apply", description="Ticket-based staff applications")

    @apply_g.command(name="start", description="Open a private channel and answer the staff questions there.")
    async def start(self, itx: discord.Interaction):
        blocked = await application_blocked(itx)
        if blocked:
            return await itx.response.send_message(blocked, ephemeral=True)
        await self.start_interview(itx)

    @apply_g.command(name="category", description="Category that application channels are created in.")
    @app_commands.checks.has_permissions(administrator=True)
    async def category(self, itx: discord.Interaction, category: discord.CategoryChannel = None):
        gs(itx.guild.id)["config"]["apply_category"] = category.id if category else None
        store.save(FILE)
        await itx.response.send_message(
            f"✅ Application channels will be created "
            f"{'in **' + category.name + '**' if category else 'with no category'}.", ephemeral=True)

    @apply_g.command(name="mode", description="Ask questions in a ticket channel, or in a pop-up form.")
    @app_commands.describe(ticket="True = private channel (recommended) · False = pop-up modal")
    @app_commands.checks.has_permissions(administrator=True)
    async def mode(self, itx: discord.Interaction, ticket: bool):
        gs(itx.guild.id)["config"]["apply_mode"] = "ticket" if ticket else "modal"
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed(
            "⚙️ Application mode",
            ("**Ticket** — a private channel is opened and questions are asked one at a time. "
             "No length limit, attachments allowed."
             if ticket else
             "**Modal** — a pop-up form with all questions at once (500 chars each)."),
            checks.OK), ephemeral=True)

    @apply_g.command(name="questions", description="View or replace the application questions.")
    @app_commands.describe(questions="Separate each question with a | character. Leave blank to view.")
    @app_commands.checks.has_permissions(administrator=True)
    async def questions(self, itx: discord.Interaction, questions: str = None):
        cfg = gs(itx.guild.id)["config"]
        if questions:
            qs = [q.strip() for q in questions.split("|") if q.strip()][:25]
            if not qs:
                return await itx.response.send_message("No valid questions found.", ephemeral=True)
            cfg["questions"] = qs
            store.save(FILE)
        current = questions_for(itx.guild.id)
        body = "\n".join(f"`{i+1}.` {q}" for i, q in enumerate(current))
        await itx.response.send_message(embed=checks.embed(
            f"📋 Application questions ({len(current)})", body,
            checks.OK if questions else 0x5865F2), ephemeral=True)

    @apply_g.command(name="active", description="List application channels currently in progress.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def active(self, itx: discord.Interaction):
        s = sessions(itx.guild.id)
        if not s:
            return await itx.response.send_message("No applications in progress.", ephemeral=True)
        body = "\n".join(
            f"<#{cid}> — <@{v['user']}> · question **{v['index']+1}/{len(questions_for(itx.guild.id))}** "
            f"· started <t:{int(v['started'])}:R>"
            for cid, v in s.items())
        await itx.response.send_message(
            embed=checks.embed(f"📋 In progress ({len(s)})", body), ephemeral=True)


async def setup(bot):
    await bot.add_cog(ApplyTicket(bot))
