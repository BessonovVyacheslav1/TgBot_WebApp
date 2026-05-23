import html


def format_size(size_bytes):
    """Превращает байты в читаемый формат (KB, MB)"""
    if not size_bytes: return "0 B"
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{round(size_bytes / 1024)} KB"
    else:
        return f"{round(size_bytes / (1024 * 1024), 1)} MB"

def format_duration(seconds):
    """Превращает секунды в минуты:секунды"""
    if not seconds: return "0:00"
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"

def get_user_color(name):
    """Генерирует постоянный цвет на основе имени пользователя"""
    colors = ['#f44', '#ffaa00', '#4db8ff', '#b84dff', '#00e6e6', '#ff4d94']
    if not name or name == "Я": 
        return '#a6e22e' # Твой цвет всегда зеленый
    return colors[sum(ord(c) for c in name) % len(colors)]

def twemoji_replace_chat(chars, data_dict):
    """Крупные эмодзи для текста сообщений (18x18)"""
    hex_code = '-'.join(f'{ord(c):x}' for c in chars).replace('-fe0f', '')
    return f'<img src="https://cdnjs.cloudflare.com/ajax/libs/twemoji/14.0.2/72x72/{hex_code}.png" width="18" height="18" style="vertical-align: middle; border: 0;">'

def twemoji_replace_reaction(chars, data_dict):
    """Мелкие эмодзи для реакций с фоном (14x14)"""
    hex_code = '-'.join(f'{ord(c):x}' for c in chars).replace('-fe0f', '')
    return f'<img src="https://cdnjs.cloudflare.com/ajax/libs/twemoji/14.0.2/72x72/{hex_code}.png" width="14" height="14" style="vertical-align: middle; border: 0; background: #222; border-radius: 3px; padding: 1px;">'

def apply_formatting(text, entities):
    """Парсинг Telegram-сущностей в HTML (жирный, курсив, цитаты, ссылки)"""
    if not entities:
        return text
    
    text_utf16 = text.encode('utf-16-le')
    insertions = {}
    entities = sorted(entities, key=lambda e: (e.offset, -e.length))
    
    for ent in entities:
        start = ent.offset * 2
        end = (ent.offset + ent.length) * 2
        
        prefix, suffix = "", ""
        if ent.type == 'bold':
            prefix, suffix = '<b>', '</b>'
        elif ent.type == 'italic':
            prefix, suffix = '<i>', '</i>'
        elif ent.type == 'underline':
            prefix, suffix = '<u>', '</u>'
        elif ent.type == 'strikethrough':
            prefix, suffix = '<s>', '</s>'
        elif ent.type == 'code' or ent.type == 'pre':
            prefix, suffix = '<code style="background:#222; color:#fff; padding:2px;">', '</code>'
        elif ent.type == 'blockquote':
            prefix = '''
            <table cellpadding="0" cellspacing="0" style="margin:2px 0 2px 0;">
                <tr>
                    <td width="3" bgcolor="#4db8ff"></td>
                    <td style="padding-left:4px; font-size:10px; color:#aaa;">
            '''
            suffix = '''
                    </td>
                </tr>
            </table>
            '''
        elif ent.type == 'url':
            extracted = text_utf16[start:end].decode('utf-16-le', errors='ignore')
            prefix = f'<a href="{extracted}" target="_blank" style="color: #4db8ff; text-decoration: underline;">'
            suffix = '</a>'
        elif ent.type == 'text_link':
            prefix = f'<a href="{ent.url}" target="_blank" style="color: #4db8ff; text-decoration: underline;">'
            suffix = '</a>'
        elif ent.type == 'custom_emoji':
            prefix = f'<img src="/media/emoji_{ent.custom_emoji_id}.gif" width="20" height="20" style="vertical-align: middle; border: 0;"><span style="display:none;">'
            suffix = '</span>'
        else:
            continue
            
        if start not in insertions: insertions[start] = []
        if end not in insertions: insertions[end] = []
        
        insertions[start].append(prefix)
        insertions[end].insert(0, suffix)
        
    result = ""
    current_chunk = b""
    for i in range(0, len(text_utf16) + 2, 2):
        if i in insertions:
            if current_chunk:
                result += current_chunk.decode('utf-16-le', errors='ignore')
                current_chunk = b""
            for tag in insertions[i]:
                result += tag
        if i < len(text_utf16):
            current_chunk += text_utf16[i:i+2]
            
    return result

