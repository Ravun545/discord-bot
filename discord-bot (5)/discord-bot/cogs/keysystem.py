"""
Script / license key system: generate, redeem, blacklist, HWID, scripts, webhooks.
Everything is stored locally in data/keys.json.
"""
import secrets
import string
import time

import discord
from discord import app_commands
from discord.ext import commands

from core import checks, store

FILE = "keys"


def db() -> dict:
    d = store.load(FILE, {})
    d.setdefault("keys", {})          # key -> {...}
    d.setdefault("scripts", {})       # name -> {...}
    d.setdefault("users", {})         # user_id -> {"keys": [], "linked": hwid}
    d.setdefault("blacklist", {"users": {}, "hwids": {}})
    d.setdefault("config", {})
    return d


def gen_key(prefix="KEY") -> str:
    body = "-".join("".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(5))
                    for _ in range(4))
    return f"{prefix}-{body}"


class KeySystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    key_g = app_commands.Group(name="key", description="License key management")
    script_g = app_commands.Group(name="script", description="Script management")

    # ================= keys =================
    @key_g.command(name="generate", description="Generate a license key.")
    @app_commands.checks.has_permissions(administrator=True)
    async def generate(self, itx: discord.Interaction, days: int = 30, script: str = "default",
                       note: str = "", user: discord.Member = None):
        d = db()
        k = gen_key()
        d["keys"][k] = {"script": script, "created": time.time(),
                        "expires": time.time() + days * 86400 if days > 0 else 0,
                        "note": note, "owner": user.id if user else None,
                        "hwid": None, "status": "active", "logs": []}
        if user:
            d["users"].setdefault(str(user.id), {"keys": []})["keys"].append(k)
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed(
            "🔑 Key generated", f"`{k}`\nScript: **{script}**\nDuration: **{days}d**", checks.OK), ephemeral=True)
        if user:
            try:
                await user.send(embed=checks.embed("🔑 Your key", f"`{k}`\nScript: **{script}**", checks.OK))
            except discord.HTTPException:
                pass

    @key_g.command(name="bulkgen", description="Generate multiple keys at once.")
    @app_commands.checks.has_permissions(administrator=True)
    async def bulkgen(self, itx: discord.Interaction, amount: app_commands.Range[int, 1, 50],
                      days: int = 30, script: str = "default"):
        d = db()
        made = []
        for _ in range(amount):
            k = gen_key()
            d["keys"][k] = {"script": script, "created": time.time(),
                            "expires": time.time() + days * 86400 if days > 0 else 0,
                            "note": "bulk", "owner": None, "hwid": None,
                            "status": "active", "logs": []}
            made.append(k)
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed(
            f"🔑 {amount} keys generated", "```\n" + "\n".join(made) + "\n```", checks.OK), ephemeral=True)

    @key_g.command(name="redeem", description="Redeem a key to your account.")
    async def redeem(self, itx: discord.Interaction, key: str):
        d = db()
        k = d["keys"].get(key)
        if not k:
            return await itx.response.send_message("❌ Invalid key.", ephemeral=True)
        if str(itx.user.id) in d["blacklist"]["users"]:
            return await itx.response.send_message("🚫 You are blacklisted.", ephemeral=True)
        if k["owner"] and k["owner"] != itx.user.id:
            return await itx.response.send_message("❌ Key already claimed.", ephemeral=True)
        k["owner"] = itx.user.id
        k["logs"].append({"action": "redeem", "user": itx.user.id, "at": time.time()})
        d["users"].setdefault(str(itx.user.id), {"keys": []})["keys"].append(key)
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed(
            "✅ Key redeemed", f"Script: **{k['script']}**", checks.OK), ephemeral=True)

    @key_g.command(name="info", description="Look up a key.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def info(self, itx: discord.Interaction, key: str):
        k = db()["keys"].get(key)
        if not k:
            return await itx.response.send_message("Key not found.", ephemeral=True)
        exp = f"<t:{int(k['expires'])}:R>" if k["expires"] else "Lifetime"
        owner = f"<@{k['owner']}>" if k["owner"] else "unclaimed"
        await itx.response.send_message(embed=checks.embed(
            "🔎 Key info",
            f"`{key}`\nScript: **{k['script']}**\nStatus: **{k['status']}**\n"
            f"Owner: {owner}\nHWID: `{k['hwid'] or 'unlinked'}`\n"
            f"Expires: {exp}\nNote: {k['note'] or '—'}"), ephemeral=True)

    @key_g.command(name="logs", description="View a key's activity log.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def logs(self, itx: discord.Interaction, key: str):
        k = db()["keys"].get(key)
        if not k:
            return await itx.response.send_message("Key not found.", ephemeral=True)
        body = "\n".join(f"<t:{int(l['at'])}:f> — **{l['action']}** by <@{l['user']}>"
                         for l in k["logs"][-15:]) or "No activity."
        await itx.response.send_message(embed=checks.embed("📜 Key logs", body), ephemeral=True)

    @key_g.command(name="delete", description="Delete a key.")
    @app_commands.checks.has_permissions(administrator=True)
    async def delete(self, itx: discord.Interaction, key: str):
        db()["keys"].pop(key, None)
        store.save(FILE)
        await itx.response.send_message("🗑️ Key deleted.", ephemeral=True)

    @key_g.command(name="suspend", description="Suspend / unsuspend a key.")
    @app_commands.checks.has_permissions(administrator=True)
    async def suspend(self, itx: discord.Interaction, key: str, suspended: bool = True):
        k = db()["keys"].get(key)
        if not k:
            return await itx.response.send_message("Key not found.", ephemeral=True)
        k["status"] = "suspended" if suspended else "active"
        store.save(FILE)
        await itx.response.send_message(f"Key is now **{k['status']}**.", ephemeral=True)

    @key_g.command(name="freeze", description="Freeze / unfreeze a key's expiry timer.")
    @app_commands.checks.has_permissions(administrator=True)
    async def freeze(self, itx: discord.Interaction, key: str, frozen: bool = True):
        k = db()["keys"].get(key)
        if not k:
            return await itx.response.send_message("Key not found.", ephemeral=True)
        k["frozen"] = frozen
        store.save(FILE)
        await itx.response.send_message(f"❄️ Frozen: **{frozen}**", ephemeral=True)

    @key_g.command(name="extend", description="Extend a key's expiry by X days.")
    @app_commands.checks.has_permissions(administrator=True)
    async def extend(self, itx: discord.Interaction, key: str, days: int):
        k = db()["keys"].get(key)
        if not k:
            return await itx.response.send_message("Key not found.", ephemeral=True)
        base = max(k["expires"], time.time()) if k["expires"] else time.time()
        k["expires"] = base + days * 86400
        store.save(FILE)
        await itx.response.send_message(f"⏩ Extended by **{days}d**.", ephemeral=True)

    @key_g.command(name="setexpiry", description="Set a key's expiry in days from now.")
    @app_commands.checks.has_permissions(administrator=True)
    async def setexpiry(self, itx: discord.Interaction, key: str, days: int):
        k = db()["keys"].get(key)
        if not k:
            return await itx.response.send_message("Key not found.", ephemeral=True)
        k["expires"] = time.time() + days * 86400 if days > 0 else 0
        store.save(FILE)
        await itx.response.send_message("📅 Expiry updated.", ephemeral=True)

    @key_g.command(name="resethwid", description="Reset the HWID bound to a key.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def resethwid(self, itx: discord.Interaction, key: str):
        k = db()["keys"].get(key)
        if not k:
            return await itx.response.send_message("Key not found.", ephemeral=True)
        k["hwid"] = None
        k["logs"].append({"action": "hwid_reset", "user": itx.user.id, "at": time.time()})
        store.save(FILE)
        await itx.response.send_message("🔄 HWID reset.", ephemeral=True)

    @key_g.command(name="link", description="Link a HWID to your key.")
    async def link(self, itx: discord.Interaction, key: str, hwid: str):
        k = db()["keys"].get(key)
        if not k or k["owner"] != itx.user.id:
            return await itx.response.send_message("Key not found or not yours.", ephemeral=True)
        if hwid in db()["blacklist"]["hwids"]:
            return await itx.response.send_message("🚫 HWID blacklisted.", ephemeral=True)
        k["hwid"] = hwid
        store.save(FILE)
        await itx.response.send_message("🔗 HWID linked.", ephemeral=True)

    @key_g.command(name="unlink", description="Unlink your HWID.")
    async def unlink(self, itx: discord.Interaction, key: str):
        k = db()["keys"].get(key)
        if not k or k["owner"] != itx.user.id:
            return await itx.response.send_message("Key not found or not yours.", ephemeral=True)
        k["hwid"] = None
        store.save(FILE)
        await itx.response.send_message("🔓 Unlinked.", ephemeral=True)

    @key_g.command(name="lookupuser", description="See a user's keys.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def lookupuser(self, itx: discord.Interaction, user: discord.Member):
        u = db()["users"].get(str(user.id), {"keys": []})
        body = "\n".join(f"`{k}`" for k in u["keys"]) or "No keys."
        await itx.response.send_message(embed=checks.embed(f"🔑 Keys — {user}", body), ephemeral=True)

    @key_g.command(name="deleteuserkeys", description="Delete all of a user's keys.")
    @app_commands.checks.has_permissions(administrator=True)
    async def deleteuserkeys(self, itx: discord.Interaction, user: discord.Member):
        d = db()
        u = d["users"].pop(str(user.id), {"keys": []})
        for k in u["keys"]:
            d["keys"].pop(k, None)
        store.save(FILE)
        await itx.response.send_message(f"🗑️ Deleted **{len(u['keys'])}** keys.", ephemeral=True)

    @key_g.command(name="export", description="Export all keys as a text file.")
    @app_commands.checks.has_permissions(administrator=True)
    async def export(self, itx: discord.Interaction):
        import io
        d = db()["keys"]
        content = "\n".join(f"{k} | {v['script']} | {v['status']}" for k, v in d.items())
        f = discord.File(io.BytesIO(content.encode()), filename="keys.txt")
        await itx.response.send_message(file=f, ephemeral=True)

    @key_g.command(name="blacklist-user", description="Blacklist a user from the key system.")
    @app_commands.checks.has_permissions(administrator=True)
    async def bl_user(self, itx: discord.Interaction, user: discord.Member, reason: str = "", remove: bool = False):
        b = db()["blacklist"]["users"]
        if remove:
            b.pop(str(user.id), None)
        else:
            b[str(user.id)] = reason
        store.save(FILE)
        await itx.response.send_message(
            f"{'✅ Unblacklisted' if remove else '🚫 Blacklisted'} {user.mention}", ephemeral=True)

    @key_g.command(name="blacklist-hwid", description="Blacklist a HWID.")
    @app_commands.checks.has_permissions(administrator=True)
    async def bl_hwid(self, itx: discord.Interaction, hwid: str, reason: str = "", remove: bool = False):
        b = db()["blacklist"]["hwids"]
        if remove:
            b.pop(hwid, None)
        else:
            b[hwid] = reason
        store.save(FILE)
        await itx.response.send_message("✅ Updated HWID blacklist.", ephemeral=True)

    @key_g.command(name="killswitch", description="Suspend every key immediately.")
    @checks.is_owner()
    async def killswitch(self, itx: discord.Interaction, confirm: bool = False):
        if not confirm:
            return await itx.response.send_message("Run again with `confirm: True`.", ephemeral=True)
        d = db()
        for k in d["keys"].values():
            k["status"] = "suspended"
        store.save(FILE)
        await itx.response.send_message(f"🛑 Killswitch: {len(d['keys'])} keys suspended.", ephemeral=True)

    @key_g.command(name="compensate", description="Extend everyone's keys by X days.")
    @app_commands.checks.has_permissions(administrator=True)
    async def compensate(self, itx: discord.Interaction, days: int):
        d = db()
        for k in d["keys"].values():
            if k["expires"]:
                k["expires"] += days * 86400
        store.save(FILE)
        await itx.response.send_message(f"🎁 All keys extended by **{days}d**.", ephemeral=True)

    @key_g.command(name="webhook", description="Set the key-system log webhook.")
    @app_commands.checks.has_permissions(administrator=True)
    async def webhook(self, itx: discord.Interaction, url: str):
        db()["config"]["webhook"] = url
        store.save(FILE)
        await itx.response.send_message("🔗 Webhook saved.", ephemeral=True)

    @key_g.command(name="apikey", description="Generate an API key for your panel.")
    @checks.is_owner()
    async def apikey(self, itx: discord.Interaction):
        k = secrets.token_urlsafe(32)
        db()["config"]["api_key"] = k
        store.save(FILE)
        await itx.response.send_message(f"🔐 API key: ||`{k}`||", ephemeral=True)

    # ================= scripts =================
    @script_g.command(name="create", description="Create a script entry.")
    @app_commands.checks.has_permissions(administrator=True)
    async def s_create(self, itx: discord.Interaction, name: str, description: str = "", version: str = "1.0.0"):
        db()["scripts"][name] = {"description": description, "version": version,
                                 "public": False, "created": time.time(), "logs": []}
        store.save(FILE)
        await itx.response.send_message(embed=checks.embed("📜 Script created", name, checks.OK), ephemeral=True)

    @script_g.command(name="delete", description="Delete a script.")
    @app_commands.checks.has_permissions(administrator=True)
    async def s_delete(self, itx: discord.Interaction, name: str):
        db()["scripts"].pop(name, None)
        store.save(FILE)
        await itx.response.send_message("🗑️ Deleted.", ephemeral=True)

    @script_g.command(name="info", description="View script info.")
    async def s_info(self, itx: discord.Interaction, name: str):
        s = db()["scripts"].get(name)
        if not s:
            return await itx.response.send_message("Script not found.", ephemeral=True)
        keys = sum(1 for k in db()["keys"].values() if k["script"] == name)
        await itx.response.send_message(embed=checks.embed(
            f"📜 {name}", f"{s['description']}\nVersion: **{s['version']}**\n"
                          f"Public: **{s['public']}**\nKeys issued: **{keys}**"))

    @script_g.command(name="list", description="List all scripts.")
    async def s_list(self, itx: discord.Interaction):
        s = db()["scripts"]
        body = "\n".join(f"**{n}** v{v['version']} {'🌐' if v['public'] else '🔒'}" for n, v in s.items()) or "None."
        await itx.response.send_message(embed=checks.embed("📜 Scripts", body))

    @script_g.command(name="publish", description="Make a script public or private.")
    @app_commands.checks.has_permissions(administrator=True)
    async def s_publish(self, itx: discord.Interaction, name: str, public: bool = True):
        s = db()["scripts"].get(name)
        if not s:
            return await itx.response.send_message("Script not found.", ephemeral=True)
        s["public"] = public
        store.save(FILE)
        await itx.response.send_message(f"{'🌐 Published' if public else '🔒 Made private'} **{name}**.", ephemeral=True)

    @script_g.command(name="setversion", description="Set a script's version.")
    @app_commands.checks.has_permissions(administrator=True)
    async def s_setversion(self, itx: discord.Interaction, name: str, version: str):
        s = db()["scripts"].get(name)
        if not s:
            return await itx.response.send_message("Script not found.", ephemeral=True)
        s.setdefault("history", []).append(s["version"])
        s["version"] = version
        store.save(FILE)
        await itx.response.send_message(f"🔖 **{name}** is now v{version}.", ephemeral=True)

    @script_g.command(name="rollback", description="Roll back to the previous version.")
    @app_commands.checks.has_permissions(administrator=True)
    async def s_rollback(self, itx: discord.Interaction, name: str):
        s = db()["scripts"].get(name)
        if not s or not s.get("history"):
            return await itx.response.send_message("Nothing to roll back to.", ephemeral=True)
        s["version"] = s["history"].pop()
        store.save(FILE)
        await itx.response.send_message(f"↩️ Rolled back to v{s['version']}.", ephemeral=True)

    @script_g.command(name="rename", description="Rename a script.")
    @app_commands.checks.has_permissions(administrator=True)
    async def s_rename(self, itx: discord.Interaction, old: str, new: str):
        d = db()
        if old not in d["scripts"]:
            return await itx.response.send_message("Script not found.", ephemeral=True)
        d["scripts"][new] = d["scripts"].pop(old)
        for k in d["keys"].values():
            if k["script"] == old:
                k["script"] = new
        store.save(FILE)
        await itx.response.send_message("✏️ Renamed.", ephemeral=True)

    @script_g.command(name="backup", description="Download a JSON backup of the key system.")
    @checks.is_owner()
    async def s_backup(self, itx: discord.Interaction):
        import io, json
        f = discord.File(io.BytesIO(json.dumps(db(), indent=2).encode()), filename="keys_backup.json")
        await itx.response.send_message(file=f, ephemeral=True)

    @script_g.command(name="setbuyerrole", description="Role given to buyers.")
    @app_commands.checks.has_permissions(administrator=True)
    async def s_buyerrole(self, itx: discord.Interaction, role: discord.Role):
        db()["config"]["buyer_role"] = role.id
        store.save(FILE)
        await itx.response.send_message(f"✅ Buyer role → {role.mention}", ephemeral=True)


async def setup(bot):
    await bot.add_cog(KeySystem(bot))
