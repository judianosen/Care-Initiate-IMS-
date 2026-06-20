from pathlib import Path
p = Path('main.py')
t = p.read_text(encoding='utf-8')
print('count1', t.count('templates.TemplateResponse("'))
print('count2', t.count("templates.TemplateResponse('\""))
t = t.replace('templates.TemplateResponse("', 'templates.TemplateResponse(request, "')
t = t.replace("templates.TemplateResponse('", "templates.TemplateResponse(request, '")
p.write_text(t, encoding='utf-8')
print('done')
