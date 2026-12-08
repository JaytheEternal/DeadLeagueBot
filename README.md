# DeadLeagueBot

A Twitch chat bot for League of Legends (and Deadlock) streamers. When the streamer's game ends, it posts a short
recap in chat within seconds: win or loss, champion, KDA, CS, damage, kill participation, game length, and LP gained
or lost for ranked games. It keeps a win/loss record for the stream and an all-time record, and it has some
personality: hype after a good game, light roasting after a rough one.

Status: **beta**, running in a few channels.

## Features

- Post-game recap for League (Ranked, Normal, ARAM, ARAM: Mayhem, Arena with placement) and Deadlock.
- Rank and LP tracking, including promotions and demotions.
- Session record (this stream) and all-time record per channel.
- One bot process can serve several channels, each with its own settings.
- A channel can list several Riot accounts; the bot follows whichever one the streamer is playing on.
- Live-game watcher (Riot Spectator API) so the recap goes out right when the game ends, with a once-a-minute
  check as a safety net.
- Twitch token refresh built in; failed chat posts are retried.

## Chat commands

| Command | What it does |
|---|---|
| `!rank` | Current rank and LP |
| `!stats` | Last game's stats (also `!kda`, `!cs`, `!kp`, `!damage`, `!vision`) |
| `!session` / `!record` | Win/loss for this stream / all-time |
| `!opgg`, `!deeplol`, `!discord` | The streamer's links (only the ones set for the channel) |
| `!hi`, `!gm`, `!gn`, `!lurk`, `!unlurk` | Greetings |
| `!help` / `!commands` | List of commands |

Commands share a short cooldown so chat can't spam the bot.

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
   ```

   `EXTRA_CHANNELS`, `STREAMER` and `RIOT_REGION` are optional. Never commit `.env`; it is in `.gitignore`.
4. Get the bot's Twitch token once (opens a browser; log in as the bot account):

   ```
   python get_twitch_token.py
   ```

   The token is saved to `twitch_token.json` and refreshed automatically after that.
5. Optional: per-channel settings. Copy `channels.example.json` to `channels.json` and edit it. Each channel can
   have `riot_id` (or several in `riot_ids`), `streamer` (display name), `links` (`opgg`, `deeplol`, `discord`)
   and `deadlock.steam_id`. A channel without a Riot ID only gets the chat commands, no League posts.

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

## License

No license: all rights reserved. You may read the code, but you may not copy, modify or redistribute it without
permission.

DeadLeagueBot isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone
officially involved in producing or managing Riot Games properties. Riot Games, and all associated properties are
trademarks or registered trademarks of Riot Games, Inc. Deadlock is a trademark of Valve Corporation.
