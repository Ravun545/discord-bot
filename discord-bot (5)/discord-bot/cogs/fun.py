"""Fun & random: 8ball, joke, fact, roast, compliment, ship, rate, wyr, nhi, trivia, etc."""
import hashlib
import random

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from core import checks

EIGHTBALL = [
    "It is certain.", "Without a doubt.", "You may rely on it.", "Yes, definitely.",
    "Most likely.", "Outlook good.", "Signs point to yes.", "Reply hazy, try again.",
    "Ask again later.", "Better not tell you now.", "Don't count on it.",
    "My reply is no.", "My sources say no.", "Outlook not so good.", "Very doubtful.",
]

JOKES = [
    "Why do programmers prefer dark mode? Because light attracts bugs.",
    "I told my computer I needed a break — it said 'no problem, I'll go to sleep.'",
    "Why did the developer go broke? He used up all his cache.",
    "There are 10 types of people: those who understand binary and those who don't.",
    "I would tell you a UDP joke, but you might not get it.",
    "My code doesn't work and I don't know why. My code works and I don't know why.",
]

FACTS = [
    "Honey never spoils — 3000-year-old honey is still edible.",
    "Octopuses have three hearts and blue blood.",
    "Bananas are berries, but strawberries aren't.",
    "A day on Venus is longer than its year.",
    "Sharks existed before trees.",
    "The Eiffel Tower can be 15 cm taller in summer.",
]

ROASTS = [
    "You bring everyone so much joy… when you leave the room.",
    "You're proof that even AI can't fix everything.",
    "If laziness were an Olympic sport you'd come fourth — too much effort to place higher.",
    "Your secrets are safe with me. I never even listen when you talk.",
    "You have something on your chin… no, the third one down.",
]

COMPLIMENTS = [
    "You're the human equivalent of a perfectly timed meme.",
    "Your energy makes this server better.",
    "You could probably fix a bug just by staring at it.",
    "You're someone's favourite person today.",
    "You have great taste — you're here, after all.",
]

WYR = [
    ("be able to fly", "be invisible"),
    ("never use the internet again", "never watch a movie again"),
    ("have unlimited money", "have unlimited time"),
    ("fight 100 duck-sized horses", "1 horse-sized duck"),
    ("always be 10 minutes late", "always be 20 minutes early"),
]

NHI = [
    "Never have I ever fallen asleep in a voice call.",
    "Never have I ever pretended to know a song's lyrics.",
    "Never have I ever ghosted someone.",
    "Never have I ever rage quit a game.",
    "Never have I ever pushed code straight to production on a Friday.",
]

TRIVIA = [
    ("What is the capital of Japan?", ["Tokyo", "Kyoto", "Osaka", "Seoul"], 0),
    ("How many bits in a byte?", ["4", "8", "16", "32"], 1),
    ("What planet is known as the Red Planet?", ["Venus", "Jupiter", "Mars", "Mercury"], 2),
    ("Who created Python?", ["Guido van Rossum", "Dennis Ritchie", "James Gosling", "Linus Torvalds"], 0),
    ("What year did Discord launch?", ["2013", "2015", "2017", "2011"], 1),
]

QUOTES = [
    "“Simplicity is the soul of efficiency.” — Austin Freeman",
    "“Talk is cheap. Show me the code.” — Linus Torvalds",
    "“Premature optimization is the root of all evil.” — Donald Knuth",
    "“The best way out is always through.” — Robert Frost",
]


def stable_percent(*parts, salt="") -> int:
    h = hashlib.md5((salt + "".join(map(str, parts))).encode()).hexdigest()
    return int(h, 16) % 101


