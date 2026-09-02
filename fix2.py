content = open("C:/diversifica/bot.py", encoding="utf-8").read()
content = content.replace("mt5.ORDER_FILLING_IOC", "mt5.ORDER_FILLING_RETURN")
open("C:/diversifica/bot.py", "w", encoding="utf-8").write(content)
print("OK")
