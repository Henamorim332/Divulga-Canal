import logging
from datetime import datetime

import pytz
from telegram import Update
from telegram.ext import ContextTypes

import database as db
from scheduler import post_next_message

logger = logging.getLogger(__name__)

TZ = pytz.timezone('America/Sao_Paulo')

SCHEDULES = [
    (6, 0), (10, 0), (12, 0), (15, 0),
    (18, 0), (21, 0), (23, 0), (0, 30),
]


def _is_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    admin_id = int(context.bot_data['ADMIN_ID'])
    return update.effective_user is not None and update.effective_user.id == admin_id


def _next_schedule() -> str:
    now = datetime.now(TZ)
    for h, m in SCHEDULES:
        candidate = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if candidate > now:
            return candidate.strftime('%H:%M')
    return '06:00 (amanhã)'


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update, context):
        return

    state = db.get_state()
    total = db.total_active()
    paused = bool(state['paused'])
    index = state['current_index']
    post_num = (index % total) + 1 if total > 0 else 0

    estado = '⏸ Pausado' if paused else '▶️ Ativo'
    proximo = _next_schedule() if not paused else '— (pausado)'

    text = (
        f'📊 *Status do Bot*\n\n'
        f'Estado: {estado}\n'
        f'Posts na fila: *{total}*\n'
        f'Post atual: *#{post_num}* de {total}\n'
        f'Próximo envio: *{proximo}*'
    )
    await update.message.reply_text(text, parse_mode='Markdown')
    logger.info(f'[CMD] /status consultado pelo admin — total={total}, index={index}, paused={paused}')


async def cmd_pausar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update, context):
        return

    db.set_paused(True)
    logger.info('[CMD] Bot pausado pelo admin')
    await update.message.reply_text('⏸ Bot pausado. Use /retomar para continuar.')


async def cmd_retomar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update, context):
        return

    db.set_paused(False)
    logger.info('[CMD] Bot retomado pelo admin')
    await update.message.reply_text('▶️ Bot retomado!')


async def cmd_enviar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update, context):
        return

    total = db.total_active()
    if total == 0:
        await update.message.reply_text('❌ Fila vazia — adicione posts no canal repositório primeiro.')
        return

    await update.message.reply_text('📤 Enviando próximo post...')
    logger.info('[CMD] /enviar acionado pelo admin')

    source_channel_id = int(context.bot_data['SOURCE_CHANNEL_ID'])
    target_channel_id = int(context.bot_data['TARGET_CHANNEL_ID'])
    admin_id          = int(context.bot_data['ADMIN_ID'])

    await post_next_message(context.bot, source_channel_id, target_channel_id, admin_id)


async def cmd_limpar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update, context):
        return
    total = db.clear_queue()
    logger.info(f'[CMD] Fila limpa pelo admin — {total} itens removidos')
    await update.message.reply_text(f'🗑 Fila limpa! {total} item(s) removido(s).')


async def cmd_fila(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update, context):
        return

    items = db.get_queue_list()
    if not items:
        await update.message.reply_text('📭 Fila vazia.')
        return

    state = db.get_state()
    ativos = [i for i in items if i['active']]
    idx = state['current_index'] % len(ativos) if ativos else 0

    linhas = []
    pos_ativa = 0
    for item in items:
        status = '✅' if item['active'] else '❌'
        atual = ' ◀ próximo' if (item['active'] and pos_ativa == idx) else ''
        linhas.append(
            f"{status} #{item['position']} — {item['message_type']} "
            f"(id: {item['message_id']}){atual}"
        )
        if item['active']:
            pos_ativa += 1

    text = '📋 *Fila completa:*\n\n' + '\n'.join(linhas)
    text += f"\n\nAtivos: {len(ativos)} | Total: {len(items)}"
    await update.message.reply_text(text, parse_mode='Markdown')


async def cmd_remover(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update, context):
        return

    args = context.args
    if not args or not args[0].isdigit():
        await update.message.reply_text(
            '❌ Uso: /remover <posição>\nVeja as posições com /fila'
        )
        return

    position = int(args[0])
    removed = db.remove_by_position(position)
    if removed:
        logger.info(f'[CMD] Posição #{position} removida da fila pelo admin')
        await update.message.reply_text(f'🗑 Posição #{position} removida da fila.')
    else:
        await update.message.reply_text(f'❌ Posição #{position} não encontrada.')


async def on_channel_post(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Registra nova mensagem do canal repositório na fila."""
    msg = update.effective_message
    if msg is None:
        return

    # Detecta o tipo de conteúdo
    if msg.video:
        msg_type = 'video'
    elif msg.photo:
        msg_type = 'foto'
    elif msg.text:
        msg_type = 'texto'
    elif msg.sticker:
        msg_type = 'figurinha'
    elif msg.animation:
        msg_type = 'gif'
    elif msg.document:
        msg_type = 'documento'
    elif msg.audio:
        msg_type = 'audio'
    elif msg.voice:
        msg_type = 'voice'
    elif msg.video_note:
        msg_type = 'video_note'
    else:
        logger.info(f'[Fila] Mensagem ignorada (tipo desconhecido): message_id={msg.message_id}')
        return

    # Adiciona legenda ao tipo se tiver caption
    if msg.caption and msg_type != 'texto':
        msg_type += '+legenda'

    media_group_id = msg.media_group_id

    if media_group_id:
        if db.media_group_exists(media_group_id):
            # Álbum já registrado — acumula o ID desta mídia extra
            db.append_album_message(media_group_id, msg.message_id)
            logger.info(
                f'[Fila] Álbum {media_group_id}: acumulado message_id={msg.message_id} ({msg_type})'
            )
            return
        # Primeira mídia do álbum
        msg_type = 'album'

    position = db.add_message(msg.message_id, msg_type, media_group_id)
    if position:
        logger.info(
            f'[Fila] Adicionado: message_id={msg.message_id}, tipo={msg_type}, position={position}'
        )
    else:
        logger.info(f'[Fila] message_id={msg.message_id} já estava na fila (ignorado)')
