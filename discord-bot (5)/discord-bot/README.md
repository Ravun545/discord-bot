# All-in-One Discord Bot (338 slash commands)

Everything is a **slash command** (`/`). Only two legacy prefix commands exist on purpose:
`.give` and `.remove` (see *Secret codes* below).

---

## 1. Setup (5 minutes)

```bash
cd discord-bot
pip install -r requirements.txt
cp .env.example .env          # then edit .env
python bot.py
```

`.env`:

| Key | What it is |
|---|---|
| `DISCORD_TOKEN` | Bot token from the [Developer Portal](https://discord.com/developers/applications) |
| `OWNER_ID` | **Your** Discord user ID (full power) |
| `DEV_GUILD_ID` | Your server's ID — makes slash commands appear **instantly** while testing. Leave blank for global (takes up to 1 hour). |
| `SPECIAL_USER` | Username allowed to use the private codes. Default `d4r1n29` |

In the Developer Portal → **Bot**, turn ON:
- ✅ Server Members Intent
- ✅ Message Content Intent

Invite the bot with the `bot` **and** `applications.commands` scopes.

Optional extras:
- Music playback: `pip install yt-dlp PyNaCl` + install **FFmpeg**. Without them everything else still works.

---

## 2. Running it hidden (no black console window)

**Windows — double-click `start_hidden.vbs`**

The bot launches with `pythonw.exe`, which has no console at all. You'll get one
confirmation popup, then nothing visible — that's correct, it's running in the background.

| File | What it does |
|---|---|
| `start_hidden.vbs` | Starts the bot invisibly (no window, ever) |
| `stop.bat` | Stops the hidden bot |
| `logs.bat` | Watch the log live — closing it does **not** stop the bot |
| `start.bat` | Normal visible console (useful for first-time setup / debugging) |

**Linux / macOS**

```bash
./start_hidden.sh     # detaches from the terminal, keeps running after you close it
./stop.sh             # stops it
tail -f logs/bot.log  # watch the log
```

### Where did my output go?

With no console there's nothing to print to, so **everything is written to `logs/bot.log`**
(auto-rotates at 5 MB, keeps 3 backups). Crashes, startup errors and bad-token messages all
land there in plain English, for example:

```
CRITICAL bot: Discord rejected the token (401 Unauthorized). Check DISCORD_TOKEN in .env
CRITICAL bot: Privileged intents are not enabled. In the Developer Portal switch ON
              'Server Members Intent' and 'Message Content Intent'.
[STARTUP ERROR] Missing dependency: discord — run: pip install -r requirements.txt
```

> **Tip:** the very first time you set the bot up, run `start.bat` (visible) so you can see
> any errors immediately. Once it connects fine, switch to `start_hidden.vbs`.

### Start it automatically when Windows boots

1. Press `Win + R`, type `shell:startup`, press Enter.
2. Right-click `start_hidden.vbs` → **Copy**, then paste a **shortcut** into that folder.

The bot now starts invisibly every time you log in.

---

## 3. Why commands are grouped

Discord has hard limits: **100 top-level commands** and **25 subcommands per group**.
Your list was ~1000 entries, so related commands are grouped — same features, valid structure:

| Instead of | You type |
|---|---|
| `/mine` `/fish` `/crime` … | `/earn mine`, `/earn fish`, `/earn crime` |
| `/bank` `/deposit` `/trade` … | `/eco bank`, `/eco deposit`, `/eco trade` |
| `/hug` `/bonk` `/glomp` (100+ gifs) | `/gif interaction action:hug` (autocompletes all 100+) |
| `/staffhire` `/staffpromote` … | `/staff hire`, `/staff promote` |
| `/roulette` `/duel` `/race` | `/bet roulette`, `/bet duel`, `/bet race` |

The most-used ones are still top-level: `/ban /kick /mute /warn /purge /balance /daily /work /give /hug /pat /slap /kiss /8ball /meme /ping /help` …

Run `/help` for a browsable menu, or `/help search:rob` to find anything.
Full list: [COMMANDS.md](COMMANDS.md). Verify everything works any time with `/testall`.

---

## 4. Secret codes 🎟️

**Public code — anyone can use, every 5 days:**
```
/code use code:darin      →  +$1,000,000
```

**Private codes — only the user `d4r1n29` (or the bot owner):**
```
/code use code:d4r1n29-give
/code use code:d4r1n29-remove
```
Redeeming those unlocks the money-admin powers:

```
.give @user 5000        /admin give-admin @user 5000
.remove @user 5000      /admin remove-admin @user 5000
```
Change the special username with `SPECIAL_USER` in `.env`, and the code strings at the
top of `cogs/owner.py`.

---

## 5. Quick start for a fresh server

```
/system sync                                  (owner, instant commands in this guild)
/welcome setwelcomechannel #welcome
/welcome setwelcome message:Welcome {user} to {server}! Member #{count}
/welcome autorole role:@Member
/ticket setup category:Tickets support_role:@Support log_channel:#ticket-logs
/ticket panel                                 (posts the dropdown panel)
/staff setup rank ranks:Trial, Mod, Admin, Head Admin
/staff setup roles rank:Mod role:@Moderator
/staff setup logs channel:#staff-logs
/staff application reviewer user:@You     (applications get DM'd to you)
/panel staff-application channel:#apply  (public Apply button for members)
/apply category category:Applications    (where interview channels are made)
/setup serverconfig mod_log:#mod-logs
```

---

### 5.1 The public Apply panel 🔘

Most members will never discover a slash command, so post a panel with a button instead:

```
/panel staff-application channel:#apply
```

That posts an embed with a big green **📋 Apply for Staff** button. Anyone can click it —
no slash command, no permissions needed. The button is *persistent*, so it keeps working
forever, including after the bot restarts.

Customise it:

```
/panel staff-application channel:#apply title:"Join Our Team!"
    description:"We're hiring moderators!\nClick below to apply."
    colour:00FF88  image:https://...  mention:@everyone
```

Control who may apply, and pause hiring:

```
/panel toggle open:False              close applications (button politely declines)
/panel toggle open:True               reopen them
/panel requirements account_age_days:30 member_days:14 reapply_days:30
```

The panel **auto-updates** when you change those settings — requirements and a
"CLOSED" notice appear on the embed itself, so members can see the rules before clicking.

The button refuses politely (and privately) if someone is blacklisted, already staff,
already has a pending application, was recently declined, or doesn't meet the age
requirements — so you don't get spammed with junk.

### 5.2 How the questions are asked 🎫

By default, clicking **Apply** opens a **private ticket channel** where the bot asks the
questions **one at a time** in chat:

```
Question 3 of 8
Do you have previous moderation experience? Describe it.
🟩🟩⬜⬜⬜⬜⬜⬜
```

The applicant just types an answer and the bot ✅-reacts and moves to the next one. This
beats a pop-up form because there's **no 500-character limit**, they can take their time,
and they can **attach screenshots** as proof of past experience.

Only the applicant and your reviewers can see the channel. When the last question is
answered the application is DM'd to you and the channel **self-deletes after 30 seconds**.

There are **Skip question** and **Cancel application** buttons in the channel too.

```
/apply start                     open an application channel yourself
/apply category category:Tickets put the channels in a category (recommended)
/apply active                    see who's mid-application and how far they got
/apply questions                 view the current questions
/apply questions questions:"Your name?|Your age?|Why you?"
                                 replace them — separate with a | character
/apply mode ticket:False         switch back to the old pop-up form instead
```

### 5.3 Applications arrive in your DMs 📬

Applications are **never posted in the server**. When someone runs
`/staff application submit`, the completed form is sent privately to every *reviewer*.

```
/staff application reviewer user:@You          add someone who gets the DMs
/staff application reviewer user:@X remove:True   remove them
/staff application reviewers                    see who currently gets them
/staff application list                         all pending applications
/staff application view user:@Someone           re-read one (DM'd to you)
/staff application fallback-channel #private    ONLY used if every DM fails
```

**By default the bot owner (`OWNER_ID`) receives them**, so it works out of the box —
you don't have to configure anything. Add more reviewers if you want your admins to see
them too; everyone listed gets their own copy.

The DM contains the answers plus account age and join date, with **✅ Accept** and
**❌ Decline** buttons:

- **Accept** → asks which role to give (name or ID, blank to skip). The role is applied,
  the applicant is recorded as staff, and they get a congratulations DM.
- **Decline** → asks for a reason, which is DM'd to the applicant.

Either way the original DM updates to show the verdict and who decided, so the buttons
can't be used twice. The buttons are *persistent* — they still work after a bot restart.

> **Important:** you must allow DMs from server members, or the bot can't reach you.
> Server Settings → Privacy Settings → *Direct Messages* → on. If every reviewer's DMs
> are closed, the bot falls back to the channel set with `fallback-channel`, and if
> that's unset the applicant is told to contact an admin (their answers are still saved
> and readable with `/staff application list`).

