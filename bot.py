"""
Telegram-бот для сохранения изображений в приватный канал.

Функционал:
- Принимает изображения от пользователя
- Сохраняет их в приватный канал без сжатия (как документ)
- Позволяет получать сохранённые изображения по порядковому номеру

Использует aiogram 3.x для асинхронной работы с Telegram API.
"""

import asyncio
import logging

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, BufferedInputFile
from aiogram.exceptions import TelegramForbiddenError, TelegramBadRequest

from config import Config
from database import ImageDatabase

# Настраиваем логирование
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Создаём роутер для обработки сообщений
router = Router()

# Глобальная переменная для доступа к базе данных
db: ImageDatabase | None = None


def is_owner(user_id: int) -> bool:
    """
    Проверяет, является ли пользователь владельцем бота.
    
    Args:
        user_id: ID пользователя Telegram.
        
    Returns:
        bool: True, если пользователь - владелец, иначе False.
    """
    return user_id == Config.get_owner_id_int()


async def check_owner_access(message: Message) -> bool:
    """
    Проверяет доступ пользователя к боту.
    
    Отправляет предупреждение, если пользователь не является владельцем.
    
    Args:
        message: Сообщение от пользователя.
        
    Returns:
        bool: True, если доступ разрешён, иначе False.
    """
    if not is_owner(message.from_user.id):
        logger.warning(
            f"Попытка доступа от неавторизованного пользователя: {message.from_user.id}"
        )
        await message.answer(
            "❌ У вас нет доступа к этому боту.\n"
            "Бот предназначен только для использования владельцем."
        )
        return False
    return True


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    """
    Обработчик команды /start.
    
    Отправляет приветственное сообщение с инструкцией по использованию бота.
    """
    if not await check_owner_access(message):
        return
    
    await message.answer(
        "👋 Привет! Я бот для сохранения изображений.\n\n"
        "📸 <b>Как использовать:</b>\n"
        "• Отправь мне изображение или документ с изображением\n"
        "• Я сохраню его в облако и выдам порядковый номер\n"
        "• Чтобы получить изображение, отправь его номер\n\n"
        "📝 <b>Примеры:</b>\n"
        "• Отправь картинку → получишь номер (например, 42)\n"
        "• Отправь число 42 → получишь сохранённую картинку\n\n"
        "⚡️ Изображения сохраняются без сжатия в исходном качестве."
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    """
    Обработчик команды /help.
    
    Отправляет справку по использованию бота.
    """
    if not await check_owner_access(message):
        return
    
    await message.answer(
        "📖 <b>Справка по боту</b>\n\n"
        "<b>Команды:</b>\n"
        "/start - Запустить бота и показать приветствие\n"
        "/help - Показать эту справку\n"
        "/count - Показать количество сохранённых изображений\n"
        "/last - Показать номер последнего сохранённого изображения\n\n"
        "<b>Как сохранить изображение:</b>\n"
        "1. Отправь изображение как фото или как документ\n"
        "2. Бот сохранит его и выдаст порядковый номер\n\n"
        "<b>Как получить изображение:</b>\n"
        "1. Отправь боту порядковый номер изображения\n"
        "2. Бот найдёт и отправит тебе сохранённое изображение"
    )


@router.message(Command("count"))
async def cmd_count(message: Message) -> None:
    """
    Обработчик команды /count.
    
    Показывает общее количество сохранённых изображений.
    """
    if not await check_owner_access(message):
        return
    
    if db is None:
        await message.answer("❌ Ошибка: база данных не подключена")
        return
    
    count = await db.get_image_count()
    await message.answer(f"📊 Всего сохранено изображений: <b>{count}</b>")


@router.message(Command("last"))
async def cmd_last(message: Message) -> None:
    """
    Обработчик команды /last.
    
    Показывает номер последнего сохранённого изображения.
    """
    if not await check_owner_access(message):
        return
    
    if db is None:
        await message.answer("❌ Ошибка: база данных не подключена")
        return
    
    last_id = await db.get_last_image_id()
    
    if last_id is None:
        await message.answer("📭 Пока нет сохранённых изображений")
    else:
        await message.answer(f"🔢 Последнее изображение имеет номер: <b>{last_id}</b>")


@router.message(F.photo | F.document)
async def handle_media(message: Message) -> None:
    """
    Обработчик изображений и документов.
    
    Сохраняет полученное изображение в приватный канал и записывает
    информацию в базу данных.
    
    Логика:
    1. Проверяем, что пользователь - владелец
    2. Извлекаем файл (фото или документ)
    3. Отправляем файл в канал через send_document (без сжатия)
    4. Получаем message_id сообщения в канале
    5. Записываем связь в базу данных
    6. Отвечаем пользователю с порядковым номером
    """
    if not await check_owner_access(message):
        return
    
    if db is None:
        await message.answer("❌ Ошибка: база данных не подключена")
        return
    
    # Определяем, что именно пришло: фото или документ
    file_id = None
    file_type = None
    file_path = None

    # Если пришло как фото (сжатое Telegram)
    if message.photo:
        # Берём фото в наилучшем качестве (последнее в списке)
        file_id = message.photo[-1].file_id
        file_type = "photo"
        logger.info(f"Получено фото от пользователя {message.from_user.id}")

    # Если пришло как документ (без сжатия)
    elif message.document:
        # Проверяем, что это действительно изображение
        if message.document.mime_type and message.document.mime_type.startswith("image/"):
            file_id = message.document.file_id
            file_type = "document"
            logger.info(f"Получен документ (изображение) от пользователя {message.from_user.id}")
        else:
            await message.answer(
                "❌ Это не изображение.\n"
                "Пожалуйста, отправьте файл с изображением (jpg, png, gif и т.д.)"
            )
            return

    if not file_id:
        await message.answer("❌ Не удалось определить файл в сообщении")
        return

    # Отправляем изображение в канал как документ (без сжатия)
    # Используем send_document вместо send_photo для сохранения качества
    try:
        # Получаем информацию о файле
        file = await message.bot.get_file(file_id)
        file_path = file.file_path

        # Для документов (отправленных как файл) можно использовать file_id напрямую
        # Для фото нужно скачать и отправить как файл, чтобы сохранить качество
        if file_type == "document":
            # Документ можно отправить по file_id
            sent_message = await message.bot.send_document(
                chat_id=Config.CHANNEL_ID,
                document=file_id,
                caption=f"📷 Изображение от @{message.from_user.username or message.from_user.first_name}\n"
                        f"📅 {message.date.strftime('%Y-%m-%d %H:%M:%S')}",
            )
        else:
            # Фото: скачиваем и отправляем как файл для сохранения качества
            # Скачиваем файл в байты
            downloaded_file = await message.bot.download_file(file_path)
            file_bytes = downloaded_file.read()
            
            # Определяем расширение файла
            file_extension = file_path.split('.')[-1] if '.' in file_path else 'jpg'
            
            # Создаём файловый объект из байтов с помощью BufferedInputFile
            # Это специальный класс aiogram 3.x для отправки файлов из памяти
            file_input = BufferedInputFile(
                file_bytes,
                filename=f"image_{message.message_id}.{file_extension}"
            )
            
            sent_message = await message.bot.send_document(
                chat_id=Config.CHANNEL_ID,
                document=file_input,
                caption=f"📷 Изображение от @{message.from_user.username or message.from_user.first_name}\n"
                        f"📅 {message.date.strftime('%Y-%m-%d %H:%M:%S')}",
            )
        
        logger.info(
            f"Изображение отправлено в канал. Message ID: {sent_message.message_id}"
        )
        
    except TelegramForbiddenError:
        logger.error("Бот заблокирован в канале или канал недоступен")
        await message.answer(
            "❌ Ошибка: бот не имеет доступа к каналу.\n"
            "Убедитесь, что бот добавлен в канал как администратор."
        )
        return
    except TelegramBadRequest as e:
        logger.error(f"Ошибка при отправке в канал: {e}")
        await message.answer(
            f"❌ Ошибка при сохранении изображения: {e}\n"
            "Проверьте, что бот является администратором канала."
        )
        return
    except Exception as e:
        logger.exception(f"Неожиданная ошибка при отправке в канал: {e}")
        await message.answer(
            "❌ Произошла непредвиденная ошибка при сохранении изображения.\n"
            "Проверьте логи бота для подробностей."
        )
        return
    
    # Записываем информацию в базу данных
    try:
        image_number = await db.add_image(
            channel_message_id=sent_message.message_id,
            user_id=message.from_user.id
        )
        
        logger.info(f"Изображение сохранено в БД под номером {image_number}")
        
    except Exception as e:
        logger.exception(f"Ошибка при записи в базу данных: {e}")
        await message.answer(
            "⚠️ Изображение отправлено в канал, но произошла ошибка при записи в базу данных.\n"
            f"Техническая информация: {e}"
        )
        return
    
    # Отвечаем пользователю
    await message.answer(
        f"✅ Изображение сохранено!\n\n"
        f"🔢 Порядковый номер: <b>{image_number}</b>\n"
        f"📁 Тип файла: {file_type}\n\n"
        f"Отправь число <b>{image_number}</b>, чтобы получить это изображение обратно."
    )


@router.message(F.text)
async def handle_text(message: Message) -> None:
    """
    Обработчик текстовых сообщений.
    
    Если сообщение содержит число, ищет изображение по порядковому номеру
    и копирует его из канала пользователю.
    
    Логика:
    1. Проверяем, что пользователь - владелец
    2. Парсим текст как число
    3. Ищем запись в базе данных по номеру
    4. Копируем сообщение из канала пользователю через copy_message
    """
    if not await check_owner_access(message):
        return
    
    if db is None:
        await message.answer("❌ Ошибка: база данных не подключена")
        return
    
    text = message.text.strip()
    
    # Проверяем, что текст является числом
    if not text.isdigit():
        # Игнорируем нечисловые сообщения (можно добавить другую логику)
        return
    
    image_id = int(text)
    
    # Проверяем, что номер положительный
    if image_id <= 0:
        await message.answer(
            "❌ Номер изображения должен быть положительным числом.\n"
            "Введите номер, который выдал бот при сохранении."
        )
        return
    
    # Ищем изображение в базе данных
    try:
        record = await db.get_image_by_id(image_id, message.from_user.id)
        
    except Exception as e:
        logger.exception(f"Ошибка при поиске изображения в БД: {e}")
        await message.answer(
            "❌ Произошла ошибка при поиске изображения в базе данных."
        )
        return
    
    if record is None:
        # Изображение не найдено или принадлежит другому пользователю
        last_id = await db.get_last_image_id()
        
        if last_id is None:
            await message.answer(
                "📭 У вас пока нет сохранённых изображений.\n"
                "Отправьте изображение, чтобы сохранить его."
            )
        else:
            await message.answer(
                f"❌ Изображение с номером <b>{image_id}</b> не найдено.\n\n"
                f"📊 Всего изображений: {last_id}\n"
                f"💡 Попробуйте ввести число от 1 до {last_id}"
            )
        return
    
    # Извлекаем channel_message_id из записи
    channel_message_id = record[1]
    
    # Копируем сообщение из канала пользователю
    # copy_message сохраняет всё содержимое сообщения без изменений
    try:
        await message.bot.copy_message(
            chat_id=message.from_user.id,
            from_chat_id=Config.CHANNEL_ID,
            message_id=channel_message_id,
        )
        
        logger.info(
            f"Изображение #{image_id} скопировано пользователю {message.from_user.id}"
        )
        
    except TelegramForbiddenError:
        logger.error(f"Пользователь {message.from_user.id} заблокировал бота")
        await message.answer(
            "❌ Ошибка: вы заблокировали бота.\n"
            "Разблокируйте бота, чтобы получать изображения."
        )
        return
    except TelegramBadRequest as e:
        logger.error(f"Ошибка при копировании сообщения: {e}")
        await message.answer(
            f"❌ Ошибка при получении изображения: {e}\n"
            "Возможно, сообщение было удалено из канала."
        )
        return
    except Exception as e:
        logger.exception(f"Неожиданная ошибка при копировании сообщения: {e}")
        await message.answer(
            "❌ Произошла непредвиденная ошибка при копировании изображения."
        )
        return


async def on_startup(bot: Bot) -> None:
    """
    Выполняется при запуске бота.
    
    Проверяет конфигурацию и инициализирует базу данных.
    """
    logger.info("Бот запускается...")
    
    # Проверяем конфигурацию
    try:
        Config.validate()
        logger.info("Конфигурация проверена успешно")
    except ValueError as e:
        logger.error(f"Ошибка конфигурации: {e}")
        raise
    
    # Инициализируем базу данных
    global db
    db = ImageDatabase(Config.DATABASE_PATH)
    await db.connect()
    logger.info(f"База данных подключена: {Config.DATABASE_PATH}")
    
    # Получаем информацию о боте для логирования
    me = await bot.get_me()
    logger.info(f"Бот запущен: @{me.username} (ID: {me.id})")
    
    logger.info(f"Владелец бота: ID {Config.OWNER_ID}")
    logger.info(f"Канал для хранения: {Config.CHANNEL_ID}")


async def on_shutdown(bot: Bot) -> None:
    """
    Выполняется при остановке бота.
    
    Закрывает подключение к базе данных.
    """
    logger.info("Бот останавливается...")
    
    # Закрываем подключение к базе данных
    if db:
        await db.close()
        logger.info("База данных отключена")
    
    logger.info("Бот остановлен")


async def main() -> None:
    """
    Точка входа для запуска бота.
    
    Создаёт диспетчер, регистрирует роутеры и запускает polling.
    """
    # Проверяем наличие токена
    if not Config.BOT_TOKEN:
        logger.error("BOT_TOKEN не найден в переменных окружения")
        raise ValueError("BOT_TOKEN не настроен")
    
    # Создаём бота и диспетчер
    bot = Bot(token=Config.BOT_TOKEN)
    dp = Dispatcher()
    
    # Регистрируем роутер с обработчиками
    dp.include_router(router)
    
    # Регистрируем хуки запуска и остановки
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)
    
    # Запускаем polling (опрос сервера Telegram)
    # delete_webhook=True гарантирует, что webhook не установлен
    logger.info("Запуск polling...")
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    # Запускаем бота
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Бот остановлен пользователем (Ctrl+C)")
    except Exception as e:
        logger.exception(f"Критическая ошибка: {e}")
        raise
