"""
/testall — self-diagnostic. Checks every registered command and reports what works.

It CANNOT literally execute destructive commands (/ban, /purge, /system shutdown would
wreck your server), so instead each command is checked against the things that actually
make commands fail at runtime:

  1. Callback integrity   — is the coroutine bound and callable, are annotations resolvable
  2. Signature validity   — Discord option limits (25 max), valid types, description lengths
  3. Bot permissions      — does the bot itself hold the perms the command needs
  4. Invoker permissions  — @has_permissions gates
  5. Config dependencies  — e.g. /ticket panel needs /ticket setup run first
  6. External APIs        — live HTTP pings to every third-party service used
  7. Optional deps        — yt-dlp / PyNaCl / FFmpeg for music
  8. Storage              — read/write test on the JSON datastore
  9. Live smoke tests     — safe, side-effect-free commands are genuinely executed

Statuses: ✅ working · ⚠️ needs setup · 🚫 blocked (perms) · ❌ broken · ⏭️ skipped (destructive)
"""
import asyncio
import inspect
import io
import shutil
import time
import traceback

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from core import checks, store

OK, WARN, BLOCK, FAIL, SKIP = "✅", "⚠️", "🚫", "❌", "⏭️"

# Commands that must never actually run during a test.
DESTRUCTIVE = {
    "ban", "unban", "softban", "tempban", "kick", "mute", "tempmute", "unmute", "purge",
    "lock", "unlock", "lockdown", "unlockdown", "jail", "unjail", "nick", "resetnick",
    "hidechannel", "showchannel", "slowmode", "warn", "clearwarns", "kms",
    "system restart", "system shutdown", "system sync", "key killswitch",
    "ticket close", "ticket create", "giveaway start", "staff fire", "staff hire",
    "admin give-admin", "admin remove-admin", "say", "dm", "admin dmreply",
    "key generate", "key bulkgen", "key delete", "key deleteuserkeys",
    "script delete", "script backup", "key export", "music stop", "music play",
    "playlist play", "eco kms", "fakeban", "fakemute",
}

# Safe commands actually executed against a fake interaction.
SMOKE = [
    "ping", "8ball", "joke", "fact", "roll", "choose", "number", "color", "password",
    "calc", "time", "avatar", "userinfo", "serverinfo", "balance", "shop", "inventory",
    "leaderboard", "help", "casino", "stats", "rate", "compliment", "roast", "quote",
    "reverse", "morse", "binary", "ascii", "emojify", "iq", "howhot", "gayrate",
    "simprate", "rank", "afk list", "info roles", "info uptime", "info worldclock",
]

# Config a command depends on: qualified name -> (store file, key path, hint)
CONFIG_DEPS = {
    "ticket panel": ("tickets", "category", "/ticket setup"),
    "ticket refresh": ("tickets", "category", "/ticket setup"),
    "welcome testwelcome": ("config", "welcome.channel", "/welcome setwelcomechannel"),
    "staff promote": ("staff", "ranks", "/staff setup rank"),
    "staff demote": ("staff", "ranks", "/staff setup rank"),
    "suggestion add": ("suggestions", "channel", "/suggestion channel"),
}

# Third-party APIs the bot calls, and which commands rely on them.
APIS = {
    "nekos.best (gifs)": ("https://nekos.best/api/v2/neko", ["/gif *", "/hug", "/pat", "/kiss"]),
    "waifu.pics (gifs)": ("https://api.waifu.pics/sfw/waifu", ["/gif *", "/image"]),
    "thecatapi (cats)": ("https://api.thecatapi.com/v1/images/search", ["/cat", "/image cat"]),
    "dog.ceo (dogs)": ("https://dog.ceo/api/breeds/image/random", ["/dog", "/image dog"]),
    "foodish (food)": ("https://foodish-api.com/api/", ["/image food"]),
    "meme-api (memes)": ("https://meme-api.com/gimme", ["/meme"]),
    "wikipedia": ("https://en.wikipedia.org/api/rest_v1/page/summary/Discord", ["/web wiki"]),
    "dictionaryapi": ("https://api.dictionaryapi.dev/api/v2/entries/en/test", ["/web define"]),
    "google translate": ("https://translate.googleapis.com/translate_a/single"
                         "?client=gtx&sl=auto&tl=es&dt=t&q=hi", ["/translate"]),
    "wttr.in (weather)": ("https://wttr.in/London?format=j1", ["/weather"]),
    "tinyurl": ("https://tinyurl.com/api-create.php?url=https://example.com", ["/web shorten"]),
    "qrserver": ("https://api.qrserver.com/v1/create-qr-code/?size=100x100&data=t", ["/qr"]),
}


