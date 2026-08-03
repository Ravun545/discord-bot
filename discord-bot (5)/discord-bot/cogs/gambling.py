"""Casino: gamble, slots, blackjack, roulette, coinflip bets, scratch, duel, race."""
import random

import discord
from discord import app_commands
from discord.ext import commands

from core import checks, economy as eco

SYMBOLS = ["🍒", "🍋", "🍇", "🔔", "💎", "7️⃣"]


def card_value(hand):
    total = sum(min(c, 10) for c in hand)
    aces = hand.count(1)
    while aces and total + 10 <= 21:
        total += 10
        aces -= 1
    return total


class BlackjackView(discord.ui.View):
    def __init__(self, user_id: int, bet: int):
        super().__init__(timeout=90)
        self.user_id = user_id
        self.bet = bet
        self.player = [random.randint(1, 13), random.randint(1, 13)]
        self.dealer = [random.randint(1, 13), random.randint(1, 13)]

    def embed(self, final=False, result=""):
        d = card_value(self.dealer) if final else card_value(self.dealer[:1])
        e = checks.embed("🃏 Blackjack",
                         f"**Your hand:** {card_value(self.player)}\n"
                         f"**Dealer:** {d}{'' if final else ' + ?'}\n\n{result}")
        return e

    async def finish(self, itx: discord.Interaction):
        while card_value(self.dealer) < 17:
            self.dealer.append(random.randint(1, 13))
        p, d = card_value(self.player), card_value(self.dealer)
        if p > 21:
            res, payout = "💥 You busted!", 0
        elif d > 21 or p > d:
            res, payout = f"🎉 You win **{eco.money(self.bet)}**!", self.bet * 2
        elif p == d:
            res, payout = "🤝 Push — bet returned.", self.bet
        else:
            res, payout = "😢 Dealer wins.", 0
        if payout:
            eco.add(self.user_id, payout)
        for c in self.children:
            c.disabled = True
        await itx.response.edit_message(embed=self.embed(True, res), view=self)
        self.stop()

    @discord.ui.button(label="Hit", style=discord.ButtonStyle.primary)
    async def hit(self, itx: discord.Interaction, _):
        if itx.user.id != self.user_id:
            return await itx.response.send_message("Not your game.", ephemeral=True)
        self.player.append(random.randint(1, 13))
        if card_value(self.player) >= 21:
            return await self.finish(itx)
        await itx.response.edit_message(embed=self.embed(), view=self)

    @discord.ui.button(label="Stand", style=discord.ButtonStyle.success)
    async def stand(self, itx: discord.Interaction, _):
        if itx.user.id != self.user_id:
            return await itx.response.send_message("Not your game.", ephemeral=True)
        await self.finish(itx)


