import logging
import pytz
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from telegram import Bot
import database as db

logger = logging.getLogger(__name__)

TZ = pytz.timezone('America/Sao_Paulo')

SCHEDULES = [
    (6, 0),
    (10, 0),
    (12, 0),
    (15, 0),
    (18, 0),
    (21, 0),
    (23, 0),
    (0, 30),
]


async def post_next_message(
    bot: Bot,
    source_channel_id: int,
    target_channel_id: int,
    admin_id: int,
) -> None:
    state = db.get_state()

    if state['paused']:
        logger.info('[Scheduler] Envio ignorado: bot pausado')
        return

    messages = db.get_active_messages()
    if not messages:
        logger.warning('[Scheduler] Fila vazia — nenhum post para encaminhar')
        return

    index = state['current_index'] % len(messages)
    total = len(messages)

    # Tenta encaminhar, avançando se a mensagem tiver sido deletada
    for attempt in range(total):
        current_index = (index + attempt) % total
        msg = messages[current_index]
        message_id = msg['message_id']

        try:
            all_ids_raw = msg.get('all_message_ids') or str(message_id)
            all_ids = [int(i) for i in all_ids_raw.split(',') if i.strip()]

            if len(all_ids) > 1:
                await bot.forward_messages(
                    chat_id=target_channel_id,
                    from_chat_id=source_channel_id,
                    message_ids=all_ids,
                )
                logger.info(
                    f'[Scheduler] Álbum encaminhado: {len(all_ids)} mídias '
                    f'(posição #{current_index + 1} de {total})'
                )
            else:
                await bot.forward_message(
                    chat_id=target_channel_id,
                    from_chat_id=source_channel_id,
                    message_id=message_id,
                )
                logger.info(
                    f'[Scheduler] Encaminhado: message_id={message_id} '
                    f'(posição #{current_index + 1} de {total})'
                )

            next_index = (current_index + 1) % total
            db.set_index(next_index)

            # Notifica o admin ao completar a fila circular
            if current_index == total - 1:
                logger.info('[Scheduler] Fila concluída — reiniciando do post #1')
                try:
                    await bot.send_message(
                        chat_id=admin_id,
                        text='🔄 Fila reiniciada! Voltando ao post #1.',
                    )
                except Exception as e:
                    logger.error(f'[Scheduler] Erro ao notificar admin: {e}')
            return

        except Exception as e:
            logger.warning(
                f'[Scheduler] Falha ao encaminhar message_id={message_id}: {e}'
            )
            db.mark_inactive(message_id)
            # Atualiza lista após invalidar mensagem
            messages = db.get_active_messages()
            if not messages:
                logger.warning('[Scheduler] Fila esvaziou durante o ciclo')
                db.set_index(0)
                return
            total = len(messages)

    logger.error('[Scheduler] Nenhuma mensagem válida encontrada após todas as tentativas')


def setup_scheduler(
    bot: Bot,
    source_channel_id: int,
    target_channel_id: int,
    admin_id: int,
) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=TZ)

    for hour, minute in SCHEDULES:
        scheduler.add_job(
            post_next_message,
            trigger=CronTrigger(hour=hour, minute=minute, timezone=TZ),
            args=[bot, source_channel_id, target_channel_id, admin_id],
            id=f'post_{hour:02d}{minute:02d}',
            name=f'Envio {hour:02d}:{minute:02d}',
            replace_existing=True,
            misfire_grace_time=120,
        )

    horarios = ', '.join(f'{h:02d}:{m:02d}' for h, m in SCHEDULES)
    logger.info(f'[Scheduler] Configurado — horários: {horarios}')
    return scheduler
