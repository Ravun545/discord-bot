"""
Music player.

Requires (optional): `pip install yt-dlp PyNaCl` and FFmpeg installed on the host.
If yt-dlp isn't available the commands still load and tell you what to install,
so the rest of the bot never breaks.
"""
import asyncio
import random

import discord
from discord import app_commands
from discord.ext import commands

from core import checks, store

try:
    import yt_dlp
    YTDL_OK = True
except ImportError:
    YTDL_OK = False

YTDL_OPTS = {"format": "bestaudio/best", "noplaylist": True, "quiet": True,
             "default_search": "ytsearch", "source_address": "0.0.0.0"}
FFMPEG_OPTS = {"before_options": "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
               "options": "-vn"}


class Track:
    def __init__(self, title, url, webpage, requester, duration=0):
        self.title, self.url, self.webpage = title, url, webpage
        self.requester, self.duration = requester, duration


class Player:
    def __init__(self):
        self.queue: list[Track] = []
        self.current: Track | None = None
        self.loop = False
        self.autoplay = False
        self.volume = 0.5


class Music(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.players: dict[int, Player] = {}

    group = app_commands.Group(name="music", description="Music player")
    pl_group = app_commands.Group(name="playlist", description="Playlists", parent=group)

    def player(self, gid) -> Player:
        return self.players.setdefault(gid, Player())

    async def search(self, query: str) -> Track | None:
        if not YTDL_OK:
            return None
        loop = asyncio.get_event_loop()
        def _do():
            with yt_dlp.YoutubeDL(YTDL_OPTS) as ydl:
                info = ydl.extract_info(query, download=False)
                if "entries" in info:
                    info = info["entries"][0]
                return info
        info = await loop.run_in_executor(None, _do)
        return Track(info.get("title", "Unknown"), info["url"],
                     info.get("webpage_url", ""), None, info.get("duration", 0))

    async def ensure_voice(self, itx) -> discord.VoiceClient | None:
        if not itx.user.voice:
            await itx.followup.send("🔊 Join a voice channel first.", ephemeral=True)
            return None
        vc = itx.guild.voice_client
        if vc is None:
            vc = await itx.user.voice.channel.connect()
        elif vc.channel != itx.user.voice.channel:
            await vc.move_to(itx.user.voice.channel)
        return vc

    def play_next(self, guild: discord.Guild):
        p = self.player(guild.id)
        vc = guild.voice_client
        if not vc:
            return
        if p.loop and p.current:
            track = p.current
        elif p.queue:
            track = p.queue.pop(0)
        else:
            p.current = None
            return
        p.current = track
        source = discord.PCMVolumeTransformer(
            discord.FFmpegPCMAudio(track.url, **FFMPEG_OPTS), volume=p.volume)
        vc.play(source, after=lambda e: self.play_next(guild))

    # ---------- playback ----------
    @group.command(name="play", description="Play a song or add it to the queue.")
    async def play(self, itx: discord.Interaction, query: str):
        await itx.response.defer()
        if not YTDL_OK:
            return await itx.followup.send(
                "⚠️ Music needs extra deps: `pip install yt-dlp PyNaCl` + FFmpeg installed.")
        vc = await self.ensure_voice(itx)
        if not vc:
            return
        track = await self.search(query)
        if not track:
            return await itx.followup.send("Couldn't find that.")
        track.requester = itx.user.id
        p = self.player(itx.guild.id)
        p.queue.append(track)
        if not vc.is_playing():
            self.play_next(itx.guild)
            await itx.followup.send(embed=checks.embed("▶️ Now playing", track.title, checks.OK))
        else:
            await itx.followup.send(embed=checks.embed(
                "➕ Queued", f"{track.title}\nPosition: **{len(p.queue)}**"))

    @group.command(name="pause", description="Pause playback.")
    async def pause(self, itx: discord.Interaction):
        if itx.guild.voice_client:
            itx.guild.voice_client.pause()
        await itx.response.send_message("⏸️ Paused.")

    @group.command(name="resume", description="Resume playback.")
    async def resume(self, itx: discord.Interaction):
        if itx.guild.voice_client:
            itx.guild.voice_client.resume()
        await itx.response.send_message("▶️ Resumed.")

    @group.command(name="skip", description="Skip the current song.")
    async def skip(self, itx: discord.Interaction):
        if itx.guild.voice_client:
            itx.guild.voice_client.stop()
        await itx.response.send_message("⏭️ Skipped.")

    @group.command(name="stop", description="Stop and disconnect.")
    async def stop(self, itx: discord.Interaction):
        p = self.player(itx.guild.id)
        p.queue.clear()
        p.current = None
        if itx.guild.voice_client:
            await itx.guild.voice_client.disconnect()
        await itx.response.send_message("⏹️ Stopped and left the channel.")

    @group.command(name="queue", description="Show the queue.")
    async def queue(self, itx: discord.Interaction):
        p = self.player(itx.guild.id)
        body = ""
        if p.current:
            body += f"**Now playing:** {p.current.title}\n\n"
        body += "\n".join(f"`{i+1}.` {t.title}" for i, t in enumerate(p.queue[:15])) or "*Queue empty*"
        await itx.response.send_message(embed=checks.embed("🎶 Queue", body))

    @group.command(name="nowplaying", description="Show the current song.")
    async def nowplaying(self, itx: discord.Interaction):
        p = self.player(itx.guild.id)
        if not p.current:
            return await itx.response.send_message("Nothing playing.", ephemeral=True)
        await itx.response.send_message(embed=checks.embed("🎵 Now Playing", p.current.title))

    @group.command(name="remove", description="Remove a song from the queue by position.")
    async def remove(self, itx: discord.Interaction, position: int):
        p = self.player(itx.guild.id)
        if not 1 <= position <= len(p.queue):
            return await itx.response.send_message("Invalid position.", ephemeral=True)
        t = p.queue.pop(position - 1)
        await itx.response.send_message(f"🗑️ Removed **{t.title}**")

    @group.command(name="shuffle", description="Shuffle the queue.")
    async def shuffle(self, itx: discord.Interaction):
        random.shuffle(self.player(itx.guild.id).queue)
        await itx.response.send_message("🔀 Queue shuffled.")

    @group.command(name="loop", description="Toggle looping the current song.")
    async def loop(self, itx: discord.Interaction):
        p = self.player(itx.guild.id)
        p.loop = not p.loop
        await itx.response.send_message(f"🔁 Loop **{'on' if p.loop else 'off'}**.")

    @group.command(name="autoplay", description="Toggle autoplay of related songs.")
    async def autoplay(self, itx: discord.Interaction):
        p = self.player(itx.guild.id)
        p.autoplay = not p.autoplay
        await itx.response.send_message(f"♾️ Autoplay **{'on' if p.autoplay else 'off'}**.")

    @group.command(name="volume", description="Set volume 0-100.")
    async def volume(self, itx: discord.Interaction, level: app_commands.Range[int, 0, 100]):
        p = self.player(itx.guild.id)
        p.volume = level / 100
        vc = itx.guild.voice_client
        if vc and vc.source:
            vc.source.volume = p.volume
        await itx.response.send_message(f"🔊 Volume set to **{level}%**")

    # ---------- playlists ----------
    def pls(self, user_id) -> dict:
        u = store.user("playlists", user_id)
        u.setdefault("lists", {})
        return u

    @pl_group.command(name="create", description="Create a playlist.")
    async def pl_create(self, itx: discord.Interaction, name: str):
        u = self.pls(itx.user.id)
        u["lists"].setdefault(name, [])
        store.save("playlists")
        await itx.response.send_message(f"✅ Playlist **{name}** created.", ephemeral=True)

    @pl_group.command(name="delete", description="Delete a playlist.")
    async def pl_delete(self, itx: discord.Interaction, name: str):
        self.pls(itx.user.id)["lists"].pop(name, None)
        store.save("playlists")
        await itx.response.send_message(f"🗑️ Deleted **{name}**.", ephemeral=True)

    @pl_group.command(name="add", description="Add a song to a playlist.")
    async def pl_add(self, itx: discord.Interaction, name: str, song: str):
        u = self.pls(itx.user.id)
        u["lists"].setdefault(name, []).append(song)
        store.save("playlists")
        await itx.response.send_message(f"➕ Added to **{name}**.", ephemeral=True)

    @pl_group.command(name="removesong", description="Remove a song from a playlist by number.")
    async def pl_removesong(self, itx: discord.Interaction, name: str, position: int):
        songs = self.pls(itx.user.id)["lists"].get(name, [])
        if not 1 <= position <= len(songs):
            return await itx.response.send_message("Invalid position.", ephemeral=True)
        s = songs.pop(position - 1)
        store.save("playlists")
        await itx.response.send_message(f"🗑️ Removed **{s}**.", ephemeral=True)

    @pl_group.command(name="all", description="List all your playlists.")
    async def pl_all(self, itx: discord.Interaction):
        lists = self.pls(itx.user.id)["lists"]
        body = "\n".join(f"**{n}** — {len(v)} songs" for n, v in lists.items()) or "No playlists yet."
        await itx.response.send_message(embed=checks.embed("📚 Your Playlists", body), ephemeral=True)

    @pl_group.command(name="view", description="View songs in a playlist.")
    async def pl_view(self, itx: discord.Interaction, name: str):
        songs = self.pls(itx.user.id)["lists"].get(name, [])
        body = "\n".join(f"`{i+1}.` {s}" for i, s in enumerate(songs)) or "Empty."
        await itx.response.send_message(embed=checks.embed(f"🎼 {name}", body), ephemeral=True)

    @pl_group.command(name="play", description="Queue an entire playlist.")
    async def pl_play(self, itx: discord.Interaction, name: str):
        await itx.response.defer()
        songs = self.pls(itx.user.id)["lists"].get(name, [])
        if not songs:
            return await itx.followup.send("Playlist empty or not found.")
        if not YTDL_OK:
            return await itx.followup.send("⚠️ Install `yt-dlp` and `PyNaCl` for playback.")
        vc = await self.ensure_voice(itx)
        if not vc:
            return
        p = self.player(itx.guild.id)
        added = 0
        for s in songs[:25]:
            t = await self.search(s)
            if t:
                t.requester = itx.user.id
                p.queue.append(t)
                added += 1
        if not vc.is_playing():
            self.play_next(itx.guild)
        await itx.followup.send(embed=checks.embed("📚 Playlist queued", f"Added **{added}** songs from **{name}**", checks.OK))


async def setup(bot):
    await bot.add_cog(Music(bot))
