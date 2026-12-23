import json
import os
import random
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv


BOT_DIR = Path(__file__).resolve().parent
ROOT_DIR = BOT_DIR.parent
DATA_DIR = BOT_DIR / "data"
TEMPLATES_DIR = ROOT_DIR / "site" / "templates"

CHARACTER_PATH = DATA_DIR / "character.json"
DIGEST_PATH = DATA_DIR / "digest.md"
QUESTIONS_PATH = DATA_DIR / "questions.json"
CAPTIONS_PATH = DATA_DIR / "captions.json"

DATA_ERROR = "Ой, не можу знайти дані. Якось так, мур мяв"
CLOSING_PHRASE = "Якось так, мур мяв"

load_dotenv(ROOT_DIR / ".env")
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID_VALUE = os.getenv("GUILD_ID")

GUILD_ID = int(GUILD_ID_VALUE) if GUILD_ID_VALUE and GUILD_ID_VALUE.isdigit() else None
GUILD = discord.Object(id=GUILD_ID) if GUILD_ID is not None else None


def read_json(path: Path):
    try:
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None


def split_message(text: str, limit: int = 2000) -> list[str]:
    chunks = []
    while text:
        if len(text) <= limit:
            chunks.append(text)
            break

        split_at = text.rfind("\n", 0, limit + 1)
        if split_at == -1:
            split_at = limit
        chunks.append(text[:split_at])
        text = text[split_at:].lstrip("\n")
    return chunks


class QuizView(discord.ui.View):
    def __init__(self, question: str, options: list[str], answer: int):
        super().__init__(timeout=60)
        self.question = question
        self.options = options
        self.answer = answer

        for index, option in enumerate(options):
            self.add_item(QuizButton(index, option))

    async def disable_buttons(self, interaction: discord.Interaction) -> None:
        for item in self.children:
            item.disabled = True
        if interaction.message:
            await interaction.message.edit(view=self)


class QuizButton(discord.ui.Button):
    def __init__(self, index: int, option: str):
        super().__init__(label=option, style=discord.ButtonStyle.primary)
        self.option_index = index

    async def callback(self, interaction: discord.Interaction) -> None:
        view = self.view
        if not isinstance(view, QuizView):
            return

        await view.disable_buttons(interaction)
        correct_option = view.options[view.answer]
        if self.option_index == view.answer:
            result = f"Правильно! Правильна відповідь: {correct_option}"
        else:
            result = f"Ні, це неправильна відповідь. Правильна: {correct_option}"
        await interaction.response.send_message(result)


intents = discord.Intents.default()
bot = commands.Bot(command_prefix=commands.when_mentioned, intents=intents)


@bot.event
async def on_ready():
    print(f"Бот запущено як {bot.user}")


@bot.event
async def setup_hook():
    if GUILD is not None:
        await bot.tree.sync(guild=GUILD)


@bot.tree.command(name="hello", description="Привітатися зі студентами", guild=GUILD)
async def hello(interaction: discord.Interaction):
    character = read_json(CHARACTER_PATH)
    if not isinstance(character, dict) or not isinstance(character.get("greetings"), list):
        await interaction.response.send_message(DATA_ERROR)
        return

    greetings = [greeting for greeting in character["greetings"] if isinstance(greeting, str)]
    if not greetings:
        await interaction.response.send_message(DATA_ERROR)
        return

    greeting = random.choice(greetings).format(user=interaction.user.display_name)
    if not greeting.strip().endswith(CLOSING_PHRASE):
        greeting = f"{greeting.rstrip()} {CLOSING_PHRASE}"
    await interaction.response.send_message(greeting)


@bot.tree.command(name="digest", description="Показати дайджест новин", guild=GUILD)
async def digest(interaction: discord.Interaction):
    try:
        text = DIGEST_PATH.read_text(encoding="utf-8").strip()
    except (FileNotFoundError, OSError):
        await interaction.response.send_message(DATA_ERROR)
        return

    if not text:
        await interaction.response.send_message(DATA_ERROR)
        return

    chunks = split_message(text)
    await interaction.response.send_message(chunks[0])
    for chunk in chunks[1:]:
        await interaction.followup.send(chunk)


@bot.tree.command(name="meme", description="Надіслати випадковий мем", guild=GUILD)
async def meme(interaction: discord.Interaction):
    captions = read_json(CAPTIONS_PATH)
    if not isinstance(captions, list) or not captions:
        await interaction.response.send_message(DATA_ERROR)
        return

    if not TEMPLATES_DIR.is_dir():
        await interaction.response.send_message(DATA_ERROR)
        return

    images = [
        path
        for path in TEMPLATES_DIR.iterdir()
        if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png"}
    ]
    if not images:
        await interaction.response.send_message(DATA_ERROR)
        return

    caption_choices = [caption for caption in captions if isinstance(caption, str)]
    if not caption_choices:
        await interaction.response.send_message(DATA_ERROR)
        return

    image = random.choice(images)
    caption = random.choice(caption_choices)
    await interaction.response.send_message(
        caption,
        file=discord.File(str(image), filename=image.name),
    )


@bot.tree.command(name="quiz", description="Пограти у вікторину", guild=GUILD)
async def quiz(interaction: discord.Interaction):
    questions = read_json(QUESTIONS_PATH)
    if not isinstance(questions, list) or not questions:
        await interaction.response.send_message(DATA_ERROR)
        return

    valid_questions = []
    for item in questions:
        if (
            isinstance(item, dict)
            and isinstance(item.get("question"), str)
            and isinstance(item.get("options"), list)
            and len(item["options"]) >= 2
            and all(isinstance(option, str) for option in item["options"])
            and isinstance(item.get("answer"), int)
            and 0 <= item["answer"] < len(item["options"])
        ):
            valid_questions.append(item)

    if not valid_questions:
        await interaction.response.send_message(DATA_ERROR)
        return

    selected = random.choice(valid_questions)
    view = QuizView(selected["question"], selected["options"], selected["answer"])
    await interaction.response.send_message(selected["question"], view=view)

if __name__ == "__main__":
    if not DISCORD_TOKEN:
        raise SystemExit("Не знайдено DISCORD_TOKEN у .env")
    if not GUILD_ID_VALUE or not GUILD_ID_VALUE.isdigit():
        raise SystemExit("Не знайдено GUILD_ID у .env")
    bot.run(DISCORD_TOKEN)
