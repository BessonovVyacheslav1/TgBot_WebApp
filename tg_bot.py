import os
import html
import emoji
from instances import bot
from database import get_db_connection # Импортируем нашу новую функцию
from utils import get_user_color, twemoji_replace_chat, apply_formatting, format_size, format_duration
from media_utils import (
    process_telegram_photo, 
    check_and_download_avatar, 
    convert_to_gif, 
    process_custom_emoji, 
    process_telegram_video_as_photo
)



# === ОБРАБОТЧИК ТЕКСТА И МЕДИА ===
@bot.channel_post_handler(content_types=['text', 'photo', 'document', 'audio', 'video', 'voice', 'animation'])
@bot.message_handler(content_types=['text', 'photo', 'document', 'audio', 'video', 'voice', 'animation'])
def handle_message(message):
    user_id = message.chat.id
    check_and_download_avatar(bot, user_id)
    
    # 1. ОБРАБОТКА ПЕРЕСЛАННЫХ СООБЩЕНИЙ (FWD)
    prefix = ""
    if message.forward_origin:
        origin = message.forward_origin
        fwd_name = "Unknown"
        if origin.type == 'user': fwd_name = origin.sender_user.first_name
        elif origin.type in ['chat', 'channel']: fwd_name = origin.chat.title + (f" ({origin.author_signature})" if getattr(origin, 'author_signature', None) else "")
        elif origin.type == 'hidden_user': fwd_name = origin.sender_user_name
        
        safe_fwd = html.escape(fwd_name if fwd_name else "Unknown")
        fwd_html = emoji.replace_emoji(safe_fwd, replace=twemoji_replace_chat)
        prefix = f'<div style="color: #888; font-size: 11px; margin-bottom: 3px;">[Fwd: <b>{fwd_html}</b>]</div>'

    # 2. ОБРАБОТКА ОТВЕТОВ (REPLY)
    reply_prefix = ""
    if message.reply_to_message:
        r_msg = message.reply_to_message
        r_text = r_msg.text or r_msg.caption or "Медиа"
        r_text = (r_text[:40] + '...') if len(r_text) > 40 else r_text
        r_text = html.escape(r_text)
        
        # Безопасное получение имени (для каналов и групп)
        if r_msg.chat.type == 'channel':
            r_name = r_msg.chat.title or "Channel"
        else:
            r_name = r_msg.from_user.first_name if (r_msg.from_user and r_msg.from_user.first_name) else "Unknown"
            
        safe_r_name = html.escape(r_name)
        r_name_html = emoji.replace_emoji(safe_r_name, replace=twemoji_replace_chat)
        
        # Динамический цвет полоски
        bar_color = get_user_color(r_name) 
        
        # Табличный рендер
        reply_prefix = f'''
        <table cellpadding="0" cellspacing="0" style="margin:2px 0 2px 0;">
            <tr>
                <td width="3" bgcolor="{bar_color}"></td>
                <td style="padding-left:4px; font-size:10px; color:#aaa;">
                    <b>{r_name_html}</b><br>{r_text}
                </td>
            </tr>
        </table>
        '''

    # 3. ЭМОДЗИ И МЕДИА
    for entities in [message.entities, message.caption_entities]:
        if entities:
            for ent in entities:
                if ent.type == 'custom_emoji': 
                    process_custom_emoji(bot, ent.custom_emoji_id)
    
    media_marker = ""
    
    if message.content_type == 'photo':
        file_id = message.photo[-1].file_id
        process_telegram_photo(bot, file_id)
        media_marker = f"[PHOTO:{file_id}]"
        
    elif message.content_type == 'video':
        file_id = message.video.file_id
        video_thumb = getattr(message.video, 'thumbnail', None) or getattr(message.video, 'thumb', None)
        
        size_str = format_size(message.video.file_size)
        dur_str = format_duration(message.video.duration)
        
        if video_thumb:
            process_telegram_video_as_photo(bot, file_id, video_thumb.file_id, dur_str, size_str)
            media_marker = f"[VIDEO:{file_id}]"
        else:
            media_marker = f'<a href="/play/{file_id}" target="_blank" style="color:#4db8ff; text-decoration:underline;">Видео ({dur_str}, {size_str})</a>'
            
    elif message.content_type == 'document':
        doc = message.document
        size_str = format_size(doc.file_size)
        file_name = html.escape(doc.file_name or "document.file")
        media_marker = f'<a href="/play/{doc.file_id}" target="_blank" style="color:#4db8ff; text-decoration:underline;">{file_name} ({size_str})</a>'

    elif message.content_type == 'audio':
        aud = message.audio
        size_str = format_size(aud.file_size)
        dur_str = format_duration(aud.duration)
        
        # 1. Достаем метаданные (Телеграм уже всё спарсил!)
        performer = aud.performer
        title = aud.title
        file_name = html.escape(aud.file_name or "audio.mp3")
        
        if performer and title:
            song_name = html.escape(f"{performer} - {title}")
        elif title:
            song_name = html.escape(title)
        else:
            song_name = "Неизвестный трек"

        # 2. Достаем обложку альбома
        thumb = getattr(aud, 'thumbnail', None) or getattr(aud, 'thumb', None)
        thumb_html = ""
        if thumb:
            # Скачиваем ТОЛЬКО картинку альбома с помощью нашей функции
            process_telegram_photo(bot, thumb.file_id)
            thumb_html = f'<a href="/play/{aud.file_id}" target="_blank"><img src="/media/thumb_{thumb.file_id}.jpg" width="40" height="40" style="border: 1px solid #555; object-fit: cover; display: block;"></a>'
        else:
            # Если обложки нет, рисуем строгий квадрат [ > ]
            thumb_html = f'<div style="width:40px; height:40px; background:#222; border: 1px solid #444; text-align:center; line-height:40px;"><a href="/play/{aud.file_id}" target="_blank" style="color:#a6e22e; text-decoration:none; font-size:14px; font-weight:bold; display:block;">[ &gt; ]</a></div>'
            
        # 3. Красивая табличная верстка карточки трека
        media_marker = f'''
        <table cellpadding="0" cellspacing="0" style="margin-top:4px; border:1px solid #444; background:#111; width:100%;">
            <tr>
                <td style="padding:2px; width:44px; vertical-align:top;">
                    {thumb_html}
                </td>
                <td style="padding:4px; font-size:11px; vertical-align:top;">
                    <b style="color:#fff;">♫ {song_name}</b><br>
                    <a href="/play/{aud.file_id}" target="_blank" style="color:#888; text-decoration:underline;">{file_name}</a><br>
                    <span style="color:#aaa;">{dur_str} • {size_str}</span>
                </td>
            </tr>
        </table>
        '''

    elif message.content_type == 'poll':
        # Опросы на нокии проходить сложно, просто выведем вопрос
        question = html.escape(message.poll.question)
        media_marker = f'<div style="color:#ffaa00; font-size:11px;">📊 Опрос: <b>{question}</b> <br><i style="color:#888;">(Голосование недоступно)</i></div>'


    elif message.content_type == 'animation':
        anim = message.animation
        file_id = anim.file_id
        size_str = format_size(anim.file_size)

        # Достаем превьюшку, чтобы нарисовать кнопку
        thumb = getattr(anim, 'thumbnail', None) or getattr(anim, 'thumb', None)
        if thumb:
            # Используем ту же функцию, что и для видео, но пишем "GIF" вместо длительности
            process_telegram_video_as_photo(bot, file_id, thumb.file_id, "GIF", size_str)
            media_marker = f"[VIDEO:{file_id}]"
        else:
            media_marker = f'<a href="/play/{file_id}" target="_blank" style="color:#4db8ff; text-decoration:underline;">🎞 GIF-анимация ({size_str})</a>'

    elif message.content_type == 'location':
        lat = message.location.latitude
        lon = message.location.longitude
        # Даем простую ссылку на Google Карты — самый надежный вариант для старых мобилок
        media_marker = f'<a href="http://maps.google.com/maps?q={lat},{lon}" target="_blank" style="color:#4db8ff; text-decoration:underline;">📍 Геолокация (Карта)</a>'

    elif message.content_type == 'contact':
        c = message.contact
        name = html.escape(c.first_name + (" " + c.last_name if c.last_name else ""))
        phone = c.phone_number
        # Магическая ссылка tel: для быстрого набора
        media_marker = f'''
        <div style="margin-top:4px; padding:2px; border:1px solid #444; background:#111; font-size:11px; color:#aaa;">
            <b>👤 Контакт:</b> {name}<br>
            <a href="tel:{phone}" style="color:#a6e22e; text-decoration:none; font-weight:bold;">{phone}</a>
        </div>
        '''

    elif message.content_type == 'voice':
        voice = message.voice
        size_str = format_size(voice.file_size)
        dur_str = format_duration(voice.duration)
        
        media_marker = f'''
        <table cellpadding="0" cellspacing="0" style="margin-top:4px; border:1px solid #444; background:#111; width:100%;">
            <tr>
                <td style="padding:4px; width:40px; text-align:center; border-right:1px solid #444;">
                    <a href="/play/{voice.file_id}" target="_blank" style="color:#a6e22e; text-decoration:none; font-size:14px; font-weight:bold;">[ &gt; ]</a>
                </td>
                <td style="padding:4px; font-size:11px; color:#aaa;">
                    <b>Голосовое</b><br>
                    {dur_str} • {size_str}
                </td>
            </tr>
        </table>
        '''

    
    
    # СБОРКА ТЕКСТА
    text_src = message.text or message.caption
    entities = message.entities or message.caption_entities
    formatted_text = apply_formatting(text_src, entities) if text_src else ""
    caption = emoji.replace_emoji(formatted_text, replace=twemoji_replace_chat) if formatted_text else ""
    
    final_text = prefix + reply_prefix + ("<br>".join([p for p in [media_marker, caption] if p]))

    # ИМЯ ОТПРАВИТЕЛЯ
    if message.chat.type == 'channel':
        base_name = message.chat.title or "Channel"
        if message.author_signature:
            sender_name = f"{base_name} ({message.author_signature})"
        else:
            sender_name = base_name
    elif message.sender_chat:
        # Если пишет канал (в комментариях группы) или анонимный админ
        sender_name = message.sender_chat.title or "Channel"
    else:
        # Конкретный пользователь (берем из from_user, а не из chat!)
        if message.from_user:
            sender_name = message.from_user.first_name or "Unknown"
            # Можно добавить фамилию, если есть, для точности
            if message.from_user.last_name:
                sender_name += f" {message.from_user.last_name}"
        else:
            sender_name = "Unknown"

    safe_sender = html.escape(sender_name)
    sender_html = emoji.replace_emoji(safe_sender, replace=twemoji_replace_chat)


    # СОХРАНЕНИЕ В БАЗУ
    with get_db_connection() as conn: 
        group_id = message.media_group_id
        if group_id:
            row = conn.execute('SELECT id, text FROM messages WHERE media_group_id = ?', (group_id,)).fetchone()
            if row:
                addon = f" {media_marker}" if media_marker else ""
                if caption:
                    addon += f"<br>{caption}"
                
                # Добавляем плашку ответа к альбому
                if reply_prefix and reply_prefix not in row['text']:
                    addon = f"<br>{reply_prefix}" + addon
                
                new_text = row['text'] + addon
                conn.execute('UPDATE messages SET text = ? WHERE id = ?', (new_text, row['id']))
                return
                
        conn.execute('INSERT INTO messages (user_id, user_name, text, is_bot, tg_msg_id, media_group_id) VALUES (?, ?, ?, 0, ?, ?)',
                     (user_id, sender_html, final_text, message.message_id, group_id))

              
