import os
import discord
from discord.ext import commands
import requests
import asyncio

# Токен берется из переменных окружения Bothost
TOKEN = os.getenv('DISCORD_TOKEN')

BASE_URL = "https://ps99.biggamesapi.io"

# Включаем нужные интенты
intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix='!', intents=intents)

@bot.event
async def on_ready():
    # Синхронизируем слэш-команды при запуске
    await bot.tree.sync()
    print(f'[БОТ] {bot.user} успешно запущен и синхронизирован!')

def fetch_json(url):
    """Утилита для безопасного выполнения GET-запросов"""
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        print(f"[API ERROR] Ошибка запроса к {url}: {e}")
        return None

# ==========================================
# КОМАНДА 1: /leagues (Топ-10 лиг)
# ==========================================
@bot.tree.command(name="leagues", description="Показать топ-10 лиг текущего сезона PS99")
async def leagues(interaction: discord.Interaction):
    await interaction.response.defer()
    
    # Получаем активный сезон
    season_data = await asyncio.to_thread(fetch_json, f"{BASE_URL}/v1/leagues/seasons/active")
    if not season_data or season_data.get("status") != "ok":
        await interaction.followup.send("❌ Не удалось загрузить данные активного сезона.")
        return
    
    season_id = season_data["data"]["id"]
    season_title = season_data["data"]["title"]
    
    # Получаем таблицу лидеров (первые 10)
    leaderboard = await asyncio.to_thread(fetch_json, f"{BASE_URL}/v1/leagues?season={season_id}&limit=10")
    if not leaderboard or leaderboard.get("status") != "ok":
        await interaction.followup.send("❌ Ошибка загрузки таблицы лидеров.")
        return
        
    leagues_list = leaderboard["data"]["leagues"]
    
    embed = discord.Embed(
        title=f"🏆 {season_title} — Топ-10",
        description="Актуальная таблица лидеров",
        color=discord.Color.gold()
    )
    
    for i, lg in enumerate(leagues_list, 1):
        embed.add_field(
            name=f"#{i} {lg.get('Name')}",
            value=f"Очки: **{lg.get('Points', 0):,}**",
            inline=False
        )
    embed.set_footer(text="Данные из официального API Pet Simulator 99")
    await interaction.followup.send(embed=embed)

# ==========================================
# КОМАНДА 2: /league_stats (Скорость фарма)
# ==========================================
@bot.tree.command(name="league_stats", description="Показать скорость фарма лиги (поиск до топ-3000)")
async def league_stats(interaction: discord.Interaction, name: str):
    await interaction.response.defer()
    
    # 1. Получаем ID активного сезона
    season_data = await asyncio.to_thread(fetch_json, f"{BASE_URL}/v1/leagues/seasons/active")
    if not season_data:
        await interaction.followup.send("❌ Ошибка API при получении сезона.")
        return
    season_id = season_data["data"]["id"]

    # Настройки поиска
    LIMIT_PER_PAGE = 50
    MAX_OFFSET = 3000
    found_league = None
    start_points = 0
    found_offset = 0
    
    # 2. Поиск лиги по страницам (до 3000)
    current_offset = 0
    while current_offset < MAX_OFFSET:
        url = f"{BASE_URL}/v1/leagues?season={season_id}&limit={LIMIT_PER_PAGE}&offset={current_offset}"
        page_data = await asyncio.to_thread(fetch_json, url)
        
        if not page_data or page_data.get("status") != "ok":
            break
            
        leagues_on_page = page_data["data"]["leagues"]
        if not leagues_on_page:
            break
            
        found_league = next((l for l in leagues_on_page if name.lower() in l["Name"].lower()), None)
        if found_league:
            start_points = found_league["Points"]
            found_offset = current_offset
            break
            
        current_offset += LIMIT_PER_PAGE

    if not found_league:
        await interaction.followup.send(f"❌ Лига **{name}** не найдена в топ-{MAX_OFFSET}. Возможно, она ниже в рейтинге или название введено неверно.")
        return
    
    real_name = found_league["Name"]
    await interaction.followup.send(f"🔄 Лига **{real_name}** найдена. Замеряю скорость (жду 5 секунд)...")

    # 3. Ждем 5 секунд и делаем второй замер
    await asyncio.sleep(5)
    
    # Проверяем ту же страницу, где нашли лигу (позиция не должна сильно измениться за 5 секунд)
    url2 = f"{BASE_URL}/v1/leagues?season={season_id}&limit={LIMIT_PER_PAGE}&offset={found_offset}"
    lb2 = await asyncio.to_thread(fetch_json, url2)
    
    if not lb2 or lb2.get("status") != "ok":
        await interaction.followup.send("❌ Ошибка API при повторном замере.")
        return
        
    updated_league = next((l for l in lb2["data"]["leagues"] if l["Name"].lower() == real_name.lower()), None)
    if not updated_league:
        await interaction.followup.send("❌ Не удалось получить обновленные данные.")
        return
        
    end_points = updated_league["Points"]
    
    # 4. Считаем скорость
    diff = end_points - start_points
    pace_per_hour = (diff / 5) * 60  # Экстраполяция на час
    pace_per_5min = diff  # Прирост за 5 секунд * 60 = прирост за 5 минут
    
    embed = discord.Embed(
        title=f"📈 Статистика: {updated_league['Name']}",
        color=discord.Color.green()
    )
    embed.add_field(name="Текущие очки", value=f"{end_points:,}", inline=True)
    embed.add_field(name="Прирост за 5 сек", value=f"+{diff:,}", inline=True)
    embed.add_field(name="Фарм в час (примерно)", value=f"**{pace_per_hour:,.0f}** очков", inline=False)
    embed.set_footer(text="Скорость может колебаться. Данные API PS99")
    
    await interaction.followup.send(embed=embed)

# ==========================================
# ЗАПУСК
# ==========================================
if __name__ == "__main__":
    if not TOKEN:
        print("❌ ОШИБКА: Переменная DISCORD_TOKEN не задана в Bothost!")
    else:
        bot.run(TOKEN)
