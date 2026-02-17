"""
Модуль конфигурации бота.

Загружает настройки из переменных окружения (.env файл).
Использует python-dotenv для автоматической загрузки .env файла.
"""

import os
from dotenv import load_dotenv

# Загружаем переменные окружения из файла .env
# Если файл не найден, будут использованы только системные переменные окружения
load_dotenv()


class Config:
    """
    Класс конфигурации бота.
    
    Хранит все необходимые настройки для работы бота.
    """
    
    # Токен бота, полученный от @BotFather
    # Обязательный параметр, без него бот не запустится
    BOT_TOKEN = os.getenv("BOT_TOKEN")
    
    # ID приватного канала для хранения изображений
    # Канал должен начинаться с -100 (например, -1001234567890)
    # Бот должен быть администратором в этом канале
    CHANNEL_ID = os.getenv("CHANNEL_ID")
    
    # ID владельца бота (Telegram User ID)
    # Только этот пользователь сможет пользоваться ботом
    # Узнать свой ID можно через бота @userinfobot
    OWNER_ID = os.getenv("OWNER_ID")
    
    # Путь к файлу базы данных SQLite
    # По умолчанию база данных хранится в файле images.db
    DATABASE_PATH = os.getenv("DATABASE_PATH", "images.db")
    
    @classmethod
    def validate(cls) -> None:
        """
        Проверяет наличие всех обязательных переменных окружения.
        
        Raises:
            ValueError: Если отсутствует обязательная переменная окружения.
        """
        required_vars = {
            "BOT_TOKEN": cls.BOT_TOKEN,
            "CHANNEL_ID": cls.CHANNEL_ID,
            "OWNER_ID": cls.OWNER_ID,
        }
        
        missing = [name for name, value in required_vars.items() if not value]
        
        if missing:
            raise ValueError(
                f"Отсутствуют обязательные переменные окружения: {', '.join(missing)}. "
                "Проверьте файл .env"
            )
    
    @classmethod
    def get_owner_id_int(cls) -> int:
        """
        Возвращает ID владельца как целое число.
        
        Returns:
            int: ID владельца бота.
            
        Raises:
            ValueError: Если OWNER_ID не является корректным числом.
        """
        if not cls.OWNER_ID:
            raise ValueError("OWNER_ID не настроен")
        return int(cls.OWNER_ID)
