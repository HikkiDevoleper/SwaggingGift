import traceback
import asyncio
import aiohttp
import json
import logging
from pathlib import Path
from render_sdk import Workflows
from backend.config import TG_API_BASE
from backend.db import Database
from backend.config import DB_PATH

log = logging.getLogger("workflows")
wf_app = Workflows()
db = Database(str(DB_PATH))

async def _send_tg(method: str, payload: dict) -> dict:
    async with aiohttp.ClientSession() as s:
        async with s.post(f"{TG_API_BASE}/{method}", json=payload) as r:
            return await r.json()

@wf_app.task()
def broadcast(text: str) -> dict:
    async def _run():
        ids = await db.all_user_ids()
        ok = fail = 0
        for uid in ids:
            result = await _send_tg("sendMessage", {"chat_id": uid, "text": f"📢 <b>Swagging Gift:</b>\n\n{text}", "parse_mode": "HTML"})
            if result.get("ok"): ok += 1
            else: fail += 1
            await asyncio.sleep(0.05)
        log.info(f"[broadcast] ok={ok} fail={fail}")
        return {"sent": ok, "failed": fail, "total": len(ids)}
    return asyncio.run(_run())


@wf_app.task()
def populate_gift_ids() -> dict:
    GIFT_IDS_PATH = Path(__file__).parent / "gift_ids.json"
    async def _run():
        res = await _send_tg("getAvailableGifts", {})
        if not res.get("ok"): return {"ok": False}
        gifts = res.get("result", {}).get("gifts", [])
        mapping = {}
        for g in gifts:
            em = g.get("sticker", {}).get("emoji", "")
            gid = g.get("id", "")
            if em and gid: mapping[em] = gid
        GIFT_IDS_PATH.write_text(json.dumps(mapping, ensure_ascii=False, indent=2))
        return {"ok": True, "count": len(mapping), "mapping": mapping}
    return asyncio.run(_run())


@wf_app.task()
def refund_payment(user_id: int, charge_id: str) -> dict:
    async def _run():
        res = await _send_tg("refundStarPayment", {"user_id": user_id, "telegram_payment_charge_id": charge_id})
        if not res.get("ok"): return {"ok": False, "error": res.get("description")}
        await db.mark_refunded(charge_id)
        return {"ok": True, "user_id": user_id, "charge_id": charge_id}
    return asyncio.run(_run())


@wf_app.task()
def send_gift(user_id: int, gift_id: str, text: str = "") -> dict:
    async def _run():
        payload = {"user_id": user_id, "gift_id": gift_id}
        if text: payload["text"] = text[:255]
        res = await _send_tg("sendGift", payload)
        return {"ok": res.get("ok", False), "description": res.get("description", "")}
    return asyncio.run(_run())

def start_worker():
    wf_app.start()
