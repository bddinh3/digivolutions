# Redis Pub/Sub Chatbot (+ Migu Bot!)

A terminal chatbot built with Python and Redis, running in Docker. Users create a profile, join channels, and chat with each other in real time through Redis Pub/Sub. They can also ask the bot for weather updates, fun facts, and their own profile information. And if the regular Redis Bot feels a little too serious, you can switch to Migu Bot, who has her own personality (and a few games)!

![Two users chatting in the same channel](screenshots/channel_chat.png)

## Features

- **Real-time channels:** join several channels at once and chat with everyone subscribed, powered by Redis Pub/Sub
- **Message history:** the last 10 messages in each channel are saved, so anyone who joins later can catch up
- **Bot commands:** `!help`, `!weather <city>`, `!fact`, and `!whoami` work in a direct chat with the bot or inside any channel, and replies that only concern you stay private
- **Accounts with passwords:** salted PBKDF2 hashing, constant-time password checks, and unique usernames claimed atomically
- **Live channel list** showing every active channel and how many listeners it has
- **Migu Bot:** a second voice for every line the bot says, plus rock-paper-scissors with a saved record, a "danger mode," and a void cat
- **One-command setup** with Docker Compose

## Getting Started

### Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (includes Docker Compose)

### Run the chatbot

From the project folder:

```bash
docker compose run --rm chatbot
```

The first run builds the image and starts Redis, which takes a minute. To chat between users, open another terminal and run the same command. Each terminal is a separate user.

If you change `chatbot.py`, rebuild the image with `docker compose build` before running it again.

### Stop everything

```bash
docker compose down
```

Profiles, password hashes, game records, and channel history are saved in a Docker volume, so they'll still be there next time. To start completely fresh, run `docker compose down -v`.

### Running without Docker

The bot connects to the host in `REDIS_HOST` (default `redis`) and the port in `REDIS_PORT` (default `6379`), so it can also run against any Redis server:

```bash
pip install redis
REDIS_HOST=localhost python chatbot.py
```

## Usage

![Startup screen and main menu](screenshots/startup.png)

### Menus

| Menu | Options |
|---|---|
| **User** | Log in, Identify yourself (create a profile), Look up a user |
| **Channels** *(requires logging in)* | Join a channel, Leave a channel, Chat in a channel, Listen for messages, See existing channels |
| **Talk to the bot** | Send messages and commands straight to the bot. Press Enter on an empty line to go back. |
| **Migu Special :3** *(Migu Bot only)* | Game time, Enable/Disable danger mode, Summon void |

### Commands

| Command | What it does | When sent in a channel |
|---|---|---|
| `!help` | Lists the commands | Private: only you see the answer |
| `!weather <city>` | Mock weather for Nashville, Atlanta, Tokyo, Berlin, or Seoul | Posted, along with the bot's reply |
| `!fact` | A random fun fact | Posted, along with the bot's reply |
| `!whoami` | Shows your profile | Private: only you see the answer |
| `!switchbot` | Switches between Redis Bot and Migu Bot | Private |

You don't need an account to use commands in **Talk to the bot**. The only one that needs a profile is `!whoami` since it shows your profile information.

### Chatting in a channel

1. Go to **Channels → Join a channel**. If the channel has history, you'll see its recent messages.
2. Choose **Chat in a channel** and start typing. Press Enter on an empty line to check for new messages, or type `/back` to return to the Channel menu.

**Listen for messages** waits 10 seconds and shows anything that comes in, which is useful when you just want to read.

### Migu Bot

Type `!switchbot` and answer `yes` to switch to Migu Bot. Everything the bot says switches to her voice, menus included, and she unlocks the **Migu Special :3** menu:

- **Game time:** rock-paper-scissors against Migu. If you're logged in, your wins, losses, and ties are saved in Redis and carry over between sessions.
- **Danger mode:** every time you type something (except passwords), there's a 1% chance Migu bonks you with a leek and makes your input invalid. You'll have to type it in again and hope you don't get bonked for a second time. >.<
- **Summon void:** a cat appears from the void.

Type `!switchbot` again to go straight back to Redis Bot.

![Switching to Migu Bot and playing in the Migu Special menu](screenshots/migu.png)

## How It Works

### Architecture

```
┌──────────────────────────┐                 ┌──────────────────────────┐
│  chatbot (one per user)  │ ──────────────> │  redis                   │
│  python:3.14.8-slim      │  host "redis"   │  redis:8.10.2            │
│  runs chatbot.py         │   port 6379     │  data in a Docker volume │
└──────────────────────────┘                 └──────────────────────────┘
```

