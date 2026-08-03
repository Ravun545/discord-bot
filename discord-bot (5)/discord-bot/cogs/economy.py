"""Full economy: balance, work jobs, bank, shop, rob, gamble, etc."""
import random

import discord
from discord import app_commands
from discord.ext import commands

from core import checks, economy as eco

SHOP = {
    "fishing_rod": {"price": 750, "desc": "Improves /fish payouts"},
    "pickaxe": {"price": 900, "desc": "Improves /mine payouts"},
    "rifle": {"price": 1200, "desc": "Improves /hunt payouts"},
    "axe": {"price": 600, "desc": "Improves /chop payouts"},
    "laptop": {"price": 2500, "desc": "Required for /hack"},
    "lockpick": {"price": 1500, "desc": "Better /rob success"},
    "padlock": {"price": 1000, "desc": "Blocks one robbery"},
    "coffee": {"price": 100, "desc": "Just tasty"},
    "pet_cat": {"price": 5000, "desc": "A loyal companion"},
    "vault_key": {"price": 10000, "desc": "Raises your bank limit"},
}

JOBS = [
    ("delivered pizzas", 120, 400), ("wrote some code", 200, 700),
    ("walked dogs", 90, 300), ("streamed for 4 hours", 150, 900),
    ("fixed a car", 250, 800), ("did freelance design", 180, 650),
]


def gather(itx, key, cooldown_s, low, high, verbs, tool=None, tool_bonus=1.6):
    pass  # placeholder replaced below