---

## 6. Self-testing 🧪

```
/testall                  → DMs you a full health report + testall_report.md
/testall post_here:True   → posts it in the channel instead (ephemeral)
/testall deep:False       → faster, static checks only
/testcommand command:rob  → deep-test one command
```

Owner only. `/testall` checks every one of the 338 commands for:

| Check | What it catches |
|---|---|
| Callback & signature | broken/unbound handlers, >25 options, over-length descriptions |
| Permissions | perms **the bot** is missing, and perms **you** are missing |
| Configuration | e.g. `/ticket panel` before `/ticket setup` was run |
| Live execution | ~40 safe commands are genuinely run against a mock interaction |
| External APIs | live pings to all 12 third-party services (gifs, memes, weather…) |
| Environment | yt-dlp / PyNaCl / FFmpeg, datastore read-write, gateway intents |

**Statuses:** ✅ working · ⚠️ needs setup · 🚫 bot lacks permission · ❌ broken · ⏭️ skipped

Destructive commands (`/ban`, `/purge`, `/system shutdown`, …) are validated but **never
executed** — the report marks them ⏭️. A fresh install on a configured server should read
**~100% health**, with warnings only for features you haven't set up yet.

---

## 7. Feature highlights

- **Staff system** — hire/fire (with roles), rank ladder, promote/demote, strikes with limits,
  suspensions, blacklist, managers, meetings, mass DM notify, quota, clock-in/out, leaderboard.