class Fun(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    fun_g = app_commands.Group(name="fun", description="Fun & random commands")

    @app_commands.command(name="8ball", description="Ask the magic 8ball a question.")
    async def eightball(self, itx: discord.Interaction, question: str):
        await itx.response.send_message(embed=checks.embed(
            "🎱 Magic 8Ball", f"**Q:** {question}\n**A:** {random.choice(EIGHTBALL)}"))

    @fun_g.command(description="Alias of /8ball.")
    async def magic8ball(self, itx: discord.Interaction, question: str):
        await self.eightball.callback(self, itx, question)

    @app_commands.command(description="Get a random joke.")
    async def joke(self, itx: discord.Interaction):
        await itx.response.send_message(embed=checks.embed("😂 Joke", random.choice(JOKES)))

    @app_commands.command(description="Get a random fact.")
    async def fact(self, itx: discord.Interaction):
        await itx.response.send_message(embed=checks.embed("🧠 Fact", random.choice(FACTS)))

    @app_commands.command(description="Roast someone (playfully).")
    async def roast(self, itx: discord.Interaction, user: discord.Member = None):
        user = user or itx.user
        await itx.response.send_message(f"{user.mention} {random.choice(ROASTS)}")

    @app_commands.command(description="Compliment someone.")
    async def compliment(self, itx: discord.Interaction, user: discord.Member = None):
        user = user or itx.user
        await itx.response.send_message(f"{user.mention} {random.choice(COMPLIMENTS)}")

    @fun_g.command(description="Would you rather...?")
    async def wyr(self, itx: discord.Interaction):
        a, b = random.choice(WYR)
        msg = await itx.channel.send(embed=checks.embed("🤔 Would You Rather", f"🅰️ {a}\n\n🅱️ {b}"))
        for e in ("🅰️", "🅱️"):
            await msg.add_reaction(e)
        await itx.response.send_message("Posted!", ephemeral=True)

    @fun_g.command(description="Never have I ever...")
    async def nhi(self, itx: discord.Interaction):
        msg = await itx.channel.send(embed=checks.embed("🙈 Never Have I Ever", random.choice(NHI)))
        for e in ("✅", "❌"):
            await msg.add_reaction(e)
        await itx.response.send_message("Posted!", ephemeral=True)

    @app_commands.command(description="Answer a trivia question.")
    async def trivia(self, itx: discord.Interaction):
        q, opts, correct = random.choice(TRIVIA)
        view = discord.ui.View(timeout=30)
        for i, opt in enumerate(opts):
            btn = discord.ui.Button(label=opt, style=discord.ButtonStyle.secondary)

            async def cb(inter: discord.Interaction, idx=i):
                ok = idx == correct
                await inter.response.edit_message(embed=checks.embed(
                    "✅ Correct!" if ok else "❌ Wrong!",
                    f"The answer was **{opts[correct]}**.", checks.OK if ok else checks.BAD), view=None)

            btn.callback = cb
            view.add_item(btn)
        await itx.response.send_message(embed=checks.embed("❓ Trivia", q), view=view)

    @app_commands.command(description="Rate anything out of 10.")
    async def rate(self, itx: discord.Interaction, thing: str):
        await itx.response.send_message(embed=checks.embed(
            "⭐ Rating", f"I rate **{thing}** a **{stable_percent(thing) // 10}/10**."))

    @app_commands.command(description="Ship two people.")
    async def ship(self, itx: discord.Interaction, user1: discord.Member, user2: discord.Member = None):
        user2 = user2 or itx.user
        p = stable_percent(min(user1.id, user2.id), max(user1.id, user2.id), salt="ship")
        bar = "█" * (p // 10) + "░" * (10 - p // 10)
        name = user1.display_name[:len(user1.display_name)//2] + user2.display_name[len(user2.display_name)//2:]
        await itx.response.send_message(embed=checks.embed(
            "💘 Ship", f"{user1.mention} 💞 {user2.mention}\n**{name}**\n`{bar}` **{p}%**",
            0xFF69B4))

    @fun_g.command(description="Friendship compatibility.")
    async def friendship(self, itx: discord.Interaction, user: discord.Member):
        p = stable_percent(min(user.id, itx.user.id), max(user.id, itx.user.id), salt="friend")
        await itx.response.send_message(embed=checks.embed(
            "🤝 Friendship", f"{itx.user.mention} & {user.mention} → **{p}%** friends!"))

    @fun_g.command(description="How gay? (joke command)")
    async def gayrate(self, itx: discord.Interaction, user: discord.Member = None):
        user = user or itx.user
        await itx.response.send_message(embed=checks.embed(
            "🏳️‍🌈 Gay Rate", f"{user.mention} is **{stable_percent(user.id, salt='gay')}%** gay.", 0xFF69B4))

    @fun_g.command(description="How much of a simp? (joke command)")
    async def simprate(self, itx: discord.Interaction, user: discord.Member = None):
        user = user or itx.user
        await itx.response.send_message(embed=checks.embed(
            "😍 Simp Rate", f"{user.mention} is **{stable_percent(user.id, salt='simp')}%** simp."))

    @fun_g.command(description="Measure someone's IQ (joke command).")
    async def iq(self, itx: discord.Interaction, user: discord.Member = None):
        user = user or itx.user
        await itx.response.send_message(embed=checks.embed(
            "🧠 IQ Test", f"{user.mention} has an IQ of **{stable_percent(user.id, salt='iq') + 60}**."))

    @fun_g.command(description="How hot? (joke command)")
    async def howhot(self, itx: discord.Interaction, user: discord.Member = None):
        user = user or itx.user
        await itx.response.send_message(embed=checks.embed(
            "🔥 Hotness", f"{user.mention} is **{stable_percent(user.id, salt='hot')}%** hot."))

    @app_commands.command(description="Get an inspiring quote.")
    async def quote(self, itx: discord.Interaction):
        await itx.response.send_message(embed=checks.embed("💬 Quote", random.choice(QUOTES)))

    @app_commands.command(description="Get a random meme from Reddit.")
    async def meme(self, itx: discord.Interaction):
        await itx.response.defer()
        try:
            async with aiohttp.ClientSession(headers=checks.HTTP_HEADERS) as s:
                async with s.get("https://meme-api.com/gimme") as r:
                    d = await r.json()
            e = checks.embed(d.get("title", "Meme"))
            e.set_image(url=d["url"])
            e.set_footer(text=f"r/{d.get('subreddit','memes')} • 👍 {d.get('ups',0)}")
            await itx.followup.send(embed=e)
        except Exception:
            await itx.followup.send("Couldn't fetch a meme right now 😔")

    @fun_g.command(description="Convert text to ASCII art style.")
    async def ascii(self, itx: discord.Interaction, text: str):
        await itx.response.send_message(f"```\n{' '.join(text[:50])}\n```")

    @fun_g.command(description="Reverse text.")
    async def reverse(self, itx: discord.Interaction, text: str):
        await itx.response.send_message(text[::-1][:1900])

    @fun_g.command(description="Turn text into regional-indicator emojis.")
    async def emojify(self, itx: discord.Interaction, text: str):
        out = "".join(f":regional_indicator_{c}: " if c.isalpha() else ("   " if c == " " else c)
                      for c in text.lower()[:100])
        await itx.response.send_message(out or "…")

    @fun_g.command(description="Encode text into morse code.")
    async def morse(self, itx: discord.Interaction, text: str):
        M = {'a': '.-', 'b': '-...', 'c': '-.-.', 'd': '-..', 'e': '.', 'f': '..-.', 'g': '--.',
             'h': '....', 'i': '..', 'j': '.---', 'k': '-.-', 'l': '.-..', 'm': '--', 'n': '-.',
             'o': '---', 'p': '.--.', 'q': '--.-', 'r': '.-.', 's': '...', 't': '-', 'u': '..-',
             'v': '...-', 'w': '.--', 'x': '-..-', 'y': '-.--', 'z': '--..', ' ': '/',
             '0': '-----', '1': '.----', '2': '..---', '3': '...--', '4': '....-',
             '5': '.....', '6': '-....', '7': '--...', '8': '---..', '9': '----.'}
        await itx.response.send_message(" ".join(M.get(c, c) for c in text.lower())[:1900])

    @fun_g.command(description="Convert text to binary.")
    async def binary(self, itx: discord.Interaction, text: str):
        await itx.response.send_message(" ".join(format(ord(c), "08b") for c in text[:150])[:1900])

    @fun_g.command(description="Search song lyrics (link).")
    async def lyrics(self, itx: discord.Interaction, song: str):
        q = song.replace(" ", "+")
        await itx.response.send_message(embed=checks.embed(
            "🎤 Lyrics", f"[Search results for **{song}**](https://genius.com/search?q={q})"))

    @app_commands.command(description="Make the bot say something.")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def say(self, itx: discord.Interaction, message: str, channel: discord.TextChannel = None):
        ch = channel or itx.channel
        await ch.send(message)
        await itx.response.send_message("✅ Sent.", ephemeral=True)


async def setup(bot):
    await bot.add_cog(Fun(bot))
