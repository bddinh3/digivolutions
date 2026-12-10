"""Redis Pub/Sub Chatbot (+ Migu Bot!)
A terminal chatbot where users make profiles, chat in channels through Redis Pub/Sub,
and ask the bot for weather, fun facts, and their own profile information.

Run it with Docker:  docker compose run --rm chatbot
"""

import redis
import json
import os
import time
import getpass
import hashlib
import hmac
import secrets
import random

# "redis" is the service name in docker-compose.yml. Set REDIS_HOST/REDIS_PORT to use another server.
REDIS_HOST = os.environ.get("REDIS_HOST", "redis")
REDIS_PORT = int(os.environ.get("REDIS_PORT", 6379))

# some cool and fun facts found on Reddit: https://www.reddit.com/r/AskReddit/comments/rjkqxr/whats_your_holy_crap_thats_interesting_fact/
FUN_FACTS = [
    "The fastest gust of wind ever recorded on Earth was 253 miles per hour.",
    "The microgravity in space can cause an astronaut's blood to run backwards.",
    "Octopuses have 9 brains.",
    "In the time it takes you to read this sentence, you've traveled approximately 2,200 miles through space relative to the cosmic background radiation.",
    "Splinter-free toilet paper was invented in 1935, which implies before that, toilet paper had splinters."
]

# random cities with fake weather
WEATHER = {
    "nashville": "Sunny and 75°F",
    "atlanta": "Rainy and 58°F",
    "tokyo": "Cloudy and 68°F",
    "berlin": "Arid and 89°F",
    "seoul": "Breezy and 70°F"
}

# absurd deadpan responses
SMALL_TALK = [
    "Interesting.",
    "I'm just a Redis bot.",
    "Type !help.",
    "!fact fills up space.",
    "Do you need assistance?",
    "How can I help?",
    "This is just flavor. I can't actually respond to your semantics."
]

MIGU_SMALL_TALK = [
    "hello fren!",
    "shh, don't be too loud. Scary Larry might hear us...",
    "soup? how about leek soup!",
    "i know you're trying your best! <3",
    "migudayo!"
]

# special commands
COMMANDS = '''Here are the commands you can use:
    !help: List of commands
    !weather <city>: Weather update
    !fact: Random fun fact
    !whoami: Your user information
    !switchbot: Switch to Migu Bot'''

MIGU_COMMANDS = '''if i help you, can i doom scroll on your phone? yes? yay! tell Migu anything:
    !help: Migu shows you this list again
    !weather <city>: Migu looks up
    !fact: fun fact time
    !whoami: YOU!
    !switchbot: Go back to Redis Bot ;-;'''

# lines used in several places: (Redis Bot version, Migu Bot version)
CHOICE = ("Enter your choice: ", "pick one~: ")
INVALID = ("Invalid operation.", "stinky choice. Migu doesn't like that.")
EMPTY_CHANNEL = ("Channel name can't be empty.", "gib channel name!")
USERNAME = ("Username: ", "you are my friend: ")
BYE = ("Left chatroom.", "come back soon pls! :3")

HISTORY_SIZE = 10 # how many recent messages each channel keeps in Redis

MOVES = {"rock": "scissors", "paper": "rock", "scissors": "paper"} # each move and the move it beats

BONK = """
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣴⡆⠀⢰⣿⠁⠀⢀⣾⠏⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⣿⡇⠀⣿⠇⠀⣠⡿⠃⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢸⣿⡇⢰⡟⠀⠴⠟⠁⣀⣤⣶⠄⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣼⣿⠃⢸⠃⣠⣴⣶⠿⠛⠉⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢠⣿⣿⠀⠛⠀⣉⣉⣠⣤⣤⡶⠶⠆⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⣾⣿⡇⢰⡿⠿⠟⠛⠉⠁⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⣴⣿⣿⠟⠁⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣰⣿⣿⡿⠋⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⣠⣾⣿⡿⠋⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⣠⣾⣿⣿⠟⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⢠⣤⡈⠹⠟⠁⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⢀⣴⣿⣿⡟⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⢿⣿⡿⠋⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
        *BONK!*
        BONK! Try again :3"""

