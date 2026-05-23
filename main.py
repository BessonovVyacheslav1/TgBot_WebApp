import threading
from config import PORT
from instances import app, bot
from database import init_db
from media_utils import sync_all_avatars # Импортируем нашу функцию

# Регистрируем хендлеры
import tg_bot
import web_app

if __name__ == '__main__':
    print("Инициализация базы данных...")
    init_db()
    
    # Запускаем проверку аватарок как часть основного процесса бота
    # Передаем bot в качестве аргумента
    print("Запуск проверки аватарок...")
    threading.Thread(target=sync_all_avatars, args=(bot,), daemon=True).start()
    
    print("Запуск Telegram-поллинга...")
    threading.Thread(target=bot.infinity_polling, daemon=True).start()
    
    print(f"Запуск Web-интерфейса на порту {PORT}...")
    app.run(host='0.0.0.0', port=PORT, threaded=True)



   
