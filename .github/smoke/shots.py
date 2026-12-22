import faulthandler;faulthandler.enable()
import traceback,sys as _s
_s.excepthook=lambda *a:(print(''.join(traceback.format_exception(*a)),flush=True))
import sys,os,shutil,time
from pathlib import Path
sys.path.insert(0,'.')
os.makedirs('/tmp/pf/lib',exist_ok=True)
from PySide6.QtWidgets import QApplication
from perfora import theme
from perfora.workers import DATA_DIR,PACKAGE_DIR
app=QApplication([]);app.setStyle('Fusion')
theme.load_fonts(PACKAGE_DIR/'assets/fonts');app.setStyleSheet(theme.with_images(theme.stylesheet(),DATA_DIR/'ui'))
from perfora.ui.main_window import MainWindow
from perfora.core.jobs import Job
out=sys.argv[1];os.makedirs(out,exist_ok=True)
print('window',flush=True);w=MainWindow();w.settings['folder']='/tmp/pf/lib';w.resize(1080,720);w.show()
def shot(n):
  print(n,flush=True)
  for _ in range(6): app.processEvents();time.sleep(.03)
  w.grab().save(f'{out}/{n}.png')
shot('1-empty')
w.downloads.url.setText('https://rezka.ag/series/drama/1-x.html');w.downloads.on_url(w.downloads.url.text());w.downloads.voice.addItems(['56 — LostFilm']);shot('2-link')
w.downloads.url.clear();w.downloads.on_url('')
def J(t,src,b,st,pc,done=0,total=0,files=None,kind='series'):
  j=Job(t,['x',t],src,b,kind=kind,folder='/tmp');j.state=st;j.percent=pc;j.done=done;j.total=total;j.files=files or {};w.jobs.jobs.append(j);return j
J('Ходячий замок, сезон 2','Rezka',True,'running',54,6,12,{'S02E07':dict(percent=62,detail='8.4 МБ/с, осталось 1:20',state='active',speed=8.8e6)})
J('Дорога на север','YouTube',False,'running',38,0,0,{'file':dict(percent=38,detail='5.1 МБ/с',state='active',speed=5.3e6)},'video')
J('Північ і Південь','Rutube',False,'paused',20,kind='video')
J('Тихая улица, сезон 1','Rezka',True,'done',100,8,8)
w.jobs.pending.append(Job('Маяк, сезон 3',['y'],'Rezka',True))
w.downloads.rebuild();w.update_badges();shot('3-jobs');b=w.downloads.scroll.verticalScrollBar();b.setValue(b.maximum());shot('3b-jobs')
os.makedirs('/tmp/pf/lib/Маяк',exist_ok=True)
for i in range(4): open(f'/tmp/pf/lib/Маяк/S01E0{i+1}.mkv','wb').write(b'0'*999)
for n in('Дорога на север','Тихая улица','Полночь','Ходячий замок'): open(f'/tmp/pf/lib/{n}.mp4','wb').write(b'0'*999)
w.settings['subscriptions']=[dict(id='1',title='Маяк, сезон 3',source='rezka',source_title='Rezka',url='u',last_check=time.time()-9000,enabled=True)]
w.history.items[:]=[dict(url='https://a',title='Ходячий замок, сезон 2',source='Rezka',season=2,kind='series',voice='56 — LostFilm',quality='1080',state='done',done_at=time.time()-4000),dict(url='https://b',title='Дорога на север',source='YouTube',kind='video',quality='720',state='error',done_at=time.time()-90000)]
for i in range(1,8):
  w.go(i);time.sleep(.3);
  if i==1: w.stack.widget(1).on_line('{"title":"Маяк","meta":"2021, драма","kind":"series","url":"x"}');w.stack.widget(1).on_line('{"title":"Маяк: трейлер","meta":"2:14","kind":"video","url":"x"}')
  if i==5: c=w.stack.widget(5);c.add(['/tmp/pf/lib/Полночь.mp4']);c.progress.show();c.show_progress(.4)
  shot(f'{i+3}-page')
os._exit(0)
