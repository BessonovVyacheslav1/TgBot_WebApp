import sqlite3
import sys

DB_NAME = 'base.db' # Убедись, что имя базы правильное

def main():
    print("=== Утилита управления базой Nokia Bot ===")
    
    try:
        with sqlite3.connect(DB_NAME) as conn:
            conn.row_factory = sqlite3.Row
            
            # Собираем статистику по чатам
            chats = conn.execute('''
                SELECT user_id, MAX(user_name) as name, COUNT(id) as count 
                FROM messages 
                GROUP BY user_id 
                ORDER BY count DESC
            ''').fetchall()
            
            if not chats:
                print("База данных девственно чиста!")
                return

            print("\nСписок чатов в базе:")
            print("-" * 50)
            for i, chat in enumerate(chats):
                name = chat['name'].replace('<img', '[img') # чтобы HTML не ломал вывод в консоли
                print(f"[{i}] {name} (ID: {chat['user_id']}) — {chat['count']} сообщений")
            print("-" * 50)
            
            print("\nКоманды:")
            print(" 0, 1, 2... - Введите номер чата для удаления ЕГО истории")
            print(" all        - Полностью очистить базу (все чаты)")
            print(" q          - Выход")
            
            choice = input("\nВаш выбор > ").strip().lower()
            
            if choice == 'q':
                print("Выход.")
                sys.exit(0)
                
            elif choice == 'all':
                confirm = input("ВНИМАНИЕ! Точно удалить ВООБЩЕ ВСЕ сообщения? (y/n): ")
                if confirm.lower() == 'y':
                    conn.execute('DELETE FROM messages')
                    print("База полностью очищена! Можно начинать с чистого листа.")
                else:
                    print("Отмена.")
                    
            else:
                try:
                    idx = int(choice)
                    if 0 <= idx < len(chats):
                        chat_to_delete = chats[idx]
                        user_id = chat_to_delete['user_id']
                        
                        confirm = input(f"Удалить {chat_to_delete['count']} сообщений из чата '{chat_to_delete['name']}'? (y/n): ")
                        if confirm.lower() == 'y':
                            conn.execute('DELETE FROM messages WHERE user_id = ?', (user_id,))
                            print(f"Успешно! Чат {chat_to_delete['name']} удален из базы.")
                        else:
                            print("Отмена.")
                    else:
                        print("Ошибка: Чата с таким номером нет в списке.")
                except ValueError:
                    print("Ошибка: Неверная команда.")
                    
    except sqlite3.Error as e:
        print(f"Ошибка работы с базой данных: {e}")

if __name__ == '__main__':
    main()