VOID_CAT = """
          ╱|、
        (˚ˎ 。7    ...mrrp?
         |、˜〵
        じしˍ,)ノ"""


def plural(count, word): # "1 listener" but "2 listeners" bc grammar is important
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def hash_password(password, salt):
    # pbkdf2 = slow on purpose so guessing passwords takes forever (600k rounds is the OWASP recommendation)
    # this is where my cybersecurity background from undergrad comes in
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 600_000).hex()


class Chatbot:
    def __init__(self, host=REDIS_HOST, port=REDIS_PORT):
        # decode_responses=True returns str instead of bytes, so values read
        # back from Redis print cleanly without a manual .decode()
        self.client = redis.Redis(host=host, port=port, decode_responses=True)
        self.pubsub = self.client.pubsub()
        self.username = None
        self.migu = False # True while Migu Bot is active
        self.danger = False # Migu's danger mode
        self.channels = set()
        self.seed_data()

    @property
    def bot_name(self): # recalculated every time, so it follows !switchbot
        return self.voice("Redis Bot", "Migu Bot")

    def voice(self, redis_text, migu_text=None): # pick the active bot's version of a line
        return migu_text if self.migu and migu_text else redis_text

    def say(self, redis_text, migu_text=None):
        print(self.voice(redis_text, migu_text))

    def ask(self, redis_text, migu_text=None):
        while True: # ask again if Migu bonks
            answer = input(self.voice(redis_text, migu_text)).strip() # use .strip() to remove leading/trailing spaces
            if not (self.danger and random.random() < 0.01): # 1% bonk chance in danger mode
                return answer
            print(BONK)

    def seed_data(self): # load the bot's data into Redis so commands read it from there
        self.client.delete("fun_facts", "weather", "small_talk", "migu_small_talk")
        self.client.sadd("fun_facts", *FUN_FACTS)
        self.client.hset("weather", mapping=WEATHER)
        self.client.sadd("small_talk", *SMALL_TALK)
        self.client.sadd("migu_small_talk", *MIGU_SMALL_TALK)

    def introduce(self):
        self.say("\nHello. I am a Redis chatbot. What can I do for you?",
                "\nmigudayo! i'm Migu, your chatbot friend! :3")
        self.say(COMMANDS, MIGU_COMMANDS)
        self.say("Choose 'Talk to the bot' to use these, or send them in a channel you've joined.",
                "Choose 'Talk to Migu' to use these, or send them in a channel you've joined~")

    def switch_bot(self): # switch to Migu Bot or back to Redis Bot :3
        if not self.migu and self.ask("Are you sure? ").lower() != "yes": # only switching to Migu asks first
            print("Okay, staying with Redis Bot.")
            return
        self.migu = not self.migu
        self.danger = False # danger mode only exists while Migu is active
        self.introduce()

    def ask_age(self):
        while True: # keep asking for only the age until it's a number
            age = self.ask("Age: ", "age? ")
            if age.isdigit(): # numbers only validation
                return age
            self.say("Age must be a number. Try again.", "Migu doesn't think that's a number...")

    def ask_new_password(self):
        while True:
            password = getpass.getpass(self.voice("Create a password: ", "keep this a secret: ")) # getpass hides what you type
            if not password: # must have password validation
                self.say("Password can't be empty.", "Migu needs a password!")
            elif password != getpass.getpass(self.voice("Confirm password: ", "can you say the secret again: ")): # typo check since input is hidden
                self.say("Passwords don't match. Try again.", "are you sure you're telling Migu the right secret?")
            else:
                return password

    def log_in(self): # log back in to an existing profile
        username = self.ask(*USERNAME)
        if not username: # must have username validation
            self.say("A username is required.", "Migu needs a name!")
            return
        if not self.client.exists(f"user:{username}"): # must be an existing user validation
            self.say(f"No user named '{username}'. Choose 'Identify yourself' to make a profile.",
                    f"Migu doesn't know '{username}'.")
            return
        if self.check_password(username, getpass.getpass(self.voice("Password: ", "secret password~: "))): # ask for password
            self.username = username
            self.say(f"Welcome back, {username}!", f"fren! {username} is back!")
        else:
            self.say("Wrong password.", "Wrong password! Migu is suspicious...")

    def sign_up(self): # make a new profile
        while True:
            username = self.ask(*USERNAME)
            if not username: # must have username validation
                self.say("A username is required. Try again.", "Migu needs a name!")
            elif self.client.exists(f"user:{username}"): # checks if username exists (early, so nobody fills out the form for a taken name)
                self.say("Username already taken.", "are you a doppelgänger?")
            else:
                break

        password = self.ask_new_password()
        age = self.ask_age()
        gender = self.ask("Gender: ", "gender? ")
        location = self.ask("Location: ", "location pls! ")
        # HSETNX only writes if the field doesn't exist yet, and it checks and writes in one step,
        # so if two people pick the same new name at the same time, only the first one gets it
        if not self.client.hsetnx(f"user:{username}", "username", username):
            self.say("Someone just took that username. Try again.", "too slow! someone else took that name...")
            return
        self.set_password(username, password)
        self.identify(username, age, gender, location)

    def identify(self, username, age, gender, location):
        self.username = username
        self.client.hset(f"user:{username}", mapping={ # HSET: Redis hash
            "username": username,
            "age": age,
            "gender": gender,
            "location": location,
        })
        self.say(f"Hello, {username}. You've been identified.", f"you're Migu's new friend, {username}!")

    def set_password(self, username, password):
        salt = secrets.token_hex(16) # random salt so two same passwords get different hashes
        self.client.hset(f"auth:{username}", mapping={ # kept apart from user: so !whoami never shows it
            "salt": salt,
            "password_hash": hash_password(password, salt), # only the hash is stored, never the password
        })

    def check_password(self, username, password):
        auth = self.client.hgetall(f"auth:{username}")
        if not auth: # profile has no password validation
            return False
        attempt = hash_password(password, auth["salt"]) # hash the attempt the same way then compare hashes
        # compare_digest takes the same time no matter where the hashes differ, so timing can't leak the hash
        return hmac.compare_digest(attempt, auth["password_hash"])

    def lookup_user(self, username):
        if not username: # must have username validation
            self.say("Enter a username to look up.", "who are we looking for?")
        elif self.client.exists(f"user:{username}"):
            self.say(f"User '{username}' exists.", f"Migu found '{username}'!")
        else:
            self.say(f"User '{username}' doesn't exist.", f"Migu looked everywhere... no '{username}'. :(")

    def join_channel(self, channel):
        if not channel: # must have channel
            self.say(*EMPTY_CHANNEL)
            return
        if channel in self.channels: # check current channel validation
            self.say(f"You're already in '{channel}'.", f"migudayo! we're already here in '{channel}'!")
            return
        self.pubsub.subscribe(channel) # subscribe to channel
        self.channels.add(channel) # add channel
        self.say(f"Joined '{channel}'. Choose 'Chat in a channel' to talk here.",
                f"Migu joined '{channel}' with you! choose 'Chat in a channel' to talk!")
        history = self.client.lrange(f"history:{channel}", 0, -1) # LRANGE: saved recent messages, oldest first
        if history: # only show if the channel has history
            self.say("Recent messages:", "here's some old messages Migu found:")
            for raw in history:
                self.show_message(channel, raw)

    def leave_channel(self, channel):
        if not channel: # must have channel
            self.say(*EMPTY_CHANNEL)
            return
        if channel not in self.channels: # can only leave channel if was in it validation
            self.say(f"You're not in '{channel}'.", "Migu thinks you're lost.")
            return
        self.pubsub.unsubscribe(channel) # unsubscribe from channel
        self.channels.discard(channel) # remove channel
        self.say(f"Left '{channel}'.", f"bye bye, '{channel}'!")

    def list_channels(self):
        channels = sorted(self.client.pubsub_channels()) # PUBSUB CHANNELS: channels with at least 1 subscriber
        if not channels: # no channels validation
            self.say("No channels exist right now. Join one to create it.",
                    "Migu can't smell any channels... join one and Migu will make it!")
            return
        self.say("Existing channels:", "channels Migu can see:")
        for channel in channels:
            joined = self.voice(" (joined)", " (you're here!)") if channel in self.channels else "" # mark channels you're in
            print(f"  {channel}: {plural(self.count_listeners(channel), 'listener')}{joined}")

    def count_listeners(self, channel):
        return self.client.pubsub_numsub(channel)[0][1] # PUBSUB NUMSUB: how many people are subscribed

    def send_message(self, channel, message):
        command = message.split()[0].lower()
        if command == "!switchbot": # switching is private
            self.switch_bot()
            return
        if command in ("!whoami", "!help"): # private so others can't see
            reply = self.process_commands(message)
            self.say(f"{self.bot_name} (only you can see this): {reply}", f"{self.bot_name} (psst, just for you): {reply}")
            return
        self.post(channel, self.username, message)
        if message.startswith("!"): # checks to see if special command
            self.post(channel, self.bot_name, self.process_commands(message))

    def post(self, channel, username, message):
        payload = json.dumps({"username": username, "message": message}) # msg
        self.client.publish(channel, payload) # PUBLISH: deliver to everyone subscribed right now
        self.client.rpush(f"history:{channel}", payload) # RPUSH: add to the end of the channel's history list
        self.client.ltrim(f"history:{channel}", -HISTORY_SIZE, -1) # LTRIM: keep only the newest messages

    def listen(self):
        if not self.channels: # must be in a channel validation
            self.say("You haven't joined any channels yet.", "join a channel first, then Migu will listen with you.")
            return
        self.say("Listening for 10 seconds...", "Migu is listening for 10 seconds... shhh")
        if self.read_message(seconds=10) == 0: # nothing came in while listening
            self.say("No new messages.", "nobody said anything... Migu is sad.")

    def read_message(self, seconds=0.3):
        if not self.channels: # must be in a channel validation
            return 0
        received = 0 # count messages to know if any came in
        end = time.time() + seconds # time to stop listening
        while time.time() < end: # polling loop instead of multi-threading
            msg = self.pubsub.get_message(ignore_subscribe_messages=True, timeout=0.1) # check for new message
            if msg is None: # None = no message OR subscribe confirmation, so keep checking until time is up
                continue
            received += 1
            self.show_message(msg["channel"], msg["data"])
        return received

    def show_message(self, channel, raw):
        try:
            data = json.loads(raw) # turn JSON string back into a dict
            print(f"[{channel}] {data['username']}: {data['message']}") # label msg with its channel
        except (json.JSONDecodeError, KeyError, TypeError): # not our JSON format validation
            print(f"[{channel}] {raw}")

    def process_commands(self, message): # !help, !weather, !fact, !whoami
        parts = message.split(maxsplit=1)
        command = parts[0].lower()
        arg = parts[1] if len(parts) > 1 else ""

        if command == "!help": # display special commands
            return self.voice(COMMANDS, MIGU_COMMANDS)

        if command == "!weather": # display weather
            if not arg:
                return self.voice("Usage: !weather <city>", "tell Migu a city! like: !weather tokyo")
            forecast = self.client.hget("weather", arg.lower())
            if forecast is None: # check if weather exists validation
                cities = ", ".join(sorted(c.title() for c in self.client.hkeys("weather")))
                return self.voice(f"I don't have weather for {arg}. Try one of: {cities}",
                                f"Migu can't see the sky over {arg}... try: {cities}")
            return self.voice(f"Weather in {arg.title()}: {forecast}", f"Migu peeked outside! {arg.title()}: {forecast}~")

        if command == "!fact": # display a random fun fact
            fact = self.client.srandmember("fun_facts")
            return self.voice(fact, f"Migu fact time! {fact}")

        if command == "!whoami": # display user information
            if self.username is None:
                return self.voice("I don't know you yet. Log in or identify yourself first (User menu).",
                                "Migu doesn't know you yet! visit the User menu.")
            profile = self.client.hgetall(f"user:{self.username}")
            details = ", ".join(f"{field.title()}: {value}" for field, value in profile.items())
            return self.voice(details, f"Migu knows you! {details} :3")

        return self.voice(f"Unknown command '{command}'. Type !help to see what I can do.",
                        f"Migu doesn't know '{command}'... >.<")

    def direct_message(self, message): # messages sent straight to the bot, not to a channel
        if message.split()[0].lower() == "!switchbot":
            self.switch_bot()
            return
        if message.startswith("!"):
            reply = self.process_commands(message)
        else:
            reply = self.client.srandmember(self.voice("small_talk", "migu_small_talk")) # random reply stored in Redis
        print(f"{self.bot_name}: {reply}")

    def toggle_danger(self): # Migu's danger mode
        self.danger = not self.danger
        print("Migu might bonk you now :3" if self.danger else "no more bonk!")

    def summon_void(self): # Migu's void cat
        print("Migu summons the void...")
        print(VOID_CAT)

    def game_time(self): # rock, paper, scissors with Migu
        print("rock, paper, scissors with Migu! press Enter on an empty line to stop.")
        while True: # keep playing until an empty line
            move = self.ask("Rock, paper, or scissors? ").lower()
            if not move:
                break
            if move not in MOVES: # must be a real move validation
                print("Migu didn't learn that move in school. use rock, paper, or scissors!")
                continue
            migu_move = random.choice(list(MOVES))
            if move == migu_move:
                result, line = "ties", "yay! we both win!"
            elif MOVES[move] == migu_move: # your move beats Migu's
                result, line = "wins", "you win... Migu demands a rematch!"
            else:
                result, line = "losses", "Migu wins! :3"
            print(f"You: {move} | Migu: {migu_move}. {line}")
            if self.username: # only logged-in players get a saved record
                self.client.hincrby(f"rps:{self.username}", result, 1) # HINCRBY: add 1 to that result
        if self.username:
            record = self.client.hgetall(f"rps:{self.username}") # HGETALL: your saved record
            print(f"Your record vs Migu: Wins: {record.get('wins', 0)} | Losses: {record.get('losses', 0)} | Ties: {record.get('ties', 0)}")
        else:
            print("Log in next time and Migu will keep score.")


