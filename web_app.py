import os
import html
import json
import re
from functools import wraps
from flask import request, redirect, render_template, Response, send_from_directory
from instances import app, bot
from config import DB_NAME, WEB_USER, WEB_PASS
from database import get_db_connection 
from media_utils import process_telegram_photo 
from utils import get_user_color, twemoji_replace_reaction

import emoji
from telebot.types import ReactionTypeEmoji

# --- Декораторы и вспомогательные функции ---

def check_auth(username, password):
    return username == WEB_USER and password == WEB_PASS

def authenticate():
    return Response('Вход запрещен', 401, {'WWW-Authenticate': 'Basic realm="Nokia Login"'})

def requires_auth(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth = request.authorization
        if not auth or not check_auth(auth.username, auth.password):
            return authenticate()
        return f(*args, **kwargs)
    return decorated

# --- Роуты ---

@app.route('/play/<file_id>')
@requires_auth
def play_video(file_id):
    try:
        file_info = bot.get_file(file_id)
        url = f"https://api.telegram.org/file/bot{bot.token}/{file_info.file_path}"
        return redirect(url)
    except Exception:
        return "Видео недоступно или удалено", 404

@app.route('/react', methods=['POST'])
@requires_auth
def react():
    user_id = int(request.form['user_id'])
    msg_id = int(request.form['msg_id'])
    reaction = request.form.get('reaction')

    if not reaction:
        return redirect(f'/chat/{user_id}')

    with get_db_connection() as conn:
        try:
            conn.execute('ALTER TABLE messages ADD COLUMN reactions TEXT')
        except: pass

        msg = conn.execute('SELECT tg_msg_id FROM messages WHERE id = ?', (msg_id,)).fetchone()
        if msg and msg['tg_msg_id']:
            try:
                bot.set_message_reaction(user_id, msg['tg_msg_id'], [ReactionTypeEmoji(reaction)])
                conn.execute('UPDATE messages SET reactions = ? WHERE id = ?', (reaction, msg_id))
            except Exception as e:
                print(f"Ошибка реакции: {e}")

    return redirect(f'/chat/{user_id}?page=1')

@app.route('/delete/<int(signed=True):user_id>/<int:msg_internal_id>')
@requires_auth
def delete_message(user_id, msg_internal_id):
    with get_db_connection() as conn:
        msg = conn.execute('SELECT tg_msg_id FROM messages WHERE id = ?', (msg_internal_id,)).fetchone()
        if msg and msg['tg_msg_id']:
            try:
                bot.delete_message(user_id, msg['tg_msg_id'])
            except: pass
        conn.execute('DELETE FROM messages WHERE id = ?', (msg_internal_id,))
    return redirect(f'/chat/{user_id}')

@app.route('/media/<path:filename>')
@requires_auth
def download_media(filename):
    media_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), 'media'))
    return send_from_directory(media_dir, filename)

@app.route('/')
@requires_auth
def index():
    with get_db_connection() as conn:
        raw_chats = conn.execute('''
            SELECT user_id as id, MAX(user_name) as name,
                   (SELECT text FROM messages WHERE user_id = m.user_id ORDER BY id DESC LIMIT 1) as last_text,
                   SUM(CASE WHEN is_read = 0 AND is_bot = 0 THEN 1 ELSE 0 END) as unread
            FROM messages m GROUP BY user_id ORDER BY MAX(timestamp) DESC
        ''').fetchall()

    processed_chats = []
    for row in raw_chats:
        chat_dict = dict(row)
        text = chat_dict['last_text'] or ""
        # Очистка текста для превью
        text = re.sub(r'\[PHOTO:[^\]]+\](?:<br>)?', '[Фото] ', text)
        text = re.sub(r'\[VIDEO:[^\]]+\](?:<br>)?', '[Видео] ', text)
        text = re.sub(r'\[STICKER:[^\]]+\](?:<br>)?', '[Стикер] ', text)
        text = re.sub(r'<[^>]+>', ' ', text)
        chat_dict['last_text'] = ' '.join(text.split())[:50]
        processed_chats.append(chat_dict)

    return render_template('index.html', chats=processed_chats)

