code = open('C:/diversifica/bot.py','r',encoding='utf-8').read()
code = code.replace("mt5.symbol_info(simbolo).filling_mode", "info.filling_mode if info else 1")
open('C:/diversifica/bot.py','w',encoding='utf-8').write(code)
print('OK')
