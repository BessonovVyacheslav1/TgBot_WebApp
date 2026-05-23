import sqlite3
import html
import emoji

# Наш стандартный конвертер
def twemoji_replacer(chars, data_dict):
    hex_code = '-'.join(f'{ord(c):x}' for c in chars).replace('-fe0f', '')
    return f'<img src="https://cdnjs.cloudflare.com/ajax/libs/twemoji/14.0.2/72x72/{hex_code}.png" width="18" height="18" style="vertical-align: middle; border: 0;">'

DB_NAME = 'base.db' # Убедись, что тут правильное имя твоей базы (messages.db или base.db)

def fix_database():
    print("Открываем базу данных...")
    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        
        # Ищем все сообщения, в именах которых еще нет картинок (тегов <img)
        rows = conn.execute('SELECT id, user_name FROM messages WHERE user_name NOT LIKE "%<img%"').fetchall()
        
        updated_count = 0
        for row in rows:
            old_name = row['user_name']
            if old_name:
                # Прогоняем старое имя через экранирование и замену эмодзи
                safe_name = html.escape(old_name)
                new_name = emoji.replace_emoji(safe_name, replace=twemoji_replacer)
                
                # Если имя изменилось (были эмодзи), обновляем запись в базе
                if old_name != new_name:
                    conn.execute('UPDATE messages SET user_name = ? WHERE id = ?', (new_name, row['id']))
                    updated_count += 1
                    
    print(f"Готово! Успешно обновлено имен: {updated_count}")

if __name__ == '__main__':
    fix_database()
