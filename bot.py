import os
import discord
from discord.ext import commands
import requests
import asyncio

# Токен берем из переменных окружения Bothost (безопасный способ)
TOKEN = os.getenv('DISCORD_TOKEN')

BASE_URL = "https://ps99.biggamesapi.io"

intents = discord.Intents.default()
bot = commands.Bot(command_prefix='!', intents=intents)

@bot.event
async def on_ready():
    await bot.tree.sync()
    print(f'Бот {bot.user} запущен и готов к работе!')

def fetch_json(url):
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        print(f"Ошибка API: {e}")
        return None

@bot.tree.command(name="leagues", description="Показать топ-10 лиг текущего сезона PS99")
async def leagues(interaction: discord.Interaction):
    await interaction.response.defer()
    
    # Получаем активный сезон
    season_data = await asyncio.to_thread(fetch_json, f"{BASE_URL}/v1/leagues/seasons/active")
    if not season_data or season_data.get("status") != "ok":
        await interaction.followup.send("❌ Не удалось загрузить данные сезона.")
        return
    
    season_id = season_data["data"]["id"]
    season_title = season_data["data"]["title"]
    
    # Получаем таблицу лидеров
    leaderboard = await asyncio.to_thread(fetch_json, f"{BASE_URL}/v1/leagues?season={season_id}")
    if not leaderboard or leaderboard.get("status") != "ok":
        await interaction.followup.send("❌ Ошибка загрузки таблицы лидеров.")
        return
        
    leagues_list = leaderboard["data"]["leagues"]
    
    embed = discord.Embed(
        title=f"🏆 {season_title} — Топ-10",
        color=discord.Color.gold()
    )
    
    for i, lg in enumerate(leagues_list[:10], 1):
        embed.add_field(
            name=f"#{i} {lg.get('Name')}",
            value=f"Очки: **{lg.get('Points', 0):,}**",
            inline=False
        )
    await interaction.followup.send(embed=embed)

@bot.tree.command(name="league_stats", description="Показать скорость фарма (очки/час) конкретной лиги")
async def league_stats(interaction: discord.Interaction, name: str):
    await interaction.response.defer()
    
    # 1. Получаем сезон
    season_data = await asyncio.to_thread(fetch_json, f"{BASE_URL}/v1/leagues/seasons/active")
    if not season_data: 
        await interaction.followup.send("❌ Ошибка API.")
        return
    season_id = season_data["data"]["id"]

    # 2. Первый замер
    lb1 = await asyncio.to_thread(fetch_json, f"{BASE_URL}/v1/leagues?season={season_id}")
    if not lb1: 
        await interaction.followup.send("❌ Ошибка API.")
        return
    
    target_league = next((l for l in lb1["data"]["leagues"] if l["Name"].lower() == name.lower()), None)
    if not target_league:
        await interaction.followup.send(f"❌ Лига **{name}** не найдена в топе.")
        return
    
    start_points = target_league["Points"]
    await interaction.followup.send(f"🔄 Замеряю скорость лиги **{target_league['Name']}** (жду 5 секунд)...")

    # 3. Ждем 5 секунд и делаем второй замер
    await asyncio.sleep(5)
    
    lb2 = await asyncio.to_thread(fetch_json, f"{BASE_URL}/v1/leagues?season={season_id}")
    if not lb2: 
        return
    
    updated_league = next((l for l in lb2["data"]["leagues"] if l["Name"].lower() == name.lower()), None)
    if not updated_league:
        return
        
    end_points = updated_league["Points"]
    
    # 4. Считаем скорость
    diff = end_points - start_points
    pace_per_min = (diff / 5) * 60  # Очки в час (экстраполяция)
    
    embed = discord.Embed(
        title=f"📈 Статистика: {updated_league['Name']}",
        color=discord.Color.green()
    )
    embed.add_field(name="Текущие очки", value=f"{end_points:,}", inline=True)
    embed.add_field(name="Прирост за 5 сек", value=f"+{diff:,}", inline=True)
    embed.add_field(name="Примерный фарм в час", value=f"**{pace_per_min:,.0f}** очков", inline=False)
    embed.set_footer(text="Скорость может колебаться в зависимости от активности игроков.")
    
    await interaction.followup.send(embed=embed)

if __name__ == "__main__":
    if not TOKEN:
        print("ОШИБКА: Не задан токен DISCORD_TOKEN в переменных окружения!")
    else:
        bot.run(TOKEN)