@app.route('/chat/<int(signed=True):user_id>')
@requires_auth
def chat(user_id):
    page = request.args.get('page', 1, type=int)
    reply_to = request.args.get('reply_to', '')
    reply_name = request.args.get('reply_name', '')


    per_page = 15 # Немного увеличим для удобства альбомов
    
    with get_db_connection() as conn:
        conn.execute('UPDATE messages SET is_read = 1 WHERE user_id = ? AND is_bot = 0', (user_id,))
        total_msgs = conn.execute('SELECT COUNT(*) FROM messages WHERE user_id = ?', (user_id,)).fetchone()[0]
        total_pages = (total_msgs + per_page - 1) // per_page if total_msgs > 0 else 1
        
        page = max(1, min(page, total_pages))
        offset = (page - 1) * per_page
        
        raw_messages = conn.execute('''SELECT * FROM
                                  (SELECT * FROM messages WHERE user_id = ? ORDER BY id DESC LIMIT ? OFFSET ?)
                                   ORDER BY id ASC''', (user_id, per_page, offset)).fetchall()

        MONTHS = ["", "января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"]
        processed_messages = []
        name = "User"
        last_date = None
        


        for m in raw_messages:
            msg_dict = dict(m)
            # Защита от None в тексте
            msg_text = msg_dict.get('text') or ""
            
            # === НОВОЕ: Логика разделения по дням ===
            msg_dict['date_label'] = None
            ts = msg_dict.get('timestamp')
            if ts:
                # ts выглядит как '2026-05-03 14:40:14'
                current_date = ts.split(' ')[0] # Берем только '2026-05-03'
                
                if current_date != last_date:
                    last_date = current_date # Запоминаем новую дату
                    try:
                        y, mo, d = current_date.split('-')
                        # int(d) уберет нули (например, "03" станет "3")
                        msg_dict['date_label'] = f"{int(d)} {MONTHS[int(mo)]}"
                    except:
                        pass

            if not msg_dict['is_bot'] and msg_dict['user_name']:
                name = msg_dict['user_name']

            # Собираем ID всех медиа из сообщения
            photos = re.findall(r'\[PHOTO:(.+?)\]', msg_text)
            videos = re.findall(r'\[VIDEO:(.+?)\]', msg_text)
            stickers = re.findall(r'\[STICKER:(.+?)\]', msg_text)
            
            # Удаляем маркеры медиа из текста
            msg_text = re.sub(r'\[(?:PHOTO|VIDEO|STICKER):.+?\]', '', msg_text)
            # Убираем повисшие пустые строки в начале и конце
            msg_text = re.sub(r'^(?:<br>|\s)+|(?:<br>|\s)+$', '', msg_text)
            
            media_html = ""
            if photos or videos or stickers:
                # Используем flexbox для отображения элементов по ширине с переносом на новую строку
                media_html += '<div style="display: flex; flex-wrap: wrap; gap: 4px; margin-bottom: 5px;">'
                
                for pid in photos:
                    media_html += f'<a href="/media/{pid}.jpg" target="_blank"><img src="/media/thumb_{pid}.jpg" style="border: 1px solid #999; max-width: 100px; max-height: 100px; object-fit: cover;"></a>'
                    
                for vid in videos:
                    media_html += f'<a href="/play/{vid}"><img src="/media/thumb_{vid}.jpg" style="border: 1px solid #4db8ff; max-width: 100px; max-height: 100px; object-fit: cover;"></a>'
                    
                for sid in stickers:
                    media_html += f'<img src="/media/sticker_{sid}.gif" style="max-width: 100px; max-height: 100px;">'
                    
                media_html += '</div>'
            
            # Собираем всё вместе: сначала галерея, потом оставшийся текст под ней
            if media_html:
                msg_text = media_html + (f'<div style="margin-top: 4px;">{msg_text}</div>' if msg_text.strip() else '')

                        # === НОВОЕ: Универсальные реакции ===
            reactions_html = ""
            reactions_menu = ""
            if msg_dict.get('reactions'):
                try:
                    reactions_data = json.loads(msg_dict['reactions'])
                except:
                    reactions_data = {}
                
                # Отделяем служебный ключ, остальное — счётчики
                bot_reaction = reactions_data.pop('bot_reaction', None)
                counts = reactions_data   # теперь только пары эмодзи(или custom_id): количество
                
                items = []
                for emoji_key, count in sorted(counts.items()):
                    if count <= 0:
                        continue
                    
                    # Кастомная реакция или обычная?
                    if emoji_key.startswith('custom_'):
                        custom_id = emoji_key.split('_')[1]
                        img_path = f"/media/reaction_{custom_id}.gif"
                        # Проверка наличия файла будет в отдельной функции оптимизации,
                        # здесь просто прописываем путь.
                        emoji_img = f'<img src="{img_path}" width="16" height="16" style="vertical-align:middle; border:0;">'
                    else:
                        emoji_img = emoji.replace_emoji(emoji_key, replace=twemoji_replace_reaction)
                    
                    # Жирное число, если это реакция бота
                    is_mine = (bot_reaction is not None and bot_reaction == emoji_key)
                    count_style = 'font-weight:bold;' if is_mine else ''
                    
                    toggle_url = f"/toggle_reaction?user_id={user_id}&msg_id={msg_dict['id']}&reaction={emoji_key}"
                    item = (
                        f'<a href="{toggle_url}" style="text-decoration:none; color:#aaa; margin:0 3px;">'
                        f'[{emoji_img} <span style="{count_style}color:#fff;">{count}</span>]'
                        f'</a>'
                    )
                    items.append(item)
                
                if items:
                    reactions_html = '<div style="margin-top:4px; line-height:1.5;">' + ' '.join(items) + '</div>'
            
                # Выпадающее меню (расширенный список стандартных эмодзи)
                standard_reactions = [
                    "👍", "❤", "🔥", "😁", "😢", "💩", "👏", "🎉", "🤔", "😍",
                    "🤬", "😱", "🤝", "😴", "🤡", "🙏", "💋", "🌚", "🍌", "💊",
                    "⚽️", "🏆", "💰"
                ]
                menu_html = '<form action="/toggle_reaction" method="POST" style="display:inline; margin-left:5px;">'
                menu_html += f'<input type="hidden" name="user_id" value="{user_id}">'
                menu_html += f'<input type="hidden" name="msg_id" value="{msg_dict["id"]}">'
                menu_html += '<select name="reaction" onchange="this.form.submit()" style="font-size:11px; background:#111; color:#a6e22e; border:1px solid #444; padding:0;">'
                menu_html += '<option value="">+</option>'
                for r in standard_reactions:
                    menu_html += f'<option value="{r}">{r}</option>'
                menu_html += '</select></form>'
                reactions_menu = menu_html
            
            # Сохраняем в словаре, чтобы передать в шаблон отдельно от текста
            msg_dict['reactions_html'] = reactions_html
            msg_dict['reactions_menu'] = reactions_menu


            msg_dict['text'] = msg_text
            processed_messages.append(msg_dict)

        last_id = processed_messages[-1]['id'] if processed_messages else 0

    return render_template('chat.html', messages=processed_messages, user_id=user_id, user_name=name, last_id=last_id, current_page=page, total_pages=total_pages, reply_to=reply_to, reply_name=reply_name)




