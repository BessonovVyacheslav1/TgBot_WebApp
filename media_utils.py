import os
import io
import subprocess
from PIL import Image, ImageDraw

MEDIA_DIR = 'media'

if not os.path.exists(MEDIA_DIR):
    os.makedirs(MEDIA_DIR)


def check_and_download_avatar(bot, user_id):
    avatar_path = os.path.join(MEDIA_DIR, f"avatar_{user_id}.jpg")
    if os.path.exists(avatar_path):
        return
    try:
        # ДОБАВЛЯЕМ РАЗВИЛКУ:
        if int(user_id) < 0:
            # Если это канал/группа (ID с минусом)
            chat = bot.get_chat(user_id)
            if chat.photo:
                process_telegram_photo(bot, chat.photo.small_file_id, save_as_avatar=True, user_id=user_id)
        else:
            # Твой старый код для обычных пользователей
            photos = bot.get_user_profile_photos(user_id, limit=1)
            if photos.total_count > 0:
                file_id = photos.photos[0][0].file_id
                process_telegram_photo(bot, file_id, save_as_avatar=True, user_id=user_id)
    except Exception as e:
        print(f"Ошибка получения аватарки для {user_id}: {e}")



# Добавляем новую функцию прямо в media_utils
def sync_all_avatars(bot):
    """Фоновая проверка всех пользователей из базы"""
    # Импортируем внутри функции, чтобы избежать кольцевых импортов
    from database import get_db_connection

    with get_db_connection() as conn:
        users = conn.execute('SELECT DISTINCT user_id FROM messages').fetchall()

    for row in users:
        check_and_download_avatar(bot, row['user_id'])




def convert_to_gif(input_path, output_path):
    try:
        cmd = [
            'ffmpeg', '-y', '-i', input_path,
            '-vf', 'scale=128:128:force_original_aspect_ratio=decrease,pad=128:128:(ow-iw)/2:(oh-ih)/2:color=#00000000',
            '-t', '3',
            '-pix_fmt', 'rgb24',
            output_path
        ]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        return True
    except Exception as e:
        print(f"FFmpeg error: {e}")
        return False

def process_telegram_photo(bot, file_id, save_as_avatar=False, user_id=None):
    try:
        file_info = bot.get_file(file_id)
        downloaded_file = bot.download_file(file_info.file_path)
        
        # Загружаем байты прямо в память, не создавая temp-файлы на диске
        img_data = io.BytesIO(downloaded_file)
        
        with Image.open(img_data) as img:
            if img.mode != 'RGB':
                img = img.convert('RGB')

            if save_as_avatar and user_id:
                final_path = os.path.join(MEDIA_DIR, f"avatar_{user_id}.jpg")
                img.thumbnail((32, 32))
                # Сильно жмем аватарку (quality=60)
                img.save(final_path, "JPEG", quality=60, optimize=True)
            else:
                orig_path = os.path.join(MEDIA_DIR, f"{file_id}.jpg")
                thumb_path = os.path.join(MEDIA_DIR, f"thumb_{file_id}.jpg")
                
                # Жмем "оригинал", чтобы при клике телефон не скачивал мегабайты
                img.save(orig_path, "JPEG", quality=75, optimize=True)
                
                # Жмем превью
                img.thumbnail((120, 120))
                img.save(thumb_path, "JPEG", quality=60, optimize=True)
                
    except Exception as e:
        print(f"Ошибка обработки медиа: {e}")

def process_custom_emoji(bot, emoji_id):
    output_gif = os.path.join(MEDIA_DIR, f"emoji_{emoji_id}.gif")
    if os.path.exists(output_gif):
        return True

    input_path = None
    try:
        stickers = bot.get_custom_emoji_stickers([emoji_id])
        if not stickers: return False

        file_id = stickers[0].file_id
        file_info = bot.get_file(file_id)
        downloaded_file = bot.download_file(file_info.file_path)

        ext = file_info.file_path.split('.')[-1]
        input_path = os.path.join(MEDIA_DIR, f"temp_emj_{emoji_id}.{ext}")

        with open(input_path, 'wb') as f:
            f.write(downloaded_file)

        cmd = [
            'ffmpeg', '-y', '-i', input_path,
            '-vf', 'scale=24:24:force_original_aspect_ratio=decrease',
            '-t', '3', '-pix_fmt', 'rgb24', output_gif
        ]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        return True
    except Exception as e:
        print(f"Ошибка загрузки эмодзи {emoji_id}: {e}")
        return False
    finally:
        # Блок finally гарантирует, что временный файл удалится в 100% случаев, 
        # даже если ffmpeg вылетит с критической ошибкой
        if input_path and os.path.exists(input_path):
            os.remove(input_path)

def process_telegram_video_as_photo(bot, video_file_id, thumb_file_id, dur_str="", size_str=""):
    try:
        file_info = bot.get_file(thumb_file_id)
        downloaded_file = bot.download_file(file_info.file_path)

        orig_path = os.path.join(MEDIA_DIR, f"{video_file_id}.jpg")
        thumb_path = os.path.join(MEDIA_DIR, f"thumb_{video_file_id}.jpg")

        img_data = io.BytesIO(downloaded_file)

        with Image.open(img_data) as img:
            if img.mode != 'RGB':
                img = img.convert('RGB')

            draw = ImageDraw.Draw(img, 'RGBA')
            w, h = img.size

            # 1. Рисуем темную полупрозрачную полоску сверху для читаемости текста
            draw.rectangle([(0, 0), (w, 15)], fill=(0, 0, 0, 150))

            # 2. Пишем длительность (слева) и размер (справа)
            # В PIL встроен очень простой стандартный шрифт, он отлично подойдет
            if dur_str:
                draw.text((4, 2), dur_str, fill=(255, 255, 255))
            if size_str:
                # Примерно вычисляем ширину текста (стандартный шрифт ~6px на символ)
                text_w = len(size_str) * 6
                draw.text((w - text_w - 4, 2), size_str, fill=(255, 255, 255))

            # 3. Рисуем кнопку Play (кружок с треугольником)
            cx, cy = w // 2, h // 2
            r = min(w, h) // 6
            draw.ellipse((cx-r, cy-r, cx+r, cy+r), fill=(0, 0, 0, 150))
            tr_r = r // 2
            draw.polygon([(cx-tr_r, cy-tr_r), (cx-tr_r, cy+tr_r), (cx+tr_r, cy)], fill=(255, 255, 255, 220))

            img.save(orig_path, "JPEG", quality=75, optimize=True)
            img.thumbnail((120, 120))
            img.save(thumb_path, "JPEG", quality=60, optimize=True)

    except Exception as e:
        print(f"Ошибка обработки видео-превью: {e}")




       