Each person runs their own copy of the bot in a separate container, and every copy connects to the same Redis server. Redis is what ties everyone together: it stores the profiles and bot data, and its Pub/Sub system passes messages between everyone in a channel. The containers share a Docker network, so the bot reaches Redis through the hostname `redis`, and no ports are opened on your computer.

### Redis data model

| Key | Type | Commands used | What it holds |
|---|---|---|---|
| `user:<username>` | Hash | `HSETNX`, `HSET`, `HGETALL`, `EXISTS` | Profile: username, age, gender, location |
| `auth:<username>` | Hash | `HSET`, `HGETALL` | Password salt and hash, kept apart from the profile so `!whoami` can never show it |
| `weather` | Hash | `HSET`, `HGET`, `HKEYS` | City → mock forecast |
| `fun_facts` | Set | `SADD`, `SRANDMEMBER` | Facts for `!fact` |
| `small_talk`, `migu_small_talk` | Set | `SADD`, `SRANDMEMBER` | Each bot's replies to messages that aren't commands |
| `history:<channel>` | List | `RPUSH`, `LTRIM`, `LRANGE` | The last 10 messages in a channel |
| `rps:<username>` | Hash | `HINCRBY`, `HGETALL` | Rock-paper-scissors wins, losses, and ties |
| *(channels)* | Pub/Sub | `SUBSCRIBE`, `UNSUBSCRIBE`, `PUBLISH`, `PUBSUB CHANNELS`, `PUBSUB NUMSUB` | Live messages and active channel info |

- **Hashes** hold one record with named fields. `HINCRBY` updates a game counter in a single step, and `HSETNX` claims a new username only if nobody else has it, so two people signing up with the same name at the same time can't both succeed.
- **Sets** hold collections where order doesn't matter, and `SRANDMEMBER` lets Redis pick the random fact or reply.
- **A list** holds the message history because order matters there. `RPUSH` adds each message to the end, and `LTRIM` cuts the list back to the newest 10.
- **Pub/Sub** delivers live messages, but it doesn't store anything. If nobody is subscribed when a message is published, that message is gone. That's exactly why the history list exists: Pub/Sub reaches whoever is listening right now, and the list remembers for whoever shows up later.

## Watching Redis Live

To see every command the bot sends to Redis as it happens, open a separate terminal and run:

```bash
docker compose exec redis redis-cli monitor
```

Below are three user actions and what Redis received for each. The screenshots leave out redis-py's connection setup lines (`HELLO` and `CLIENT SETINFO`).

**Creating a profile.** `EXISTS` checks the name as soon as it's typed, `HSETNX` claims it at the end, and two `HSET`s save the password entry and the profile. Only the salt and hash reach Redis, never the password itself.

![redis-cli monitor while creating a profile](screenshots/monitor_signup.png)

**Sending a message in a channel.** `PUBLISH` delivers the message to everyone in the channel, `RPUSH` adds it to the history, and `LTRIM` keeps only the newest 10.

![redis-cli monitor while sending a message](screenshots/monitor_message.png)

**Talking to the bot** (`hi bot`, `!weather tokyo`, `!fact`, `!whoami`). Small talk and `!fact` become `SRANDMEMBER`, so Redis picks the random reply. `!weather` is a single `HGET`, and `!whoami` reads the profile with `HGETALL`.

![redis-cli monitor while using bot commands](screenshots/monitor_commands.png)

## Known Limitations

- **Messages appear when you press Enter or open a menu, not the instant they arrive**, since the bot polls instead of running a background thread.
- **Only the last 10 messages per channel are kept.** Pub/Sub itself stores nothing, so anything older than the history list is gone.
- **Security is demo-level.** Passwords are salted and hashed, but Redis itself has no password or encryption in this setup, so anyone with access to `redis-cli` can read or change the data.
- **Bot data reloads every time the bot starts**, so changes made directly in `redis-cli` to the facts, weather, or small talk get overwritten.
- **Listener counts count open bots, not people.** One person with two terminals in a channel counts as two listeners.

## Project Structure

```
├── chatbot.py          # the chatbot
├── Dockerfile          # Python image with redis-py installed
├── docker-compose.yml  # the Redis server and chatbot services
├── screenshots/        # images used in this README
└── README.md
```

## Acknowledgments

- This project began as an assignment for a graduate NoSQL databases course at Vanderbilt University.
- Fun facts come from this [Reddit thread](https://www.reddit.com/r/AskReddit/comments/rjkqxr/whats_your_holy_crap_thats_interesting_fact/).
- The void cat and leek art come from [Emoji Combos](https://emojicombos.com/) ([cat](https://emojicombos.com/cat), [leek](https://emojicombos.com/leek)).
- Built with [Redis](https://redis.io/), [redis-py](https://github.com/redis/redis-py), and [Docker](https://www.docker.com/).