@app.route('/send', methods=['POST'])
@requires_auth
def send():
    user_id = request.form['user_id']
    raw_text = request.form.get('text', '').strip()
    photo_file = request.files.get('photo')
    # Ловим ID сообщения, на которое отвечаем
    reply_to = request.form.get('reply_to')

    if 'send_ru' in request.form:
        qwerty_map = {
            'q': 'й', 'w': 'ц', 'e': 'у', 'r': 'к', 't': 'е', 'y': 'н', 'u': 'г', 'i': 'ш', 'o': 'щ', 'p': 'з', 'P': 'х',
            'a': 'ф', 's': 'ы', 'd': 'в', 'f': 'а', 'g': 'п', 'h': 'р', 'j': 'о', 'k': 'л', 'l': 'д', 
            'z': 'я', 'x': 'ч', 'c': 'с', 'v': 'м', 'b': 'и', 'n': 'т', 'm': 'ь', ';': 'б', ':': 'ю', '@': 'ж', "?": 'э',
            'Q': 'Й', 'W': 'Ц', 'E': 'У', 'R': 'К', 'T': 'Е', 'Y': 'Н', 'U': 'Г', 'I': 'Ш', 'O': 'Щ',
            'A': 'Ф', 'S': 'Ы', 'D': 'В', 'F': 'А', 'G': 'П', 'H': 'Р', 'J': 'О', 'K': 'Л', 'L': 'Д',
            'Z': 'Я', 'X': 'Ч', 'C': 'С', 'V': 'М', 'B': 'И', 'N': 'Т', 'M': 'Ь', 
        }
        # Переводим текст: меняем символы по словарю, неизвестные (пробелы, цифры) оставляем как есть
        # Делаем перевод
        translated = ''.join(qwerty_map.get(char, char) for char in raw_text)
        
        # Склеиваем: сначала русский, потом с новой строки оригинал в скобках
        # \n создаст перенос строки в Telegram
        raw_text = translated #+ "                  _автоматическая транслитерация:[" + raw_text + "]_"


    safe_text = html.escape(raw_text)
    safe_text = re.sub(r'\*(.+?)\*', r'<b>\1</b>', safe_text)
    safe_text = re.sub(r'_(.+?)_', r'<i>\1</i>', safe_text)

    reply_prefix = ""
    with get_db_connection() as conn:
        # Если это ответ, достаем из нашей БД текст оригинала для превью
        if reply_to:
            orig_msg = conn.execute('SELECT user_name, text, is_bot FROM messages WHERE tg_msg_id = ?', (reply_to,)).fetchone()
            if orig_msg:
                # Очищаем оригинальный текст от HTML-тегов картинок/видео для цитаты
                clean_text = re.sub(r'<[^>]+>', ' ', orig_msg['text']).strip()
                clean_text = (clean_text[:30] + '...') if len(clean_text) > 30 else clean_text
                r_name = "Я" if orig_msg['is_bot'] else (orig_msg['user_name'] or "Unknown")
                # Получаем динамический цвет для полоски
                bar_color = get_user_color(r_name)

                reply_prefix = f'''
                <table cellpadding="0" cellspacing="0" style="margin:2px 0 2px 0;">
                    <tr>
                        <td width="3" bgcolor="{bar_color}"></td>
                        <td style="padding-left:4px; font-size:10px; color:#aaa;">
                            <b>{r_name}</b><br>{clean_text}
                        </td>
                    </tr>
                </table>
                '''

        if photo_file and photo_file.filename:
            try:
                # Добавляем параметр reply_to_message_id
                sent_msg = bot.send_photo(user_id, photo_file, caption=safe_text, parse_mode='HTML', reply_to_message_id=reply_to)
                file_id = sent_msg.photo[-1].file_id
                process_telegram_photo(bot, file_id)

                content_text = reply_prefix + f"[PHOTO:{file_id}]<br>{safe_text}"
                conn.execute('INSERT INTO messages (user_id, text, is_bot, tg_msg_id) VALUES (?, ?, 1, ?)',
                             (user_id, content_text, sent_msg.message_id))
            except Exception as e:
                print(f"Ошибка отправки фото: {e}")

        elif safe_text:
            try:
                # Добавляем параметр reply_to_message_id
                sent_msg = bot.send_message(user_id, safe_text, parse_mode='HTML', reply_to_message_id=reply_to)
                content_text = reply_prefix + safe_text
                conn.execute('INSERT INTO messages (user_id, text, is_bot, tg_msg_id) VALUES (?, ?, 1, ?)',
                             (user_id, content_text, sent_msg.message_id))
            except Exception as e:
                print(f"Ошибка отправки текста: {e}")

    return redirect(f'/chat/{user_id}')