class Gambling(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    bet_g = app_commands.Group(name="bet", description="More casino games")

    @app_commands.command(description="Gamble money on a coin-toss style bet.")
    async def gamble(self, itx: discord.Interaction, amount: app_commands.Range[int, 10, None]):
        if not eco.take(itx.user.id, amount):
            return await itx.response.send_message("Not enough money.", ephemeral=True)
        if random.random() < 0.47:
            win = int(amount * random.uniform(1.2, 2.5))
            eco.add(itx.user.id, win)
            return await itx.response.send_message(embed=checks.embed(
                "🎲 You won!", f"+{eco.money(win - amount)}", checks.OK))
        await itx.response.send_message(embed=checks.embed("🎲 You lost", f"-{eco.money(amount)}", checks.BAD))

    @app_commands.command(description="Flip a coin — optionally bet on it.")
    @app_commands.choices(side=[app_commands.Choice(name="Heads", value="heads"),
                                app_commands.Choice(name="Tails", value="tails")])
    async def coinflip(self, itx: discord.Interaction, side: str = None, amount: int = 0):
        result = random.choice(["heads", "tails"])
        if not side or amount <= 0:
            return await itx.response.send_message(embed=checks.embed(
                "🪙 Coinflip", f"It landed on **{result}**!"))
        if not eco.take(itx.user.id, amount):
            return await itx.response.send_message("Not enough money.", ephemeral=True)
        if side == result:
            eco.add(itx.user.id, amount * 2)
            await itx.response.send_message(embed=checks.embed(
                "🪙 Coinflip", f"**{result}** — you won **{eco.money(amount)}**!", checks.OK))
        else:
            await itx.response.send_message(embed=checks.embed(
                "🪙 Coinflip", f"**{result}** — you lost **{eco.money(amount)}**.", checks.BAD))

    @app_commands.command(description="Spin the slot machine.")
    async def slots(self, itx: discord.Interaction, amount: app_commands.Range[int, 10, None] = 100):
        if not eco.take(itx.user.id, amount):
            return await itx.response.send_message("Not enough money.", ephemeral=True)
        r = [random.choice(SYMBOLS) for _ in range(3)]
        if r[0] == r[1] == r[2]:
            mult = 10 if r[0] == "7️⃣" else 5
        elif len(set(r)) == 2:
            mult = 1.5
        else:
            mult = 0
        payout = int(amount * mult)
        if payout:
            eco.add(itx.user.id, payout)
        await itx.response.send_message(embed=checks.embed(
            "🎰 Slots", f"{' | '.join(r)}\n\n" +
            (f"You won **{eco.money(payout)}** (x{mult})!" if payout else f"You lost **{eco.money(amount)}**."),
            checks.OK if payout else checks.BAD))

    @bet_g.command(description="Buy a scratch card.")
    async def scratch(self, itx: discord.Interaction):
        cost = 200
        if not eco.take(itx.user.id, cost):
            return await itx.response.send_message(f"Scratch cards cost {eco.money(cost)}.", ephemeral=True)
        prize = random.choices([0, 100, 300, 1000, 5000], weights=[55, 25, 12, 7, 1])[0]
        if prize:
            eco.add(itx.user.id, prize)
        await itx.response.send_message(embed=checks.embed(
            "🎟️ Scratch Card", f"You won **{eco.money(prize)}**!" if prize else "No luck this time 😔",
            checks.OK if prize else checks.BAD))

    @app_commands.command(description="Play blackjack against the dealer.")
    async def blackjack(self, itx: discord.Interaction, amount: app_commands.Range[int, 10, None] = 100):
        if not eco.take(itx.user.id, amount):
            return await itx.response.send_message("Not enough money.", ephemeral=True)
        v = BlackjackView(itx.user.id, amount)
        await itx.response.send_message(embed=v.embed(), view=v)

    @bet_g.command(description="Play roulette.")
    @app_commands.choices(bet_on=[
        app_commands.Choice(name="Red (x2)", value="red"),
        app_commands.Choice(name="Black (x2)", value="black"),
        app_commands.Choice(name="Green (x14)", value="green"),
        app_commands.Choice(name="Even (x2)", value="even"),
        app_commands.Choice(name="Odd (x2)", value="odd"),
    ])
    async def roulette(self, itx: discord.Interaction, bet_on: str, amount: app_commands.Range[int, 10, None]):
        if not eco.take(itx.user.id, amount):
            return await itx.response.send_message("Not enough money.", ephemeral=True)
        n = random.randint(0, 36)
        color = "green" if n == 0 else ("red" if n % 2 else "black")
        won = (bet_on == color) or (bet_on == "even" and n and n % 2 == 0) or (bet_on == "odd" and n % 2)
        mult = 14 if bet_on == "green" else 2
        payout = amount * mult if won else 0
        if payout:
            eco.add(itx.user.id, payout)
        await itx.response.send_message(embed=checks.embed(
            "🎡 Roulette", f"Ball landed on **{n} ({color})**\n" +
            (f"You won **{eco.money(payout)}**!" if won else f"You lost **{eco.money(amount)}**."),
            checks.OK if won else checks.BAD))

    @app_commands.command(description="Casino menu.")
    async def casino(self, itx: discord.Interaction):
        await itx.response.send_message(embed=checks.embed(
            "🎰 Casino",
            "`/slots` `/blackjack` `/roulette` `/coinflip` `/gamble` `/scratch` `/duel` `/race`\n\n"
            f"Your wallet: **{eco.money(eco.balance(itx.user.id))}**"))

    @bet_g.command(description="Duel another user for money.")
    async def duel(self, itx: discord.Interaction, user: discord.Member, amount: app_commands.Range[int, 10, None]):
        if user.bot or user.id == itx.user.id:
            return await itx.response.send_message("Pick a real opponent.", ephemeral=True)
        if eco.balance(itx.user.id) < amount or eco.balance(user.id) < amount:
            return await itx.response.send_message("Both players need that amount.", ephemeral=True)

        view = discord.ui.View(timeout=60)
        btn = discord.ui.Button(label="Accept duel", style=discord.ButtonStyle.success)

        async def cb(i: discord.Interaction):
            if i.user.id != user.id:
                return await i.response.send_message("This duel isn't for you.", ephemeral=True)
            eco.take(itx.user.id, amount)
            eco.take(user.id, amount)
            winner = random.choice([itx.user, user])
            eco.add(winner.id, amount * 2)
            await i.response.edit_message(embed=checks.embed(
                "⚔️ Duel", f"{winner.mention} wins **{eco.money(amount)}**!", checks.OK), view=None)

        btn.callback = cb
        view.add_item(btn)
        await itx.response.send_message(
            content=user.mention,
            embed=checks.embed("⚔️ Duel challenge", f"{itx.user.mention} bets **{eco.money(amount)}**!"), view=view)

    @bet_g.command(description="Bet on a horse race.")
    async def race(self, itx: discord.Interaction, horse: app_commands.Range[int, 1, 4],
                   amount: app_commands.Range[int, 10, None] = 100):
        if not eco.take(itx.user.id, amount):
            return await itx.response.send_message("Not enough money.", ephemeral=True)
        winner = random.randint(1, 4)
        won = winner == horse
        if won:
            eco.add(itx.user.id, amount * 4)
        lines = "\n".join(f"`{i}` {'🏇' * random.randint(3, 9)}{' 🏁🥇' if i == winner else ''}" for i in range(1, 5))
        await itx.response.send_message(embed=checks.embed(
            "🏁 Race", f"{lines}\n\nHorse **{winner}** won! " +
            (f"You earned **{eco.money(amount*4)}**." if won else f"You lost **{eco.money(amount)}**."),
            checks.OK if won else checks.BAD))


async def setup(bot):
    await bot.add_cog(Gambling(bot))
