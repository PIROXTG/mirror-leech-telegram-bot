from asyncio import sleep
from .. import LOGGER, intervals, task_dict, task_dict_lock
from ..core.config_manager import Config
from ..core.telegram_manager import TgClient
from ..helper.ext_utils.db_handler import database
from ..helper.telegram_helper.bot_commands import BotCommands
from ..helper.telegram_helper.filters import CustomFilters
from .clone import clone_node
from .gallery_dl import gallery_dl, gallery_dl_leech
from .mirror_leech import (
    jd_leech,
    jd_mirror,
    leech,
    mirror,
    nzb_leech,
    nzb_mirror,
    qb_leech,
    qb_mirror,
)
from .ytdlp import ytdl, ytdl_leech

MAX_ATTEMPTS = 3
START_DELAY = 3
SETTLE_DELAY = 60
CHECK_INTERVAL = 15


def _handlers():
    pairs = [
        (BotCommands.MirrorCommand, mirror),
        (BotCommands.LeechCommand, leech),
        (BotCommands.QbMirrorCommand, qb_mirror),
        (BotCommands.QbLeechCommand, qb_leech),
        (BotCommands.JdMirrorCommand, jd_mirror),
        (BotCommands.JdLeechCommand, jd_leech),
        (BotCommands.NzbMirrorCommand, nzb_mirror),
        (BotCommands.NzbLeechCommand, nzb_leech),
        (BotCommands.YtdlCommand, ytdl),
        (BotCommands.YtdlLeechCommand, ytdl_leech),
        (BotCommands.GallerydlCommand, gallery_dl),
        (BotCommands.GallerydlLeechCommand, gallery_dl_leech),
        (BotCommands.CloneCommand, clone_node),
    ]
    table = {}
    for names, func in pairs:
        for name in [names] if isinstance(names, str) else names:
            table[name] = func
    return table


async def _replay(task, table):
    cid, mid = task["cid"], task["mid"]
    try:
        if task.get("attempts", 0) >= MAX_ATTEMPTS:
            await database.rm_resume_task(cid, mid)
            return False
        message = await TgClient.bot.get_messages(cid, mid)
        text = None if message.empty else message.text
        func = table.get(text.split()[0][1:].split("@")[0]) if text else None
        if func is None:
            await database.rm_resume_task(cid, mid)
            return False
        if task["uid"] > 0:
            message.from_user = await TgClient.bot.get_users(task["uid"])
        if not await CustomFilters.authorized(TgClient.bot, message):
            await database.rm_resume_task(cid, mid)
            return False
        await database.add_resume_attempt(cid, mid)
        await func(TgClient.bot, message)
        return True
    except Exception as e:
        LOGGER.error(f"Resume failed for {cid}:{mid}: {e}")
        return False


async def _wait_for_slots(active, limit):
    await sleep(SETTLE_DELAY)
    while not intervals["stopAll"]:
        saved = {(t["cid"], t["mid"]) for t in await database.get_resume_tasks()}
        async with task_dict_lock:
            active = [
                (cid, mid)
                for cid, mid in active
                if (cid, mid) in saved and mid in task_dict
            ]
        if len(active) <= limit:
            break
        await sleep(CHECK_INTERVAL)
    return active


async def resume_tasks():
    if not Config.AUTO_RESUME_TASKS:
        return
    table = _handlers()
    pending = await database.get_resume_tasks()
    size = max(int(Config.RESUME_BATCH_SIZE), 1)
    after = min(max(int(Config.RESUME_NEXT_BATCH_AFTER), 1), size)
    limit = size - after
    active = []
    for start in range(0, len(pending), size):
        for task in pending[start : start + size]:
            if intervals["stopAll"]:
                return
            if await _replay(task, table):
                active.append((task["cid"], task["mid"]))
                await sleep(START_DELAY)
        done = min(start + size, len(pending))
        LOGGER.info(f"Resume progress: {done}/{len(pending)} tasks processed")
        if done < len(pending):
            active = await _wait_for_slots(active, limit)