def user_menu(bot):
    while True: # stay in this menu until Back
        bot.read_message()
        options = "\n1: Log in\n2: Identify yourself\n3: Look up a user\n4: Back"
        bot.say(f"\nUser menu:{options}", f"\nMigu's user corner~{options}")
        choice = bot.ask(*CHOICE)
        if choice == "1":
            bot.log_in()
        elif choice == "2":
            bot.sign_up()
        elif choice == "3": # check if a user exists
            bot.lookup_user(bot.ask("Username to look up: ", "who is Migu looking for? "))
        elif choice == "4":
            return
        else:
            bot.say(*INVALID)


def channel_menu(bot):
    if bot.username is None: # must be logged in to use channels validation
        bot.say("Log in or identify yourself first (User menu).", "Migu needs to know you first! visit the User menu~")
        return
    while True: # stay in this menu until Back
        bot.read_message()
        joined = ", ".join(sorted(bot.channels)) or "none" # show which channels you're in
        options = "\n1: Join a channel\n2: Leave a channel\n3: Chat in a channel\n4: Listen for messages\n5: See existing channels\n6: Back"
        bot.say(f"\nChannel menu (in: {joined}):{options}", f"\nMigu's channel hangout (in: {joined})~{options}")
        choice = bot.ask(*CHOICE)
        if choice == "1":
            bot.join_channel(bot.ask("Channel to join: ", "which channel? "))
        elif choice == "2":
            bot.leave_channel(bot.ask("Channel to leave: ", "which channel should we leave? "))
        elif choice == "3":
            channel_chat(bot, bot.ask("Channel to chat in: ", "where do we wanna chat? "))
        elif choice == "4":
            bot.listen()
        elif choice == "5": # see channels that have listeners
            bot.list_channels()
        elif choice == "6":
            return
        else:
            bot.say(*INVALID)