class Economy(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    eco_g = app_commands.Group(name="eco", description="Economy: bank, items, transfers")
    earn_g = app_commands.Group(name="earn", description="Ways to earn money")

    # ---------- generic gathering helper ----------
    async def _gather(self, itx: discord.Interaction, key: str, cd: int, low: int, high: int,
                      lines: list[str], tool: str | None = None):
        left = eco.cooldown(itx.user.id, key, cd)
        if left:
            return await itx.response.send_message(
                f"⏳ You can `/{key}` again in **{eco.fmt_time(left)}**.", ephemeral=True)
        a = eco.acc(itx.user.id)
        mult = 1.6 if tool and a["inventory"].get(tool) else 1.0
        amount = int(random.randint(low, high) * mult)
        eco.add(itx.user.id, amount)
        text = random.choice(lines).format(amount=eco.money(amount))
        extra = f"\n*🛠️ {tool.replace('_',' ')} bonus applied!*" if mult > 1 else ""
        await itx.response.send_message(embed=checks.embed(f"/{key}", text + extra, checks.OK))

    # ---------- core ----------
    @app_commands.command(description="Check your (or someone's) balance.")
    async def balance(self, itx: discord.Interaction, user: discord.Member = None):
        user = user or itx.user
        a = eco.acc(user.id)
        e = checks.embed(f"💰 {user.display_name}'s Balance")
        e.add_field(name="Wallet", value=eco.money(a["wallet"]))
        e.add_field(name="Bank", value=f"{eco.money(a['bank'])} / {eco.money(a['bank_limit'])}")
        e.add_field(name="Net worth", value=eco.money(a["wallet"] + a["bank"]))
        e.set_thumbnail(url=user.display_avatar.url)
        await itx.response.send_message(embed=e)

    @app_commands.command(description="Claim your daily reward.")
    async def daily(self, itx: discord.Interaction):
        left = eco.cooldown(itx.user.id, "daily", 86400)
        if left:
            return await itx.response.send_message(f"⏳ Next daily in **{eco.fmt_time(left)}**.", ephemeral=True)
        amount = random.randint(1000, 2500)
        eco.add(itx.user.id, amount)
        await itx.response.send_message(embed=checks.embed("🎁 Daily", f"You received **{eco.money(amount)}**!", checks.OK))

    @eco_g.command(description="Claim a free small handout (every 30 min).")
    async def free(self, itx: discord.Interaction):
        await self._gather(itx, "free", 1800, 50, 250, ["You picked up {amount} off the floor."])

    @app_commands.command(description="Work a job for money.")
    async def work(self, itx: discord.Interaction):
        left = eco.cooldown(itx.user.id, "work", 3600)
        if left:
            return await itx.response.send_message(f"⏳ You're tired. Rest **{eco.fmt_time(left)}**.", ephemeral=True)
        job, low, high = random.choice(JOBS)
        amount = random.randint(low, high)
        eco.add(itx.user.id, amount)
        await itx.response.send_message(embed=checks.embed("💼 Work", f"You {job} and earned **{eco.money(amount)}**.", checks.OK))

    @eco_g.command(description="Collect your salary (weekly).")
    async def salary(self, itx: discord.Interaction):
        await self._gather(itx, "salary", 604800, 5000, 12000, ["Payday! You banked {amount}."])

    # ---------- gathering ----------
    @earn_g.command(description="Go mining.")
    async def mine(self, itx: discord.Interaction):
        await self._gather(itx, "mine", 900, 100, 600,
                           ["⛏️ You mined ore worth {amount}.", "⛏️ You found a gem worth {amount}!"], "pickaxe")

    @earn_g.command(description="Go hunting.")
    async def hunt(self, itx: discord.Interaction):
        await self._gather(itx, "hunt", 900, 100, 600,
                           ["🏹 You hunted game worth {amount}.", "🏹 A rare pelt sold for {amount}!"], "rifle")

    @earn_g.command(description="Go fishing.")
    async def fish(self, itx: discord.Interaction):
        await self._gather(itx, "fish", 900, 80, 500,
                           ["🎣 You caught fish worth {amount}.", "🎣 A golden fish! {amount}"], "fishing_rod")

    @earn_g.command(description="Chop some wood.")
    async def chop(self, itx: discord.Interaction):
        await self._gather(itx, "chop", 900, 80, 450, ["🪓 You sold lumber for {amount}."], "axe")

    @earn_g.command(description="Harvest your farm.")
    async def farm(self, itx: discord.Interaction):
        await self._gather(itx, "farm", 3600, 200, 900, ["🌾 Harvest sold for {amount}."])

    @earn_g.command(description="Dig in the dirt.")
    async def dig(self, itx: discord.Interaction):
        await self._gather(itx, "dig", 600, 30, 400, ["🕳️ You dug up {amount}."])

    @earn_g.command(description="Search for loot.")
    async def loot(self, itx: discord.Interaction):
        await self._gather(itx, "loot", 900, 100, 700, ["📦 Loot crate contained {amount}."])

    @earn_g.command(description="Scavenge around town.")
    async def scavenge(self, itx: discord.Interaction):
        await self._gather(itx, "scavenge", 600, 20, 350, ["🔍 You scavenged {amount}."])

    @earn_g.command(description="Dive into a dumpster.")
    async def dumpster(self, itx: discord.Interaction):
        await self._gather(itx, "dumpster", 600, 10, 300, ["🗑️ Gross, but you found {amount}."])

    @earn_g.command(description="Beg for coins.")
    async def beg(self, itx: discord.Interaction):
        await self._gather(itx, "beg", 300, 5, 200, ["🙏 A stranger gave you {amount}."])

    @earn_g.command(description="Pray for a blessing.")
    async def pray(self, itx: discord.Interaction):
        await self._gather(itx, "pray", 1800, 50, 500, ["🙏 Blessed with {amount}."])

    @earn_g.command(description="Cook and sell a meal.")
    async def cook(self, itx: discord.Interaction):
        await self._gather(itx, "cook", 1800, 100, 600, ["🍳 Your dish sold for {amount}."])

    @earn_g.command(description="Stream for donations.")
    async def stream(self, itx: discord.Interaction):
        await self._gather(itx, "stream", 3600, 100, 1500, ["📺 Donations totalled {amount}."])

    @earn_g.command(description="Upload a YouTube video.")
    async def youtube(self, itx: discord.Interaction):
        await self._gather(itx, "youtube", 7200, 200, 2000, ["▶️ Ad revenue: {amount}."])

    @earn_g.command(description="Farm some aura.")
    async def aurafarm(self, itx: discord.Interaction):
        left = eco.cooldown(itx.user.id, "aurafarm", 600)
        if left:
            return await itx.response.send_message(f"⏳ Recharging aura — **{eco.fmt_time(left)}**.", ephemeral=True)
        aura = random.randint(-1000, 5000)
        a = eco.acc(itx.user.id)
        a["aura"] = a.get("aura", 0) + aura
        eco.commit()
        await itx.response.send_message(embed=checks.embed(
            "✨ Aura Farm", f"You {'gained' if aura>=0 else 'lost'} **{abs(aura)}** aura.\nTotal aura: **{a['aura']}**",
            checks.OK if aura >= 0 else checks.BAD))

    # ---------- risky ----------
    @earn_g.command(description="Commit a crime for a risky payout.")
    async def crime(self, itx: discord.Interaction):
        left = eco.cooldown(itx.user.id, "crime", 1800)
        if left:
            return await itx.response.send_message(f"⏳ Lay low for **{eco.fmt_time(left)}**.", ephemeral=True)
        if random.random() < 0.4:
            fine = random.randint(200, 1000)
            eco.add(itx.user.id, -fine)
            return await itx.response.send_message(embed=checks.embed(
                "🚔 Caught!", f"You were fined **{eco.money(fine)}**.", checks.BAD))
        amount = random.randint(500, 2500)
        eco.add(itx.user.id, amount)
        await itx.response.send_message(embed=checks.embed("🕵️ Crime", f"You got away with **{eco.money(amount)}**.", checks.OK))

    @earn_g.command(description="Hack for money (needs a laptop).")
    async def hack(self, itx: discord.Interaction):
        a = eco.acc(itx.user.id)
        if not a["inventory"].get("laptop"):
            return await itx.response.send_message("💻 You need a `laptop` from `/shop`.", ephemeral=True)
        await self._gather(itx, "hack", 3600, 300, 3000, ["💻 You hacked a wallet for {amount}."])

    @earn_g.command(description="Steal from another user's wallet.")
    async def steal(self, itx: discord.Interaction, user: discord.Member):
        await self._do_rob(itx, user)

    @earn_g.command(description="Rob another user.")
    async def rob(self, itx: discord.Interaction, user: discord.Member):
        await self._do_rob(itx, user)

    async def _do_rob(self, itx, user):
        if user.id == itx.user.id:
            return await itx.response.send_message("You can't rob yourself.", ephemeral=True)
        left = eco.cooldown(itx.user.id, "rob", 3600)
        if left:
            return await itx.response.send_message(f"⏳ Cool down **{eco.fmt_time(left)}**.", ephemeral=True)
        target = eco.acc(user.id)
        if target["wallet"] < 200:
            return await itx.response.send_message("They're too broke to rob.", ephemeral=True)
        if target["inventory"].get("padlock"):
            target["inventory"]["padlock"] -= 1
            if target["inventory"]["padlock"] <= 0:
                del target["inventory"]["padlock"]
            eco.commit()
            return await itx.response.send_message(embed=checks.embed(
                "🔐 Blocked", f"{user.mention}'s padlock stopped you!", checks.WARN))
        me = eco.acc(itx.user.id)
        chance = 0.55 if me["inventory"].get("lockpick") else 0.4
        if random.random() < chance:
            amount = random.randint(100, min(target["wallet"], 3000))
            target["wallet"] -= amount
            eco.add(itx.user.id, amount)
            await itx.response.send_message(embed=checks.embed(
                "🤑 Robbery", f"You stole **{eco.money(amount)}** from {user.mention}!", checks.OK))
        else:
            fine = random.randint(100, 800)
            eco.add(itx.user.id, -fine)
            await itx.response.send_message(embed=checks.embed(
                "🚨 Failed", f"You got caught and paid **{eco.money(fine)}**.", checks.BAD))

    @earn_g.command(description="Invest money — high risk, high reward.")
    async def invest(self, itx: discord.Interaction, amount: app_commands.Range[int, 100, None]):
        if not eco.take(itx.user.id, amount):
            return await itx.response.send_message("Not enough money.", ephemeral=True)
        mult = random.choice([0, 0.5, 0.8, 1.2, 1.5, 2.0, 3.0])
        payout = int(amount * mult)
        eco.add(itx.user.id, payout)
        diff = payout - amount
        await itx.response.send_message(embed=checks.embed(
            "📈 Investment", f"Multiplier **x{mult}** → you {'gained' if diff>=0 else 'lost'} **{eco.money(abs(diff))}**.",
            checks.OK if diff >= 0 else checks.BAD))

    @earn_g.command(name="questionheist", description="Answer a question to pull off a heist.")
    async def questionheist(self, itx: discord.Interaction):
        left = eco.cooldown(itx.user.id, "heist", 3600)
        if left:
            return await itx.response.send_message(f"⏳ Next heist in **{eco.fmt_time(left)}**.", ephemeral=True)
        a, b = random.randint(11, 40), random.randint(11, 40)
        answer = a * b
        options = random.sample([answer, answer + random.randint(1, 40), answer - random.randint(1, 40),
                                 answer + random.randint(41, 90)], 4)

        view = discord.ui.View(timeout=25)
        for opt in options:
            btn = discord.ui.Button(label=str(opt), style=discord.ButtonStyle.secondary)

            async def cb(i: discord.Interaction, value=opt):
                if i.user.id != itx.user.id:
                    return await i.response.send_message("Not your heist!", ephemeral=True)
                if value == answer:
                    prize = random.randint(2000, 8000)
                    eco.add(i.user.id, prize)
                    await i.response.edit_message(embed=checks.embed(
                        "💣 Heist success", f"Correct! You escaped with **{eco.money(prize)}**.", checks.OK), view=None)
                else:
                    loss = random.randint(500, 2000)
                    eco.add(i.user.id, -loss)
                    await i.response.edit_message(embed=checks.embed(
                        "🚔 Heist failed", f"Wrong! Answer was **{answer}**. You lost **{eco.money(loss)}**.", checks.BAD), view=None)

            btn.callback = cb
            view.add_item(btn)
        await itx.response.send_message(embed=checks.embed(
            "💣 Heist", f"Crack the safe: **{a} × {b} = ?** (25s)", checks.WARN), view=view)

    # ---------- transfers & bank ----------
    @app_commands.command(description="Give money to another user.")
    async def give(self, itx: discord.Interaction, user: discord.Member, amount: app_commands.Range[int, 1, None]):
        if not eco.take(itx.user.id, amount):
            return await itx.response.send_message("Not enough money.", ephemeral=True)
        eco.add(user.id, amount)
        await itx.response.send_message(embed=checks.embed(
            "💸 Transfer", f"{itx.user.mention} gave **{eco.money(amount)}** to {user.mention}", checks.OK))

    @eco_g.command(description="Alias of /give.")
    async def transfer(self, itx: discord.Interaction, user: discord.Member, amount: app_commands.Range[int, 1, None]):
        await self.give.callback(self, itx, user, amount)

    @eco_g.command(description="Gift money anonymously.")
    async def gift(self, itx: discord.Interaction, user: discord.Member, amount: app_commands.Range[int, 1, None]):
        if not eco.take(itx.user.id, amount):
            return await itx.response.send_message("Not enough money.", ephemeral=True)
        eco.add(user.id, amount)
        await itx.response.send_message(f"🎁 An anonymous gift of **{eco.money(amount)}** was sent to {user.mention}!")

    @eco_g.command(description="View your bank.")
    async def bank(self, itx: discord.Interaction):
        a = eco.acc(itx.user.id)
        await itx.response.send_message(embed=checks.embed(
            "🏦 Bank", f"Stored: **{eco.money(a['bank'])}**\nLimit: **{eco.money(a['bank_limit'])}**"))

    @eco_g.command(description="Deposit money into the bank.")
    async def deposit(self, itx: discord.Interaction, amount: int):
        a = eco.acc(itx.user.id)
        space = a["bank_limit"] - a["bank"]
        amount = min(amount, a["wallet"], space)
        if amount <= 0:
            return await itx.response.send_message("Nothing to deposit (or bank is full).", ephemeral=True)
        a["wallet"] -= amount
        a["bank"] += amount
        eco.commit()
        await itx.response.send_message(embed=checks.embed("🏦 Deposited", eco.money(amount), checks.OK))

    @eco_g.command(description="Withdraw money from the bank.")
    async def withdraw(self, itx: discord.Interaction, amount: int):
        a = eco.acc(itx.user.id)
        amount = min(amount, a["bank"])
        if amount <= 0:
            return await itx.response.send_message("Nothing to withdraw.", ephemeral=True)
        a["bank"] -= amount
        a["wallet"] += amount
        eco.commit()
        await itx.response.send_message(embed=checks.embed("🏦 Withdrew", eco.money(amount), checks.OK))

    @eco_g.command(description="Upgrade your bank vault limit.")
    async def vault(self, itx: discord.Interaction):
        a = eco.acc(itx.user.id)
        cost = a["bank_limit"] // 2
        if not eco.take(itx.user.id, cost):
            return await itx.response.send_message(f"Upgrade costs **{eco.money(cost)}**.", ephemeral=True)
        a["bank_limit"] = int(a["bank_limit"] * 1.5)
        eco.commit()
        await itx.response.send_message(embed=checks.embed(
            "🔐 Vault upgraded", f"New limit: **{eco.money(a['bank_limit'])}**", checks.OK))

    # ---------- shop & items ----------
    @app_commands.command(description="View the item shop.")
    async def shop(self, itx: discord.Interaction):
        body = "\n".join(f"**{k}** — {eco.money(v['price'])}\n*{v['desc']}*" for k, v in SHOP.items())
        await itx.response.send_message(embed=checks.embed("🛒 Shop", body))

    @app_commands.command(description="Buy an item from the shop.")
    @app_commands.describe(item="Item name from /shop")
    async def buy(self, itx: discord.Interaction, item: str, quantity: app_commands.Range[int, 1, 100] = 1):
        item = item.lower().replace(" ", "_")
        if item not in SHOP:
            return await itx.response.send_message("Unknown item. Check `/shop`.", ephemeral=True)
        cost = SHOP[item]["price"] * quantity
        if not eco.take(itx.user.id, cost):
            return await itx.response.send_message(f"You need **{eco.money(cost)}**.", ephemeral=True)
        a = eco.acc(itx.user.id)
        a["inventory"][item] = a["inventory"].get(item, 0) + quantity
        eco.commit()
        await itx.response.send_message(embed=checks.embed(
            "🛍️ Purchased", f"{quantity}× **{item}** for {eco.money(cost)}", checks.OK))

    @buy.autocomplete("item")
    async def buy_ac(self, itx: discord.Interaction, current: str):
        return [app_commands.Choice(name=k, value=k) for k in SHOP if current.lower() in k][:25]

    @eco_g.command(description="Sell an item back for half price.")
    async def sell(self, itx: discord.Interaction, item: str, quantity: app_commands.Range[int, 1, 100] = 1):
        item = item.lower().replace(" ", "_")
        a = eco.acc(itx.user.id)
        if a["inventory"].get(item, 0) < quantity:
            return await itx.response.send_message("You don't have that many.", ephemeral=True)
        a["inventory"][item] -= quantity
        if a["inventory"][item] <= 0:
            del a["inventory"][item]
        payout = SHOP.get(item, {"price": 100})["price"] // 2 * quantity
        eco.add(itx.user.id, payout)
        await itx.response.send_message(embed=checks.embed("💵 Sold", f"+{eco.money(payout)}", checks.OK))

    @app_commands.command(description="View your inventory.")
    async def inventory(self, itx: discord.Interaction, user: discord.Member = None):
        user = user or itx.user
        inv = eco.acc(user.id)["inventory"]
        body = "\n".join(f"**{k}** ×{v}" for k, v in inv.items()) or "*Empty*"
        await itx.response.send_message(embed=checks.embed(f"🎒 {user.display_name}'s Inventory", body))

    @eco_g.command(description="Use an item.")
    async def use(self, itx: discord.Interaction, item: str):
        a = eco.acc(itx.user.id)
        item = item.lower().replace(" ", "_")
        if not a["inventory"].get(item):
            return await itx.response.send_message("You don't own that.", ephemeral=True)
        a["inventory"][item] -= 1
        if a["inventory"][item] <= 0:
            del a["inventory"][item]
        eco.commit()
        await itx.response.send_message(embed=checks.embed("✅ Used", f"You used **{item}**.", checks.OK))

    @eco_g.command(description="Trade an item with another user.")
    async def trade(self, itx: discord.Interaction, user: discord.Member, item: str, quantity: int = 1):
        a, b = eco.acc(itx.user.id), eco.acc(user.id)
        item = item.lower().replace(" ", "_")
        if a["inventory"].get(item, 0) < quantity:
            return await itx.response.send_message("You don't have that many.", ephemeral=True)
        a["inventory"][item] -= quantity
        if a["inventory"][item] <= 0:
            del a["inventory"][item]
        b["inventory"][item] = b["inventory"].get(item, 0) + quantity
        eco.commit()
        await itx.response.send_message(embed=checks.embed(
            "🔄 Traded", f"{quantity}× **{item}** → {user.mention}", checks.OK))

    @eco_g.command(description="View your pets.")
    async def pets(self, itx: discord.Interaction):
        inv = eco.acc(itx.user.id)["inventory"]
        pets = {k: v for k, v in inv.items() if k.startswith("pet_")}
        body = "\n".join(f"🐾 {k[4:]} ×{v}" for k, v in pets.items()) or "You have no pets. Buy one in `/shop`!"
        await itx.response.send_message(embed=checks.embed("🐾 Pets", body))

    @eco_g.command(description="Upgrade a tool to the next tier.")
    async def upgrade(self, itx: discord.Interaction, item: str):
        a = eco.acc(itx.user.id)
        item = item.lower().replace(" ", "_")
        if not a["inventory"].get(item):
            return await itx.response.send_message("You don't own that item.", ephemeral=True)
        cost = SHOP.get(item, {"price": 500})["price"]
        if not eco.take(itx.user.id, cost):
            return await itx.response.send_message(f"Upgrade costs {eco.money(cost)}.", ephemeral=True)
        key = f"{item}_level"
        a[key] = a.get(key, 1) + 1
        eco.commit()
        await itx.response.send_message(embed=checks.embed(
            "🔧 Upgraded", f"**{item}** is now level **{a[key]}**.", checks.OK))

    @app_commands.command(description="Money leaderboard.")
    async def leaderboard(self, itx: discord.Interaction):
        rows = eco.leaderboard(10)
        body = "\n".join(f"`#{i+1}` <@{uid}> — {eco.money(v)}" for i, (uid, v) in enumerate(rows)) or "No data."
        await itx.response.send_message(embed=checks.embed("🏆 Richest Users", body))

    @eco_g.command(description="Lose everything. Why would you.")
    async def kms(self, itx: discord.Interaction):
        a = eco.acc(itx.user.id)
        lost = a["wallet"]
        a["wallet"] = 0
        eco.commit()
        await itx.response.send_message(embed=checks.embed(
            "💀 Rip", f"You lost **{eco.money(lost)}**. Respawning...", checks.BAD))


async def setup(bot):
    await bot.add_cog(Economy(bot))
