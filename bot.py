import os
import discord
from discord.ext import commands
import requests
import asyncio
import time

# Токен из Bothost
TOKEN = os.getenv('DISCORD_TOKEN')
BASE_URL = "https://ps99.biggamesapi.io"

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix='!', intents=intents)

# Временное хранилище для расчета скорости
league_snapshots = {}

@bot.event
async def on_ready():
    try:
        await bot.tree.sync()
        print(f'[БОТ] {bot.user} успешно запущен и синхронизирован!')
    except Exception as e:
        print(f'[ОШИБКА СИНХРОНИЗАЦИИ] {e}')

def fetch_json(url):
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        print(f"[API ERROR] Ошибка при запросе {url}: {e}")
        return None

# ==========================================
# КОМАНДА: /league (Детальная статистика)
# ==========================================
@bot.tree.command(name="league", description="Детальная статистика лиги PS99")
async def league_info(interaction: discord.Interaction, name: str):
    # Мгновенно подтверждаем получение команды (убирает ошибку "Приложение не отвечает")
    await interaction.response.defer()
    
    try:
        # Очищаем название от пробелов
        name = name.strip()
        
        # Запрос к API
        data = await asyncio.to_thread(fetch_json, f"{BASE_URL}/v1/leagues/{name}")
        
        if not data or data.get("status") != "ok":
            await interaction.followup.send(f"❌ Лига **{name}** не найдена. Проверь название (регистр букв и пробелы).")
            return

        lg = data["data"]
        real_name = lg["Name"]
        current_time = int(time.time())
        current_points = lg["Points"]
        
        # Считаем вклады
        contributors_text = ""
        contributions = sorted(lg.get("PointContributions", []), key=lambda x: x["Points"], reverse=True)
        total_points = sum(c["Points"] for c in contributions if c.get("Counted", True))
        if total_points == 0: total_points = 1 
        
        for c in contributions[:10]: 
            pct = (c["Points"] / total_points) * 100
            role = "👑 Владелец" if lg.get("Owner") and c["UserID"] == lg["Owner"].get("UserID") else "👤"
            contributors_text += f"{role} `{c['DisplayName']}` — **{c['Points']:,}** очков ({pct:.1f}%)\n"

        if not contributors_text:
            contributors_text = "Данные об участниках отсутствуют."

        # Считаем скорость
        pace_5m = "Первый замер..."
        pace_1h = "Первый замер..."
        
        snapshot = league_snapshots.get(real_name.lower())
        if snapshot:
            time_diff = current_time - snapshot["timestamp"]
            if time_diff >= 10:
                points_diff = current_points - snapshot["league_points"]
                pace_5m_val = (points_diff / time_diff) * 300
                pace_1h_val = (points_diff / time_diff) * 3600
                pace_5m = f"+{int(pace_5m_val):,}"
                pace_1h = f"{int(pace_1h_val):,}/ч"

        # Обновляем снимок
        league_snapshots[real_name.lower()] = {
            "timestamp": current_time,
            "league_points": current_points
        }

        # Формируем Embed
        embed = discord.Embed(
            title=f"🏆 {real_name}",
            description=f"Ранг: **#{lg.get('Place', '—')}** | Уровень: **{lg.get('Level', 0)}**",
            color=discord.Color.purple()
        )
        
        embed.add_field(name="📊 Очки", value=f"{current_points:,}", inline=True)
        embed.add_field(name="⏱️ За 5 мин", value=pace_5m, inline=True)
        embed.add_field(name="🚀 В час", value=pace_1h, inline=True)
        embed.add_field(name="👥 Состав", value=f"{len(contributions)}/{lg.get('MemberCapacity', 4)}", inline=True)
        embed.add_field(name="👑 Владелец", value=f"`{lg.get('Owner', {}).get('DisplayName', 'Скрыт')}`", inline=True)
        
        embed.add_field(name="📝 Топ участников", value=contributors_text, inline=False)
        embed.set_footer(text="Данные API BIG Games")
        
        await interaction.followup.send(embed=embed)
        
    except Exception as e:
        # Если произошла ошибка, бот напишет ее в Дискорд и в логи Bothost
        print(f"[CRITICAL ERROR] {e}")
        await interaction.followup.send(f"⚠️ Произошла ошибка при обработке запроса: `{e}`")

# ==========================================
# ЗАПУСК
# ==========================================
if __name__ == "__main__":
    if not TOKEN:
        print("❌ ОШИБКА: Переменная DISCORD_TOKEN не задана в Bothost!")
    else:
        bot.run(TOKEN)
