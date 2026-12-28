# DeadLeagueBot

A Twitch chat bot for League of Legends and Deadlock streamers. When the streamer's game ends, it posts a short
recap in chat within seconds. For League: win or loss, champion, KDA, CS, damage, kill participation, game length,
and LP gained or lost in ranked. For Deadlock: win or loss, hero, KDA, souls, game length, and whether it was a
Ranked or Street Brawl match. It keeps a win/loss record for the stream and an all-time record, and it has some
personality: hype after a good game, light roasting after a rough one.

Status: **v1.4**, running in a handful of channels.

## Features

- Post-game recap for League (Ranked, Normal, ARAM, ARAM: Mayhem, Arena with placement) and Deadlock (including
  Street Brawl).
- `!rank` for both games: current rank, how far it is to the next rank (LP for League, Rank Points for Deadlock,
  plus roughly how many wins once the bot has seen some), and this season's ranked wins, losses and win rate.
- When a channel tracks both games, chat commands follow the one played last: after a Deadlock match, `!rank` and
  `!kda` answer for Deadlock; after a League game, for League.
- Session record (this stream) and all-time record per channel, with separate tallies for ARAM, ARAM: Mayhem,
  Arena, Deadlock and Street Brawl.
- Streamers change their own settings from chat with `!dlb`; no files to edit.
- Timed messages: the bot posts a streamer's own text every so often, only while live (unless they turn on offline
  posting) and only when chat is active.
- Custom commands: streamers add their own `!commands` on the settings page.
- Ad break messages: tells chat when ads start and when they're over. The streamer connects this on the settings
  page.
- One list of social links per channel, used by `!socials`, timed messages and custom commands.
- One bot process can serve several channels, each with its own settings.
- A channel can list several Riot accounts; the bot follows whichever one the streamer is playing on.
- Live-game watcher (Riot Spectator API) so the League recap goes out right when the game ends, with a
  once-a-minute check as a safety net.
- Twitch token refresh built in; failed chat posts are retried.
- Optional Discord alerts for whoever runs the bot, including a warning when the bot keeps stopping right after
  it starts.

## Chat commands

| Command | What it does |
|---|---|
| `!rank` | Current rank, progress to the next rank, and this season's W/L |
| `!stats` | Last game's stats (also `!kda`, `!cs`, `!kp`, `!damage`, `!vision`; for Deadlock only `!stats` and `!kda` have numbers) |
| `!session` / `!record` | Win/loss for this stream / all-time |
| `!opgg`, `!deeplol`, `!discord` | The streamer's links (only the ones set for the channel) |
| `!socials` | All of the streamer's social links, if they saved any |
| `!hi`, `!gm`, `!gn`, `!lurk`, `!unlurk` | Greetings |
| `!help` / `!commands` | List of commands |

Commands share a short cooldown so chat can't spam the bot.

## For streamers: `!dlb` settings

Only the broadcaster can use these; the bot ignores them from mods and viewers. Changes are saved right away.

| Command | What it does |
|---|---|
| `!dlb show` | Shows the channel's current settings |
| `!dlb account add Name#TAG` / `!dlb account remove Name#TAG` | Adds or removes a League account to follow |
| `!dlb link opgg <url>` (also `deeplol`, `discord`), or `!dlb link opgg off` | Sets or clears the link for `!opgg` and the others |
| `!dlb steam <SteamID64 or profile link>` | Turns on Deadlock tracking for your Steam account |
| `!dlb steam off` | Turns Deadlock tracking off |
| `!dlb on\|off <switch>` | Turns a part of the bot on or off |
| `!dlb preset louis` | Turns off `!rank`, `!kda` and `!help`, for channels where another bot already answers them |

Everything is on by default. The switches are `lolrecaps` (League game recaps), `lolrank` (`!rank` for League), `lolkda` (`!kda` for League), `lolstats` (`!cs`, `!kp`, `!damage`, `!vision`, `!stats` for League), `dlrecaps` (Deadlock game recaps), `dlstats` (`!rank` and stats for Deadlock), `session` (`!session`, `!record`), `greetings` (`!hello`, `!hi`, `!gm`, `!gn`, `!lurk`, `!unlurk`) and `help` (`!help`, `!commands`). Switching something off only stops the chat message. Games are still counted.

For `!dlb steam`, use your SteamID64 (17 digits, starting with 7656119) or a profile link of the form
`https://steamcommunity.com/profiles/<SteamID64>`. Custom profile links (`/id/yourname`) don't work; any SteamID
lookup site will show your SteamID64. After a Steam change the bot restarts itself, which takes a few seconds.

### Settings page