class FakeResponse:
    """Captures what a command tries to send instead of posting it."""

    def __init__(self):
        self.sent = None
        self._done = False
        self.deferred = False

    def is_done(self):
        return self._done

    async def send_message(self, content=None, **kw):
        self._done = True
        self.sent = content or kw.get("embed")

    async def defer(self, *a, **kw):
        self._done = True
        self.deferred = True

    async def edit_message(self, **kw):
        self._done = True

    async def send_modal(self, modal):
        self._done = True
        self.sent = f"modal:{modal.title}"


class FakeFollowup:
    def __init__(self, parent):
        self.parent = parent

    async def send(self, content=None, **kw):
        self.parent.sent = content or kw.get("embed")


class FakeInteraction:
    """A stand-in Interaction good enough for read-only commands."""

    def __init__(self, real: discord.Interaction):
        self.user = real.user
        self.guild = real.guild
        self.channel = real.channel
        self.client = real.client
        self.guild_id = real.guild_id
        self.response = FakeResponse()
        self.followup = FakeFollowup(self.response)

    @property
    def created_at(self):
        return discord.utils.utcnow()


def walk(cmd, prefix=""):
    if isinstance(cmd, app_commands.Group):
        for sub in cmd.commands:
            yield from walk(sub, f"{prefix}{cmd.name} ")
    else:
        yield f"{prefix}{cmd.name}", cmd


def dig(data: dict, path: str):
    cur = data
    for part in path.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


