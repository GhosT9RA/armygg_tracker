import os
import discord
from discord.ext import commands, tasks
import requests
import asyncio
import time
from datetime import datetime

TOKEN = os.getenv('DISCORD_TOKEN')
BASE_URL = "https://ps99.biggamesapi.io"

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix='!', intents=intents)

# Хранилище снимков для расчета скорости фарма
# Формат: {"league_name": {"timestamp": int, "league_points": int, "players": {user_id: points}}}
league_snapshots = {}

def fetch_json(url):
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        print(f"[API ERROR] {e}")
        return None

@bot.event
async def on_ready():
    await bot.tree.sync()
    print(f'[БОТ] {bot.user} запущен!')

@bot.tree.command(name="league", description="Детальная статистика лиги PS99 (включая вклад игроков)")
async def league_info(interaction: discord.Interaction, name: str):
    await interaction.response.defer()
    
    # 1. Получаем детальную информацию о лиге (по умолчанию в активном сезоне)
    data = await asyncio.to_thread(fetch_json, f"{BASE_URL}/v1/leagues/{name}")
    
    if not data or data.get("status") != "ok":
        await interaction.followup.send(f"❌ Лига **{name}** не найдена. Проверь название.")
        return

    lg = data["data"]
    real_name = lg["Name"]
    current_time = int(time.time())
    current_points = lg["Points"]
    
    # Формируем текст для участников с расчетом вклада
    contributors_text = ""
    player_points_map = {}
    
    # Сортируем участников по очкам (от большего к меньшему)
    contributions = sorted(lg.get("PointContributions", []), key=lambda x: x["Points"], reverse=True)
    
    total_points = sum(c["Points"] for c in contributions if c.get("Counted", True))
    if total_points == 0: total_points = 1 # Защита от деления на ноль
    
    for c in contributions[:10]: # Показываем топ-10 участников
        pct = (c["Points"] / total_points) * 100
        player_points_map[c["UserID"]] = c["Points"]
        
        # Проверяем роль (Владелец или Участник)
        role = "👑 Владелец" if lg.get("Owner") and c["UserID"] == lg["Owner"].get("UserID") else "👤 Участник"
        contributors_text += f"`{c['DisplayName']}` — **{c['Points']:,}** очков ({pct:.1f}%) | {role}\n"

    if not contributors_text:
        contributors_text = "Данные об участниках отсутствуют."

    # 2. Высчитываем прирост за 5 минут
    pace_5m = "Ожидание первого замера..."
    pace_1h = "Ожидание..."
    
    snapshot = league_snapshots.get(real_name.lower())
    if snapshot:
        time_diff = current_time - snapshot["timestamp"]
        if time_diff >= 10: # Если прошло хотя бы 10 секунд
            points_diff = current_points - snapshot["league_points"]
            # Экстраполируем на 5 минут и 1 час
            pace_5m_val = (points_diff / time_diff) * 300
            pace_1h_val = (points_diff / time_diff) * 3600
            pace_5m = f"+{int(pace_5m_val):,} очков"
            pace_1h = f"{int(pace_1h_val):,} очков/час"

    # Обновляем снимок для следующих запросов
    league_snapshots[real_name.lower()] = {
        "timestamp": current_time,
        "league_points": current_points,
        "players": player_points_map
    }

    # 3. Формируем красивый Embed
    embed = discord.Embed(
        title=f"🏆 Лига: {real_name}",
        description=f"Ранг: **#{lg.get('Place', '—')}** | Уровень: **{lg.get('Level', 0)}**",
        color=discord.Color.purple()
    )
    
    # Основные статы
    embed.add_field(name="📊 Всего очков", value=f"{current_points:,}", inline=True)
    embed.add_field(name="🚀 Фарм (в час)", value=pace_1h, inline=True)
    embed.add_field(name="⏱️ Прирост (за 5 мин)", value=pace_5m, inline=True)
    
    # Состав
    embed.add_field(name="👥 Участники", value=f"{lg.get('MemberCapacity', 0)}/{lg.get('MemberCapacity', 0)}", inline=True)
    
    # Владелец
    owner_name = lg.get("Owner", {}).get("DisplayName", "Скрыт")
    embed.add_field(name="👑 Владелец", value=f"`{owner_name}`", inline=True)
    
    embed.add_field(name="📝 Вклады участников", value=contributors_text, inline=False)
    
    embed.set_footer(text=f"Сезон: {lg.get('Season', {}).get('ID', 'Active')} | Данные API BIG Games")
    
    await interaction.followup.send(embed=embed)