Prefer clicking to typing? Streamers can change the same settings at
[deadleaguebot.pages.dev](https://deadleaguebot.pages.dev).

1. Log in with Twitch. The page only learns who you are; it can't post, follow or change anything on your account.
2. You see your own channel's settings, and nobody else's. Change what you like and press Save.
3. The bot picks up changes within about a minute. Changing Riot accounts or Steam also restarts the bot, which takes
   under a minute.

`!dlb` keeps working. If you change the same setting in both places, the last change to reach the bot counts.

Three things are only on the page:

- **My socials**: enter each link once. Change it here and it changes everywhere the bot uses it.
- **Timed messages**: up to 5, each with up to 3 versions that take turns. You choose how often a message posts, how
  active chat must be, and whether it also posts while you're offline.
- **Your commands**: up to 20, each with a reply, a cooldown and who can use it. A command with the same name as a
  built-in one replaces it, except `!dlb`.

Put `{socials}`, `{rank}`, `{session}` or `{lastgame}` in a message or reply, and the bot fills in the current info.

## Safety and privacy

- The bot reads only public game data: League matches and ranks from Riot's official API, and Deadlock matches and
  ranks from the community-run Deadlock API (api.deadlock-api.com). For Deadlock, the streamer's Steam account ID
  is sent to that service to look up their matches.
- It doesn't save what viewers type. Its logs note what the bot does (games found, that a message went out,
  errors); they don't contain chat messages.
- On the machine that runs it, the bot stores each channel's settings (Riot IDs, Steam account, links, timed
  messages, custom commands), the stream
  and all-time win/loss records, and recent LP gains for `!rank`.
- The settings page keeps a copy of each channel's settings (Riot IDs, links, Steam account, switches, timed
  messages, custom commands) so it can
  show them, and a sign-in cookie. It never sees your Twitch password and doesn't keep your Twitch login token.
- If a streamer connects their ads, Twitch tells the settings page when an ad break starts and how long it is. The
  page stores the times of recent breaks and the streamer's Twitch ID, and deletes both when they disconnect. It
  still doesn't keep a login token.
- Only the broadcaster can change a channel's settings, in chat or on the settings page.
- Keys and tokens stay in `.env` and `twitch_token.json` on the machine that runs the bot. They're never posted in
  chat or written to the logs.

## Setup

Needs Python 3.10 or newer. No extra packages: the bot only uses the standard library.

1. Create a Twitch account for the bot and a Twitch app at https://dev.twitch.tv/console (redirect URL
   `http://localhost:3000`).
2. Get a Riot API key at https://developer.riotgames.com.
3. Create a file named `.env` next to `deadleaguebot.py`:

   ```
   BOT_NAME=your_bot_account
   CHANNEL=your_home_channel
   EXTRA_CHANNELS=another_channel,a_third_channel
   STREAMER=YourStreamerName
   RIOT_ID=Your Name#TAG
   RIOT_REGION=na1
   RIOT_API_KEY=your-riot-key
   TWITCH_CLIENT_ID=your-app-client-id
   TWITCH_CLIENT_SECRET=your-app-client-secret
   DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...
   ```

   `EXTRA_CHANNELS`, `STREAMER`, `RIOT_REGION` and `DISCORD_WEBHOOK_URL` are optional. Never commit `.env`; it's
   in `.gitignore`.
4. Get the bot's Twitch token once (this opens a browser; log in as the bot account):

   ```
   python get_twitch_token.py
   ```

   The token is saved to `twitch_token.json` and refreshed automatically after that.
5. Optional: per-channel settings. Copy `channels.example.json` to `channels.json` and edit it, or let each
   streamer use `!dlb` in their own chat. Each channel can have `riot_id` (or several in `riot_ids`), `streamer`
   (display name), `links` (`opgg`, `deeplol`, `discord`) and `deadlock.steam_id`. A channel without a Riot ID
   gets no League posts.

## Run

```
python deadleaguebot.py
```

Options: `--dry-run` prints messages instead of sending them to chat; `--announce-latest` posts your most recent
game once at startup.

## Tests

Each `test_*.py` file runs on its own and ends with `ALL TESTS PASSED` (or `PASS`):

```
python test_batchj.py
```

## Reporting bugs

Open an issue with the **Bug report** template. Please include the channel, the time (with time zone), and the bot's
log lines from around that time.

## Credits

DeadLeagueBot is built by Jay the Eternal with Claude (Anthropic) and Team Sylas, a local AI team that runs on
Jay's own PC (GitHub: [teamsylas-local](https://github.com/teamsylas-local)).
The local team writes the code and the tests; Claude writes the specs and reviews every change; Jay decides what
ships.

- **Qwen4-35B-A3B**: coder
- **Muse-Glimmer-1.5-30B** and **Qwen3.8-27B**: test writers
- **Flint-v1.1**, **gpt-oss-20b** and **Qwen4-35B-A3B**: review panel

## License

No license: all rights reserved. You may read the code, but you may not copy, modify or redistribute it without
permission.

DeadLeagueBot isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone
officially involved in producing or managing Riot Games properties. Riot Games, and all associated properties are
trademarks or registered trademarks of Riot Games, Inc. Deadlock is a trademark of Valve Corporation.
DeadLeagueBot isn't affiliated with Valve or with the community Deadlock API.