class TestAll(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    # ---------------- individual checks ----------------
    def check_callback(self, cmd) -> tuple[str, str]:
        cb = getattr(cmd, "callback", None)
        if cb is None:
            return FAIL, "no callback attached"
        if not inspect.iscoroutinefunction(cb):
            return FAIL, "callback is not async"
        if cmd.binding is None:
            return FAIL, "not bound to a cog"
        if not getattr(cmd, "description", ""):
            return FAIL, "missing description"
        if len(cmd.description) > 100:
            return FAIL, f"description too long ({len(cmd.description)})"
        if len(cmd.parameters) > 25:
            return FAIL, f"too many options ({len(cmd.parameters)})"
        for p in cmd.parameters:
            if len(p.description) > 100:
                return FAIL, f"option '{p.name}' description too long"
        return OK, ""

    def check_perms(self, cmd, itx) -> tuple[str, str]:
        needed = {}
        for c in getattr(cmd, "checks", []):
            closure = getattr(c, "__closure__", None) or ()
            for cell in closure:
                v = cell.cell_contents
                if isinstance(v, dict) and v and all(isinstance(x, bool) for x in v.values()):
                    needed.update(v)
        if not needed:
            return OK, ""
        me = itx.guild.me.guild_permissions
        author = itx.user.guild_permissions
        missing_bot = [k for k, v in needed.items() if v and not getattr(me, k, False)]
        missing_you = [k for k, v in needed.items() if v and not getattr(author, k, False)]
        if missing_bot:
            return BLOCK, "bot lacks: " + ", ".join(missing_bot)
        if missing_you:
            return WARN, "you lack: " + ", ".join(missing_you)
        return OK, ""

    def check_config(self, qname, guild_id) -> tuple[str, str]:
        dep = CONFIG_DEPS.get(qname)
        if not dep:
            return OK, ""
        file, path, hint = dep
        data = store.guild(file, guild_id)
        val = dig(data, path)
        if val in (None, [], {}, 0):
            return WARN, f"not configured — run `{hint}`"
        return OK, ""

    async def smoke(self, cmd, itx) -> tuple[str, str]:
        """Actually run a safe command with default args."""
        fake = FakeInteraction(itx)
        kwargs = {}
        for p in cmd.parameters:
            if p.required:
                if p.type is discord.AppCommandOptionType.string:
                    kwargs[p.name] = "test"
                elif p.type is discord.AppCommandOptionType.integer:
                    kwargs[p.name] = 1
                elif p.type is discord.AppCommandOptionType.boolean:
                    kwargs[p.name] = False
                elif p.type is discord.AppCommandOptionType.user:
                    kwargs[p.name] = itx.user
                else:
                    return SKIP, f"needs '{p.name}'"
        try:
            await asyncio.wait_for(cmd.callback(cmd.binding, fake, **kwargs), timeout=12)
        except asyncio.TimeoutError:
            return WARN, "timed out (>12s) — likely a slow API"
        except TypeError as e:
            return FAIL, f"bad signature: {e}"
        except Exception as e:
            return FAIL, f"{type(e).__name__}: {str(e)[:80]}"
        if fake.response.sent is None and not fake.response.deferred:
            return WARN, "ran but sent no response"
        return OK, "executed"

    async def check_apis(self) -> dict:
        results = {}

        async def probe(name, url):
            t0 = time.perf_counter()
            try:
                timeout = aiohttp.ClientTimeout(total=10)
                async with aiohttp.ClientSession(timeout=timeout, headers=checks.HTTP_HEADERS) as s:
                    async with s.get(url) as r:
                        ms = int((time.perf_counter() - t0) * 1000)
                        if r.status == 200:
                            results[name] = (OK, f"{r.status} · {ms}ms")
                        else:
                            results[name] = (WARN, f"HTTP {r.status}")
            except asyncio.TimeoutError:
                results[name] = (FAIL, "timeout")
            except Exception as e:
                results[name] = (FAIL, type(e).__name__)

        await asyncio.gather(*(probe(n, u) for n, (u, _) in APIS.items()))
        return results

    def check_env(self) -> list[tuple[str, str, str]]:
        rows = []
        try:
            import yt_dlp  # noqa
            rows.append((OK, "yt-dlp", "installed"))
        except ImportError:
            rows.append((WARN, "yt-dlp", "missing — /music play won't work"))
        try:
            import nacl  # noqa
            rows.append((OK, "PyNaCl", "installed"))
        except ImportError:
            rows.append((WARN, "PyNaCl", "missing — bot can't join voice"))
        if shutil.which("ffmpeg"):
            rows.append((OK, "FFmpeg", "found on PATH"))
        else:
            rows.append((WARN, "FFmpeg", "not on PATH — no audio playback"))
        # datastore write test
        try:
            store.load("_selftest", {})["ts"] = time.time()
            store.save("_selftest")
            rows.append((OK, "Datastore", "read/write OK"))
        except Exception as e:
            rows.append((FAIL, "Datastore", f"{type(e).__name__}: {e}"))
        # owner configured?
        rows.append((OK, "OWNER_ID", "set") if checks.owner_id()
                    else (WARN, "OWNER_ID", "not set — owner commands locked"))
        # intents
        i = self.bot.intents
        rows.append((OK, "Members intent", "enabled") if i.members
                    else (FAIL, "Members intent", "DISABLED — enable in dev portal"))
        rows.append((OK, "Message content", "enabled") if i.message_content
                    else (FAIL, "Message content", "DISABLED — AFK/levels/anti-swear break"))
        return rows

    # ---------------- the command ----------------
    @app_commands.command(name="testall", description="Run a full self-test of every command and DM you a report.")
    @app_commands.describe(deep="Also execute safe commands for real (slower, more accurate)",
                           post_here="Post the summary in this channel instead of DM")
    @checks.is_owner()
    async def testall(self, itx: discord.Interaction, deep: bool = True, post_here: bool = False):
        await itx.response.defer(ephemeral=True)
        started = time.perf_counter()

        all_cmds = []
        for c in self.bot.tree.get_commands():
            all_cmds.extend(walk(c))
        all_cmds.sort(key=lambda x: x[0])

        results = []   # (status, qualified_name, cog, note)
        for qname, cmd in all_cmds:
            cog = cmd.binding.__class__.__name__ if cmd.binding else "?"

            status, note = self.check_callback(cmd)
            if status == FAIL:
                results.append((FAIL, qname, cog, note))
                continue

            pstatus, pnote = self.check_perms(cmd, itx)
            cstatus, cnote = self.check_config(qname, itx.guild.id)

            if qname in DESTRUCTIVE or qname.split()[0] in DESTRUCTIVE:
                results.append((SKIP, qname, cog, "destructive — validated, not executed"))
                continue
            if pstatus in (BLOCK, WARN):
                results.append((pstatus, qname, cog, pnote))
                continue
            if cstatus == WARN:
                results.append((WARN, qname, cog, cnote))
                continue

            if deep and qname in SMOKE:
                sstatus, snote = await self.smoke(cmd, itx)
                results.append((sstatus, qname, cog, snote))
            else:
                results.append((OK, qname, cog, "validated"))

        apis = await self.check_apis()
        env = self.check_env()
        elapsed = time.perf_counter() - started

        counts = {s: sum(1 for r in results if r[0] == s) for s in (OK, WARN, BLOCK, FAIL, SKIP)}
        total = len(results)
        health = int((counts[OK] + counts[SKIP]) / total * 100) if total else 0

        # ---------- summary embed ----------
        e = checks.embed(
            "🧪 Bot Self-Test Report",
            f"Tested **{total}** commands in **{elapsed:.1f}s** · Health **{health}%**",
            checks.OK if counts[FAIL] == 0 else checks.BAD)
        e.add_field(name=f"{OK} Working", value=str(counts[OK]))
        e.add_field(name=f"{WARN} Needs setup", value=str(counts[WARN]))
        e.add_field(name=f"{FAIL} Broken", value=str(counts[FAIL]))
        e.add_field(name=f"{BLOCK} Perm-blocked", value=str(counts[BLOCK]))
        e.add_field(name=f"{SKIP} Skipped (destructive)", value=str(counts[SKIP]))
        e.add_field(name="Mode", value="Deep (executed)" if deep else "Static")

        broken = [r for r in results if r[0] == FAIL]
        if broken:
            e.add_field(name="❌ Broken commands",
                        value="\n".join(f"`/{n}` — {note}" for _, n, _, note in broken[:10])[:1024],
                        inline=False)
        needs = [r for r in results if r[0] == WARN]
        if needs:
            e.add_field(name="⚠️ Needs attention",
                        value="\n".join(f"`/{n}` — {note}" for _, n, _, note in needs[:8])[:1024],
                        inline=False)

        api_bad = [f"{v[0]} {k} ({v[1]})" for k, v in apis.items() if v[0] != OK]
        e.add_field(name="🌐 External APIs",
                    value=(f"{sum(1 for v in apis.values() if v[0]==OK)}/{len(apis)} reachable"
                           + ("\n" + "\n".join(api_bad[:5]) if api_bad else "")),
                    inline=False)
        env_bad = [f"{s} **{n}** — {d}" for s, n, d in env if s != OK]
        e.add_field(name="🖥️ Environment",
                    value="\n".join(env_bad) if env_bad else "✅ All good", inline=False)
        e.set_footer(text="Full per-command breakdown attached as testall_report.md")

        # ---------- full markdown report ----------
        lines = [
            "# Bot Self-Test Report", "",
            f"- Generated: {discord.utils.utcnow():%Y-%m-%d %H:%M UTC}",
            f"- Server: {itx.guild.name} ({itx.guild.id})",
            f"- Duration: {elapsed:.1f}s · Mode: {'deep' if deep else 'static'}",
            f"- Commands tested: **{total}** · Health: **{health}%**", "",
            "| Status | Meaning | Count |", "|---|---|---|",
            f"| {OK} | Working | {counts[OK]} |",
            f"| {WARN} | Needs setup / your perms | {counts[WARN]} |",
            f"| {BLOCK} | Bot lacks permission | {counts[BLOCK]} |",
            f"| {FAIL} | Broken — needs a code fix | {counts[FAIL]} |",
            f"| {SKIP} | Destructive, validated but not executed | {counts[SKIP]} |", "",
            "## Environment", "", "| Status | Item | Detail |", "|---|---|---|",
        ]
        lines += [f"| {s} | {n} | {d} |" for s, n, d in env]
        lines += ["", "## External APIs", "", "| Status | Service | Result | Used by |", "|---|---|---|---|"]
        for name, (st, detail) in apis.items():
            used = ", ".join(f"`{u}`" for u in APIS[name][1])
            lines.append(f"| {st} | {name} | {detail} | {used} |")

        by_cog: dict[str, list] = {}
        for st, n, cog, note in results:
            by_cog.setdefault(cog, []).append((st, n, note))
        lines += ["", "## Commands by category", ""]
        for cog in sorted(by_cog):
            rows = by_cog[cog]
            good = sum(1 for r in rows if r[0] in (OK, SKIP))
            lines += [f"### {cog} — {good}/{len(rows)} healthy", "",
                      "| Status | Command | Note |", "|---|---|---|"]
            lines += [f"| {st} | `/{n}` | {note or '—'} |" for st, n, note in rows]
            lines.append("")

        report = discord.File(io.BytesIO("\n".join(lines).encode()), filename="testall_report.md")

        if post_here:
            await itx.followup.send(embed=e, file=report, ephemeral=True)
        else:
            try:
                await itx.user.send(embed=e, file=report)
                await itx.followup.send("📬 Report sent to your DMs.", ephemeral=True)
            except discord.HTTPException:
                await itx.followup.send(
                    "Couldn't DM you (DMs closed) — here it is instead:",
                    embed=e, file=report, ephemeral=True)

    @app_commands.command(name="testcommand", description="Deep-test a single command by name.")
    @checks.is_owner()
    async def testcommand(self, itx: discord.Interaction, command: str):
        await itx.response.defer(ephemeral=True)
        target = None
        for c in self.bot.tree.get_commands():
            for qname, cmd in walk(c):
                if qname == command.strip().lstrip("/"):
                    target = (qname, cmd)
        if not target:
            return await itx.followup.send(f"❌ No command named `/{command}`.", ephemeral=True)
        qname, cmd = target

        rows = []
        st, note = self.check_callback(cmd)
        rows.append((st, "Callback & signature", note or "valid"))
        st, note = self.check_perms(cmd, itx)
        rows.append((st, "Permissions", note or "all present"))
        st, note = self.check_config(qname, itx.guild.id)
        rows.append((st, "Configuration", note or "no setup required"))
        if qname in DESTRUCTIVE:
            rows.append((SKIP, "Execution", "destructive — not run"))
        else:
            st, note = await self.smoke(cmd, itx)
            rows.append((st, "Live execution", note))

        e = checks.embed(f"🔬 Test — /{qname}",
                         "\n".join(f"{s} **{label}** — {d}" for s, label, d in rows))
        e.add_field(name="Cog", value=cmd.binding.__class__.__name__ if cmd.binding else "?")
        e.add_field(name="Options", value=str(len(cmd.parameters)))
        e.add_field(name="Description", value=cmd.description[:1000], inline=False)
        await itx.followup.send(embed=e, ephemeral=True)

    @testcommand.autocomplete("command")
    async def ac(self, itx: discord.Interaction, current: str):
        cur = (current or "").lower().lstrip("/")
        names = []
        for c in self.bot.tree.get_commands():
            names.extend(n for n, _ in walk(c))
        return [app_commands.Choice(name=f"/{n}", value=n) for n in sorted(names) if cur in n][:25]


async def setup(bot):
    await bot.add_cog(TestAll(bot))