def channel_chat(bot, channel):
    if not channel: # must have channel
        bot.say(*EMPTY_CHANNEL)
        return
    if channel not in bot.channels: # must join before chatting validation
        bot.say(f"You're not in '{channel}'. Join it first.", f"you can't talk until you join '{channel}' first!")
        return
    listeners = plural(bot.count_listeners(channel), "listener")
    bot.say(f"Chatting in '{channel}' ({listeners}). Press Enter to check for new messages. Type /back to leave.",
            f"talking in '{channel}' with {listeners}! press Enter to check for new messages. type /back to leave.")
    while True: # keep chatting until /back
        bot.read_message()
        message = bot.ask("You: ")
        if message.lower() == "/back":
            return
        if message: # an empty Enter just checks for new messages
            bot.send_message(channel, message)


def bot_chat(bot):
    bot.say("Talking to the bot. Press Enter on an empty line to go back.",
            "Migu is listening! press Enter on an empty line to go back.")
    while True: # keep chatting until an empty line
        bot.read_message()
        message = bot.ask("You: ")
        if not message:
            return
        bot.direct_message(message)


def migu_menu(bot): # Migu Special :3
    while True: # stay in this menu until Back
        bot.read_message()
        danger = "Disable danger mode" if bot.danger else "Enable danger mode"
        print(f"\nMigu Special :3\n1: Game time\n2: {danger}\n3: Summon void\n4: Back")
        choice = bot.ask(*CHOICE)
        if choice == "1":
            bot.game_time()
        elif choice == "2":
            bot.toggle_danger()
        elif choice == "3":
            bot.summon_void()
        elif choice == "4":
            return
        else:
            bot.say(*INVALID)


