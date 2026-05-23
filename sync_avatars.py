from database import get_db_connection
from instances import bot
from media_utils import check_and_download_avatar

def sync_all_avatars():
    print("--- Запуск полной синхронизации аватарок ---")
    
    with get_db_connection() as conn:
        # Получаем всех уникальных пользователей из базы
        users = conn.execute('SELECT DISTINCT user_id, user_name FROM messages').fetchall()

    if not users:
        print("База пуста, некого синхронизировать.")
        return

    for row in users:
        uid = row['user_id']
        name = row['user_name'] or "Unknown"
        print(f"Проверка аватара для: {name} (ID: {uid})...")
        # Функция сама проверит наличие файла и скачает, если его нет
        check_and_download_avatar(bot, uid)

    print("--- Синхронизация завершена! ---")

if __name__ == '__main__':
    sync_all_avatars()


