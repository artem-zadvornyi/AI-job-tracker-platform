"""Telegram bot handlers for account linking and alert controls."""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message

from app.core.config import settings
from app.db import SessionLocal
from app.services import telegram_alert_action_service, telegram_service

logger = logging.getLogger(__name__)

_bot_task: asyncio.Task | None = None


def _help_text() -> str:
    bot_username = settings.TELEGRAM_BOT_USERNAME.strip()
    handle = f"@{bot_username}" if bot_username else "this bot"
    return (
        f"AI Job Tracker alerts via {handle}\n\n"
        "Commands:\n"
        "/start <code> — link your account using the code from the web app\n"
        "/status — show your connection status\n"
        "/stop — pause Telegram job notifications\n"
        "/help — show this message"
    )


def register_handlers(dp: Dispatcher) -> None:
    @dp.message(Command("help"))
    async def help_command(message: Message) -> None:
        await message.answer(_help_text())

    @dp.message(Command("start"))
    async def start_command(message: Message, command: CommandObject) -> None:
        if message.from_user is None or message.chat is None:
            return

        code = (command.args or "").strip()
        if not code:
            await message.answer(
                "Send /start followed by your verification code from the AI Job Tracker alerts page.\n\n"
                + _help_text()
            )
            return

        db = SessionLocal()
        try:
            connection = telegram_service.verify_telegram_code(
                db,
                code=code,
                chat_id=str(message.chat.id),
                username=message.from_user.username,
            )
        finally:
            db.close()

        if connection is None:
            await message.answer(
                "That verification code is invalid or expired. "
                "Generate a new code in the AI Job Tracker alerts page."
            )
            return

        await message.answer(
            "✅ Your Telegram account is linked.\n"
            "You will receive job alerts for your active saved searches.\n\n"
            "Use /stop to pause notifications or /status to check your link."
        )

    @dp.message(Command("status"))
    async def status_command(message: Message) -> None:
        if message.chat is None:
            return

        db = SessionLocal()
        try:
            connection = telegram_service.get_connection_by_chat_id(db, str(message.chat.id))
        finally:
            db.close()

        if connection is None or not connection.is_verified:
            await message.answer(
                "Not linked yet. Open AI Job Tracker → Alerts → Connect Telegram, "
                "then send /start <code> here."
            )
            return

        state = "enabled" if connection.notifications_enabled else "paused"
        username = f"@{connection.telegram_username}" if connection.telegram_username else "connected"
        await message.answer(
            f"Status: {state}\n"
            f"Account: {username}\n"
            "Use /stop to pause notifications."
        )

    @dp.message(Command("stop"))
    async def stop_command(message: Message) -> None:
        if message.chat is None:
            return

        db = SessionLocal()
        try:
            updated = telegram_service.disable_notifications(db, str(message.chat.id))
        finally:
            db.close()

        if not updated:
            await message.answer("No linked account found for this chat.")
            return

        await message.answer(
            "🔕 Telegram job notifications paused.\n"
            "Re-enable them from the AI Job Tracker alerts page."
        )

    @dp.callback_query(F.data.startswith("tg_save:"))
    async def save_job_callback(callback: CallbackQuery) -> None:
        if callback.message is None or callback.from_user is None:
            return

        raw_id = (callback.data or "").split(":", 1)[-1]
        try:
            action_id = int(raw_id)
        except ValueError:
            await callback.answer("Invalid action.", show_alert=True)
            return

        db = SessionLocal()
        try:
            message_text = telegram_alert_action_service.handle_save_action(
                db,
                action_id=action_id,
                chat_id=str(callback.message.chat.id),
            )
        finally:
            db.close()

        await callback.answer(message_text[:200], show_alert=len(message_text) > 64)
        if callback.message.text:
            await callback.message.edit_reply_markup(reply_markup=None)

    @dp.callback_query(F.data.startswith("tg_dismiss:"))
    async def dismiss_job_callback(callback: CallbackQuery) -> None:
        if callback.message is None or callback.from_user is None:
            return

        raw_id = (callback.data or "").split(":", 1)[-1]
        try:
            action_id = int(raw_id)
        except ValueError:
            await callback.answer("Invalid action.", show_alert=True)
            return

        db = SessionLocal()
        try:
            message_text = telegram_alert_action_service.handle_dismiss_action(
                db,
                action_id=action_id,
                chat_id=str(callback.message.chat.id),
            )
        finally:
            db.close()

        await callback.answer(message_text[:200], show_alert=len(message_text) > 64)
        if callback.message.text:
            await callback.message.edit_reply_markup(reply_markup=None)

    @dp.message(F.text)
    async def fallback_message(message: Message) -> None:
        await message.answer("Use /help to see available commands.")


async def _run_polling() -> None:
    token = settings.TELEGRAM_BOT_TOKEN.strip()
    if not token:
        logger.info("Telegram bot token missing; bot polling not started")
        return

    bot = Bot(token=token)
    dp = Dispatcher()
    register_handlers(dp)
    logger.info("Starting Telegram bot polling")
    await dp.start_polling(bot)


def start_bot_polling() -> asyncio.Task | None:
    global _bot_task
    if not settings.TELEGRAM_BOT_TOKEN.strip():
        return None
    _bot_task = asyncio.create_task(_run_polling())
    return _bot_task


async def stop_bot_polling(task: asyncio.Task | None) -> None:
    global _bot_task
    if task is None:
        return
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    _bot_task = None