if __name__ == "__main__":
    try:
        bot = Chatbot() # connects to Redis right away when it loads the bot's data
    except redis.exceptions.ConnectionError: # Redis isn't running or the host is wrong
        print(f"Couldn't connect to Redis at {REDIS_HOST}:{REDIS_PORT}. Make sure the Redis server is running.")
        raise SystemExit(1)
    bot.introduce()
    try:
        while True:
            bot.read_message()
            if bot.username: # show who you are
                status = bot.voice(f"logged in as {bot.username}", f"hi, {bot.username}!")
            else:
                status = bot.voice("not logged in", "Migu doesn't know you yet")
            bot.say(f"\nMain menu ({status}):\n1: User\n2: Channels\n3: Talk to the bot\n4: Exit",
                    f"\nMigu's menu ({status})~\n1: User\n2: Channels\n3: Talk to Migu\n4: Migu Special :3\n5: Exit")
            choice = bot.ask(*CHOICE)
            if choice == "1":
                user_menu(bot)
            elif choice == "2":
                channel_menu(bot)
            elif choice == "3":
                bot_chat(bot)
            elif choice == "4" and bot.migu: # Migu Special only exists while Migu is active
                migu_menu(bot)
            elif choice == bot.voice("4", "5"): # exit chatroom (moves down one when Migu Special is showing)
                bot.say(*BYE)
                break
            else:
                bot.say(*INVALID)
    except (KeyboardInterrupt, EOFError): # ctrl+C or ctrl+D exits cleanly instead of crashing
        print()
        bot.say(*BYE)
