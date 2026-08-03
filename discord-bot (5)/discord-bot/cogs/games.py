"""Games: rps, hangman, tictactoe, guess, scramble, wordassociation, mathquiz, guessnumber (mod), rpg."""
import random
import string

import discord
from discord import app_commands
from discord.ext import commands

from core import checks, economy as eco

WORDS = ["python", "discord", "keyboard", "elephant", "guitar", "pyramid", "network",
         "diamond", "wizard", "rocket", "captain", "monster", "planet", "storm"]

HANGMAN_STAGES = [
    "```\n  +---+\n      |\n      |\n      |\n     ===```",
    "```\n  +---+\n  O   |\n      |\n      |\n     ===```",
    "```\n  +---+\n  O   |\n  |   |\n      |\n     ===```",
    "```\n  +---+\n  O   |\n /|   |\n      |\n     ===```",
    "```\n  +---+\n  O   |\n /|\\  |\n      |\n     ===```",
    "```\n  +---+\n  O   |\n /|\\  |\n /    |\n     ===```",
    "```\n  +---+\n  O   |\n /|\\  |\n / \\  |\n     ===```",
]


class TTTButton(discord.ui.Button):
    def __init__(self, x, y):
        super().__init__(style=discord.ButtonStyle.secondary, label="\u200b", row=y)
        self.x, self.y = x, y

    async def callback(self, itx: discord.Interaction):
        v: TicTacToe = self.view
        if itx.user.id != v.current.id:
            return await itx.response.send_message("Not your turn.", ephemeral=True)
        mark = "X" if v.current == v.p1 else "O"
        self.label = mark
        self.style = discord.ButtonStyle.danger if mark == "X" else discord.ButtonStyle.primary
        self.disabled = True
        v.board[self.y][self.x] = mark
        winner = v.check()
        if winner:
            for c in v.children:
                c.disabled = True
            text = "It's a draw!" if winner == "draw" else f"{v.current.mention} wins! 🎉"
            v.stop()
            return await itx.response.edit_message(content=text, view=v)
        v.current = v.p2 if v.current == v.p1 else v.p1
        await itx.response.edit_message(content=f"Turn: {v.current.mention}", view=v)


class TicTacToe(discord.ui.View):
    def __init__(self, p1, p2):
        super().__init__(timeout=300)
        self.p1, self.p2, self.current = p1, p2, p1
        self.board = [["" for _ in range(3)] for _ in range(3)]
        for y in range(3):
            for x in range(3):
                self.add_item(TTTButton(x, y))

    def check(self):
        b = self.board
        lines = b + [list(c) for c in zip(*b)] + [[b[0][0], b[1][1], b[2][2]], [b[0][2], b[1][1], b[2][0]]]
        for line in lines:
            if line[0] and line[0] == line[1] == line[2]:
                return line[0]
        if all(all(row) for row in b):
            return "draw"
        return None


class RPSView(discord.ui.View):
    def __init__(self, user_id):
        super().__init__(timeout=60)
        self.user_id = user_id

    async def play(self, itx, choice):
        if itx.user.id != self.user_id:
            return await itx.response.send_message("Not your game.", ephemeral=True)
        bot_c = random.choice(["rock", "paper", "scissors"])
        beats = {"rock": "scissors", "paper": "rock", "scissors": "paper"}
        if choice == bot_c:
            res, color = "It's a tie!", checks.WARN
        elif beats[choice] == bot_c:
            res, color = "You win! 🎉", checks.OK
        else:
            res, color = "You lose 😢", checks.BAD
        for c in self.children:
            c.disabled = True
        await itx.response.edit_message(embed=checks.embed(
            "✊✋✌️ RPS", f"You: **{choice}**\nBot: **{bot_c}**\n\n{res}", color), view=self)
        self.stop()

    @discord.ui.button(label="Rock", emoji="✊")
    async def r(self, i, _): await self.play(i, "rock")

    @discord.ui.button(label="Paper", emoji="✋")
    async def p(self, i, _): await self.play(i, "paper")

    @discord.ui.button(label="Scissors", emoji="✌️")
    async def s(self, i, _): await self.play(i, "scissors")


