"""
Модуль работы с базой данных SQLite.

Использует aiosqlite для асинхронной работы с SQLite.
Хранит информацию о сохранённых изображениях:
- id: порядковый номер (автоинкремент)
- channel_message_id: ID сообщения в канале
- user_id: ID владельца изображения
- created_at: время загрузки
"""

import aiosqlite
from datetime import datetime
from typing import Optional


class ImageDatabase:
    """
    Класс для работы с базой данных изображений.
    
    Управляет подключением к SQLite и предоставляет методы
    для добавления и получения записей об изображениях.
    """
    
    def __init__(self, db_path: str):
        """
        Инициализирует подключение к базе данных.
        
        Args:
            db_path: Путь к файлу базы данных SQLite.
        """
        self.db_path = db_path
        self._connection: Optional[aiosqlite.Connection] = None
    
    async def connect(self) -> None:
        """
        Устанавливает подключение к базе данных и создаёт таблицу.
        
        Создаёт таблицу images, если она не существует.
        Таблица содержит:
        - id: первичный ключ, автоинкремент (порядковый номер для пользователя)
        - channel_message_id: ID сообщения в канале (для поиска файла)
        - user_id: ID пользователя, загрузившего изображение
        - created_at: timestamp времени загрузки
        """
        self._connection = await aiosqlite.connect(self.db_path)
        
        # Включаем режим WAL для лучшей производительности при concurrent access
        await self._connection.execute("PRAGMA journal_mode=WAL")
        
        # Создаём таблицу, если она не существует
        await self._connection.execute("""
            CREATE TABLE IF NOT EXISTS images (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel_message_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Создаём индекс для быстрого поиска по channel_message_id
        await self._connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_channel_message_id 
            ON images(channel_message_id)
        """)
        
        # Создаём индекс для быстрого поиска по user_id
        await self._connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_user_id 
            ON images(user_id)
        """)
        
        # Сохраняем изменения
        await self._connection.commit()
    
    async def close(self) -> None:
        """
        Закрывает подключение к базе данных.
        
        Должен вызываться при завершении работы бота.
        """
        if self._connection:
            await self._connection.close()
    
    async def add_image(
        self,
        channel_message_id: int,
        user_id: int
    ) -> int:
        """
        Добавляет запись о новом изображении в базу данных.
        
        Args:
            channel_message_id: ID сообщения в канале, где сохранено изображение.
            user_id: ID пользователя, загрузившего изображение.
            
        Returns:
            int: Порядковый номер изображения (id записи).
        """
        if not self._connection:
            raise RuntimeError("База данных не подключена. Вызовите connect()")
        
        cursor = await self._connection.execute(
            """
            INSERT INTO images (channel_message_id, user_id, created_at)
            VALUES (?, ?, ?)
            """,
            (channel_message_id, user_id, datetime.utcnow())
        )
        
        await self._connection.commit()
        
        # Возвращаем ID новой записи (порядковый номер)
        return cursor.lastrowid
    
    async def get_image_by_id(
        self,
        image_id: int,
        user_id: Optional[int] = None
    ) -> Optional[tuple]:
        """
        Получает запись об изображении по порядковому номеру.
        
        Args:
            image_id: Порядковый номер изображения.
            user_id: ID пользователя для проверки прав доступа (опционально).
                     Если указан, вернёт запись только если она принадлежит этому пользователю.
            
        Returns:
            tuple: Кортеж (id, channel_message_id, user_id, created_at) или None,
                   если запись не найдена.
        """
        if not self._connection:
            raise RuntimeError("База данных не подключена. Вызовите connect()")
        
        if user_id is not None:
            # Ищем запись с проверкой владельца
            cursor = await self._connection.execute(
                """
                SELECT id, channel_message_id, user_id, created_at
                FROM images
                WHERE id = ? AND user_id = ?
                """,
                (image_id, user_id)
            )
        else:
            # Ищем запись без проверки владельца
            cursor = await self._connection.execute(
                """
                SELECT id, channel_message_id, user_id, created_at
                FROM images
                WHERE id = ?
                """,
                (image_id,)
            )
        
        return await cursor.fetchone()
    
    async def get_image_count(self, user_id: Optional[int] = None) -> int:
        """
        Получает общее количество сохранённых изображений.
        
        Args:
            user_id: ID пользователя для подсчёта только его изображений (опционально).
            
        Returns:
            int: Количество изображений.
        """
        if not self._connection:
            raise RuntimeError("База данных не подключена. Вызовите connect()")
        
        if user_id is not None:
            cursor = await self._connection.execute(
                "SELECT COUNT(*) FROM images WHERE user_id = ?",
                (user_id,)
            )
        else:
            cursor = await self._connection.execute(
                "SELECT COUNT(*) FROM images"
            )
        
        result = await cursor.fetchone()
        return result[0] if result else 0
    
    async def get_last_image_id(self, user_id: Optional[int] = None) -> Optional[int]:
        """
        Получает ID последнего добавленного изображения.
        
        Args:
            user_id: ID пользователя для поиска последнего его изображения (опционально).
            
        Returns:
            Optional[int]: ID последнего изображения или None, если изображений нет.
        """
        if not self._connection:
            raise RuntimeError("База данных не подключена. Вызовите connect()")
        
        if user_id is not None:
            cursor = await self._connection.execute(
                """
                SELECT id FROM images 
                WHERE user_id = ? 
                ORDER BY id DESC LIMIT 1
                """,
                (user_id,)
            )
        else:
            cursor = await self._connection.execute(
                "SELECT id FROM images ORDER BY id DESC LIMIT 1"
            )
        
        result = await cursor.fetchone()
        return result[0] if result else None