# === ОБРАБОТЧИК СТИКЕРОВ ===

@bot.channel_post_handler(content_types=['sticker'])
@bot.message_handler(content_types=['sticker'])
def handle_sticker(message):
    user_id = message.chat.id
    check_and_download_avatar(bot, user_id)
    
    sticker = message.sticker
    input_path = None
    try:
        # Проверяем наличие превью (в новых и старых версиях Telebot оно может называться по-разному)
        thumb = getattr(sticker, 'thumbnail', None) or getattr(sticker, 'thumb', None)
        
        # Если стикер векторный (.tgs) и у него есть превью — качаем именно превью
        if getattr(sticker, 'is_animated', False) and thumb:
            file_info = bot.get_file(thumb.file_id)
        else:
            # Для обычных картинок (.webp) или видео-стикеров (.webm) качаем оригинал
            file_info = bot.get_file(sticker.file_id)
            
        downloaded_file = bot.download_file(file_info.file_path)
        
        ext = file_info.file_path.split('.')[-1]
        input_path = f"media/temp_{sticker.file_id}.{ext}"
        output_gif = f"media/sticker_{sticker.file_id}.gif"
        
        with open(input_path, 'wb') as f:
            f.write(downloaded_file)
        
        # Перегоняем в легкий GIF для Nokia
        if convert_to_gif(input_path, output_gif):
            content_text = f"[STICKER:{sticker.file_id}]"
        else:
            content_text = "[Sticker]"
                

            # ИМЯ ОТПРАВИТЕЛЯ
        if message.chat.type == 'channel':
            base_name = message.chat.title or "Channel"
            if message.author_signature:
                sender_name = f"{base_name} ({message.author_signature})"
            else:
                sender_name = base_name
        elif message.sender_chat:
            # Если пишет канал (в комментариях группы) или анонимный админ
            sender_name = message.sender_chat.title or "Channel"
        else:
            # Конкретный пользователь (берем из from_user, а не из chat!)
            if message.from_user:
                sender_name = message.from_user.first_name or "Unknown"
                # Можно добавить фамилию, если есть, для точности
                if message.from_user.last_name:
                    sender_name += f" {message.from_user.last_name}"
            else:
                sender_name = "Unknown"

        safe_sender = html.escape(sender_name)
        sender_html = emoji.replace_emoji(safe_sender, replace=twemoji_replace_chat)




           
        with get_db_connection() as conn:
            conn.execute('INSERT INTO messages (user_id, user_name, text, is_bot, tg_msg_id) VALUES (?, ?, ?, 0, ?)',
                         (user_id, sender_html, content_text, message.message_id))
    except Exception as e:
        print(f"Ошибка стикера: {e}")
    finally:
        # Подчищаем хвосты
        if input_path and os.path.exists(input_path):
            os.remove(input_path)



