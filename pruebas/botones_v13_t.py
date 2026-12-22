"""Telegram de prueba. La recepción de un botón no implica que Owen lo autorice."""
from owen.core import mobile, telegram_bot

now = [500]
s = mobile.Session(lambda: now[0])
s.candidate = 17
assert s.approve(remote=True)
payload = "ow:ok:"+"a"*24


def click(n, uid=17, chat=17, kind="private", bot_id=300, data=payload):
    msg = {"chat": {"id": chat, "type": kind}, "date": now[0],
           "from": {"is_bot": True, "id": bot_id}}
    return {"update_id": n, "callback_query": {"message": msg, "from": {"id": uid, "is_bot": False},
                                               "data": data, "id": str(n)}}


for i, bad in enumerate((dict(uid=7), dict(chat=7), dict(kind="group"), dict(data="texto"),
                         dict(data=payload+"x"), dict(data="ow:ok:1"))):
    assert not s.receive(click(i, **bad))
assert s.receive(click(10)) == "button" and not s.receive(click(10))
calls = []


def receive(token, method, body):
    calls.append((method, body))
    if method == "getMe":
        return {"is_bot": True, "id": 300, "username": "OwenBot"}
    if method == "getWebhookInfo":
        return {}
    if method == "getUpdates":
        assert "callback_query" in body["allowed_updates"]
        if body["offset"]:
            raise telegram_bot.BotError("conflict")
        return [click(20, bot_id=4), click(21), click(22)]
    if method == "answerCallbackQuery" and body["callback_query_id"] == "22":
        raise telegram_bot.BotError("network")
    return True


poll = telegram_bot.Poller("ejemplo", receive)
poll.thread.join(5)
assert not poll.thread.is_alive()
assert poll.events.get_nowait()[0] == "ready"
assert poll.events.get_nowait() == ("message", click(21))
assert poll.events.get_nowait()[0] == "error"
assert len([c for c in calls if c[0] == "answerCallbackQuery"]) == 3
keys = [[{"text": "Aceptar", "callback_data": payload}]]
assert poll.send(17, "Revisa", keys)
assert poll.replies.get_nowait()["reply_markup"]["inline_keyboard"] == keys
print("OK 1 BAD 0")