class Games(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.hangman = {}        # channel_id -> state
        self.scrambles = {}      # channel_id -> word
        self.guesses = {}        # channel_id -> {"number": n, "host": id, "range": (a,b)}
        self.wordassoc = {}      # channel_id -> last word

    play_g = app_commands.Group(name="play", description="Mini-games")

    @app_commands.command(description="Play rock paper scissors.")
    async def rps(self, itx: discord.Interaction):
        await itx.response.send_message(embed=checks.embed("✊✋✌️ RPS", "Pick your move!"), view=RPSView(itx.user.id))

    @app_commands.command(description="Play tic tac toe with someone.")
    async def tictactoe(self, itx: discord.Interaction, opponent: discord.Member):
        if opponent.bot:
            return await itx.response.send_message("Pick a human.", ephemeral=True)
        v = TicTacToe(itx.user, opponent)
        await itx.response.send_message(f"Tic Tac Toe: {itx.user.mention} (X) vs {opponent.mention} (O)\n"
                                        f"Turn: {itx.user.mention}", view=v)

    @app_commands.command(name="hangman", description="Start a hangman game.")
    async def hangman_cmd(self, itx: discord.Interaction):
        word = random.choice(WORDS)
        self.hangman[itx.channel.id] = {"word": word, "found": set(), "wrong": 0}
        await itx.response.send_message(embed=self._hangman_embed(itx.channel.id))

    def _hangman_embed(self, cid):
        s = self.hangman[cid]
        shown = " ".join(c if c in s["found"] else "\\_" for c in s["word"])
        return checks.embed("🎯 Hangman",
                            f"{HANGMAN_STAGES[min(s['wrong'], 6)]}\n`{shown}`\n\nGuess with `/answer <letter>`")

    @app_commands.command(description="Answer the current hangman / scramble / word game.")
    async def answer(self, itx: discord.Interaction, guess: str):
        cid = itx.channel.id
        guess = guess.strip().lower()
        if cid in self.hangman:
            s = self.hangman[cid]
            if len(guess) == 1:
                if guess in s["word"]:
                    s["found"].add(guess)
                    if all(c in s["found"] for c in s["word"]):
                        del self.hangman[cid]
                        eco.add(itx.user.id, 500)
                        return await itx.response.send_message(embed=checks.embed(
                            "🎉 Solved!", f"The word was **{s['word']}**. +{eco.money(500)}", checks.OK))
                else:
                    s["wrong"] += 1
                    if s["wrong"] >= 6:
                        w = s["word"]
                        del self.hangman[cid]
                        return await itx.response.send_message(embed=checks.embed(
                            "💀 Game over", f"The word was **{w}**.", checks.BAD))
                return await itx.response.send_message(embed=self._hangman_embed(cid))
            if guess == s["word"]:
                del self.hangman[cid]
                eco.add(itx.user.id, 500)
                return await itx.response.send_message(embed=checks.embed("🎉 Correct!", f"+{eco.money(500)}", checks.OK))
        if cid in self.scrambles:
            if guess == self.scrambles[cid]:
                del self.scrambles[cid]
                eco.add(itx.user.id, 300)
                return await itx.response.send_message(embed=checks.embed(
                    "🎉 Unscrambled!", f"{itx.user.mention} got it! +{eco.money(300)}", checks.OK))
            return await itx.response.send_message("❌ Not it, try again.", ephemeral=True)
        await itx.response.send_message("No active game here. Try `/hangman` or `/scramble`.", ephemeral=True)

    @app_commands.command(description="Start a word scramble.")
    async def scramble(self, itx: discord.Interaction):
        word = random.choice(WORDS)
        letters = list(word)
        random.shuffle(letters)
        self.scrambles[itx.channel.id] = word
        await itx.response.send_message(embed=checks.embed(
            "🔤 Scramble", f"Unscramble: **{''.join(letters)}**\nUse `/answer <word>`"))

    @play_g.command(name="wordscramble", description="Alias of /scramble.")
    async def wordscramble(self, itx: discord.Interaction):
        await self.scramble.callback(self, itx)

    @app_commands.command(description="Simple number guessing game vs the bot.")
    async def guess(self, itx: discord.Interaction, number: app_commands.Range[int, 1, 100]):
        n = random.randint(1, 100)
        diff = abs(n - number)
        if diff == 0:
            eco.add(itx.user.id, 2000)
            msg, color = f"🎉 Exactly right! +{eco.money(2000)}", checks.OK
        elif diff <= 5:
            msg, color = f"So close! It was **{n}**.", checks.WARN
        else:
            msg, color = f"Nope, it was **{n}**.", checks.BAD
        await itx.response.send_message(embed=checks.embed("🔢 Guess", msg, color))

    # ---------- moderator-hosted guess the number ----------
    @play_g.command(name="guessnumber", description="[Mod] Start a guess-the-number round; the number is DM'd to you.")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def guessnumber(self, itx: discord.Interaction, minimum: int = 1, maximum: int = 100, prize: int = 5000):
        if maximum <= minimum:
            return await itx.response.send_message("Max must be greater than min.", ephemeral=True)
        n = random.randint(minimum, maximum)
        self.guesses[itx.channel.id] = {"number": n, "host": itx.user.id,
                                        "range": (minimum, maximum), "prize": prize}
        try:
            await itx.user.send(embed=checks.embed(
                "🤫 Secret number", f"The number in **#{itx.channel}** is **{n}**.\nDon't tell anyone!", checks.WARN))
        except discord.HTTPException:
            return await itx.response.send_message("I couldn't DM you — enable DMs and retry.", ephemeral=True)
        await itx.response.send_message(embed=checks.embed(
            "🎯 Guess The Number",
            f"{itx.user.mention} started a round!\nRange: **{minimum} – {maximum}**\n"
            f"Prize: **{eco.money(prize)}**\nGuess with `/tryguess <number>`", checks.OK))

    @play_g.command(description="Guess the number in an active guess-the-number round.")
    async def tryguess(self, itx: discord.Interaction, number: int):
        g = self.guesses.get(itx.channel.id)
        if not g:
            return await itx.response.send_message("No active round here.", ephemeral=True)
        if itx.user.id == g["host"]:
            return await itx.response.send_message("You're the host — no cheating 😉", ephemeral=True)
        if number == g["number"]:
            del self.guesses[itx.channel.id]
            eco.add(itx.user.id, g["prize"])
            return await itx.response.send_message(embed=checks.embed(
                "🏆 Winner!", f"{itx.user.mention} guessed **{number}** and won **{eco.money(g['prize'])}**!", checks.OK))
        hint = "higher ⬆️" if number < g["number"] else "lower ⬇️"
        await itx.response.send_message(f"❌ **{number}** is wrong — try {hint}")

    @play_g.command(description="Start a math quiz.")
    async def mathquiz(self, itx: discord.Interaction):
        a, b = random.randint(2, 25), random.randint(2, 25)
        op = random.choice(["+", "-", "*"])
        answer = eval(f"{a}{op}{b}")
        opts = random.sample([answer, answer + random.randint(1, 10), answer - random.randint(1, 10),
                              answer + random.randint(11, 25)], 4)
        view = discord.ui.View(timeout=30)
        for o in opts:
            btn = discord.ui.Button(label=str(o))

            async def cb(i: discord.Interaction, val=o):
                ok = val == answer
                if ok:
                    eco.add(i.user.id, 250)
                await i.response.edit_message(embed=checks.embed(
                    "✅ Correct!" if ok else "❌ Wrong!",
                    f"{a} {op} {b} = **{answer}**", checks.OK if ok else checks.BAD), view=None)

            btn.callback = cb
            view.add_item(btn)
        await itx.response.send_message(embed=checks.embed("➗ Math Quiz", f"**{a} {op} {b} = ?**"), view=view)

    @play_g.command(description="Word association chain game.")
    async def wordassociation(self, itx: discord.Interaction, word: str = None):
        cid = itx.channel.id
        if word is None:
            self.wordassoc[cid] = random.choice(WORDS)
            return await itx.response.send_message(embed=checks.embed(
                "🔗 Word Association", f"Starting word: **{self.wordassoc[cid]}**\nReply with `/wordassociation <word>`"))
        last = self.wordassoc.get(cid, "start")
        self.wordassoc[cid] = word.lower()
        await itx.response.send_message(f"🔗 **{last}** → **{word.lower()}**")

    @play_g.command(description="Simple text RPG adventure.")
    async def rpg(self, itx: discord.Interaction):
        events = [
            ("You slay a goblin!", random.randint(100, 600)),
            ("You find a treasure chest!", random.randint(300, 1500)),
            ("A dragon burns your coin purse.", -random.randint(100, 800)),
            ("A merchant trades you rare goods.", random.randint(200, 900)),
            ("You fall into a pit trap.", -random.randint(50, 400)),
        ]
        text, delta = random.choice(events)
        eco.add(itx.user.id, delta)
        await itx.response.send_message(embed=checks.embed(
            "🗡️ RPG", f"{text}\n**{'+' if delta>=0 else '-'}{eco.money(abs(delta))}**",
            checks.OK if delta >= 0 else checks.BAD))

    @app_commands.command(description="Play a random mini-game.")
    async def game(self, itx: discord.Interaction):
        await itx.response.send_message(embed=checks.embed(
            "🎮 Games", "`/rps` `/tictactoe` `/hangman` `/scramble` `/trivia` `/mathquiz` "
                        "`/guess` `/guessnumber` `/rpg` `/blackjack` `/slots` `/race`"))

    @play_g.command(description="Get a random number 1-20.")
    async def getnumber20(self, itx: discord.Interaction):
        await itx.response.send_message(f"🎲 **{random.randint(1, 20)}**")

    @app_commands.command(description="Roll dice, e.g. 2d6.")
    async def roll(self, itx: discord.Interaction, dice: str = "1d6"):
        try:
            count, sides = dice.lower().split("d")
            count, sides = int(count or 1), int(sides)
            if not (1 <= count <= 25 and 2 <= sides <= 1000):
                raise ValueError
        except ValueError:
            return await itx.response.send_message("Format: `2d6`", ephemeral=True)
        rolls = [random.randint(1, sides) for _ in range(count)]
        await itx.response.send_message(embed=checks.embed(
            f"🎲 {dice}", f"{' + '.join(map(str, rolls))} = **{sum(rolls)}**"))

    @play_g.command(description="Make a move in a game (tic tac toe uses buttons).")
    async def move(self, itx: discord.Interaction, position: str):
        await itx.response.send_message(
            f"Move `{position}` noted — tic tac toe uses the buttons on the board above.", ephemeral=True)


async def setup(bot):
    await bot.add_cog(Games(bot))