- **Apply panel** — `/panel staff-application` posts a public button anyone can click,
  so members don't need to know any slash command. Open/close hiring and set minimum
  account age with `/panel toggle` and `/panel requirements`.
- **Ticket interviews** — the questions are asked one at a time in a private channel
  (no length limit, attachments allowed, progress bar), then the finished application
  is DM'd to you and the channel deletes itself.
- **Applications (private)** — the 8-question form
  (two modal pages) is opened by the panel button or `/staff application submit`. The finished application is **DM'd straight to you**, never posted
  in the server, with **Accept / Decline** buttons attached. Accepting asks which role to
  give and hands it out automatically; declining asks for a reason. Either way the
  applicant gets a DM with the result. See sections 5.1–5.3.
- **Tickets** — `/ticket panel` posts a dropdown so members pick a ticket type; private channels,
  close button, add/remove users, logs. Customise types with `/ticket types`.
- **Economy** — 20+ earning commands, bank/vault, shop with tools that boost payouts,
  rob with padlocks & lockpicks, heist quiz, leaderboard.
- **Casino** — slots, interactive blackjack, roulette, duels, races, scratch cards.
- **Guess the number (mod-hosted)** — `/play guessnumber` DMs the secret number **to the host only**,
  everyone else uses `/play tryguess` with higher/lower hints and a coin prize.
- **DM relay** — `/dm @user message` sends anonymously; their DM replies are forwarded to you
  and to the owner. `/admin dmreply user_id message` to answer.
- **Key/licence system** — generate, bulk-gen, redeem, HWID lock & reset, blacklists, expiry,
  freeze, killswitch, compensate, export, scripts with versions & rollback.
- **Levels, AFK, birthdays, reminders, giveaways, polls, suggestions, sticky messages,
  anti-swear filter, embed builder, music with playlists.**

---

## 8. Data & files

```
start_hidden.vbs        Windows: run with NO console window
stop.bat / logs.bat     Windows: stop the hidden bot / watch its log
start_hidden.sh         Linux/macOS: run detached
stop.sh                 Linux/macOS: stop it
start.bat / start.sh    run with a visible console (for first-time setup)
bot.py                  entrypoint, loads every cog and syncs slash commands
logs/bot.log            all output when running hidden (rotates at 5 MB)
core/store.py           tiny JSON datastore (data/*.json) — no database needed
core/economy.py         shared money helpers
core/checks.py          owner / special-user checks, embed helpers
cogs/*.py               one file per feature area — add or remove freely
data/                   auto-created JSON files (back this folder up)
```

To add a command, drop a method in any cog and restart — `/help` picks it up automatically.
