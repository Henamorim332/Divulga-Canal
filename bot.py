import logging
import os

from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters

import database as db
from handlers import cmd_status, cmd_pausar, cmd_retomar, cmd_enviar, cmd_fila, cmd_remover, cmd_limpar, on_channel_post
from scheduler import setup_scheduler

logging.basicConfig(
    format='%(asctime)s — %(levelname)s — %(name)s — %(message)s',
    level=logging.INFO,
)
# Silencia libs externas — só erros aparecem
logging.getLogger('httpx').setLevel(logging.WARNING)
logging.getLogger('apscheduler').setLevel(logging.WARNING)
logging.getLogger('telegram').setLevel(logging.WARNING)

logger = logging.getLogger(__name__)


def main() -> None:
    token              = os.environ['BOT_TOKEN']
    source_channel_id  = int(os.environ['SOURCE_CHANNEL_ID'])
    target_channel_id  = int(os.environ['TARGET_CHANNEL_ID'])
    admin_id           = int(os.environ['ADMIN_ID'])

    db.init_db()

    scheduler = setup_scheduler(
        bot=None,  # será atualizado após build
        source_channel_id=source_channel_id,
        target_channel_id=target_channel_id,
        admin_id=admin_id,
    )

    async def post_init(application: Application) -> None:
        # Atualiza referência do bot no scheduler após build
        for job in scheduler.get_jobs():
            job.args = (
                application.bot,
                source_channel_id,
                target_channel_id,
                admin_id,
            )
        scheduler.start()
        logger.info('[Bot] Scheduler iniciado')

    async def post_shutdown(application: Application) -> None:
        if scheduler.running:
            scheduler.shutdown(wait=False)
        logger.info('[Bot] Encerrado')

    app = (
        Application.builder()
        .token(token)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )

    # Compartilha configuração com handlers
    app.bot_data['SOURCE_CHANNEL_ID'] = source_channel_id
    app.bot_data['TARGET_CHANNEL_ID'] = target_channel_id
    app.bot_data['ADMIN_ID'] = admin_id

    # Comandos admin (chat privado)
    app.add_handler(CommandHandler('status',  cmd_status))
    app.add_handler(CommandHandler('pausar',  cmd_pausar))
    app.add_handler(CommandHandler('retomar', cmd_retomar))
    app.add_handler(CommandHandler('enviar',  cmd_enviar))
    app.add_handler(CommandHandler('fila',    cmd_fila))
    app.add_handler(CommandHandler('remover', cmd_remover))
    app.add_handler(CommandHandler('limpar',  cmd_limpar))

    # Novas postagens no canal repositório
    app.add_handler(MessageHandler(
        filters.UpdateType.CHANNEL_POST & filters.Chat(source_channel_id),
        on_channel_post,
    ))

    logger.info(
        f'[Bot] Iniciando — source={source_channel_id}, '
        f'target={target_channel_id}, admin={admin_id}'
    )
    app.run_polling(
        drop_pending_updates=True,
        allowed_updates=Update.ALL_TYPES,
    )


if __name__ == '__main__':
    main()
