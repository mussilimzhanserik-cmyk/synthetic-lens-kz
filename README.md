# Synthetic Lens — дипломдық зерттеу прототипі

**Диплом тақырыбы:** «Генеративті модельдер арқылы жасалған синтетикалық суреттерді анықтау әдістерін зерттеу»

## Архитектура

- Сервер және API: **Django 5.2 LTS** (`detector/views.py`).
- Дерекқор: `DATABASE_URL` берілсе Neon PostgreSQL, жергіліктіде `data/detector.sqlite`.
- Суретті талдау: Detectra ONNX нейрондық моделі немесе эвристика браузерде JavaScript арқылы орындалады (`public/app.js`). Серверге сурет жіберілмейді; Django-ға тек талдау нәтижесі жіберіледі.
- `detector/migrations/0002_copy_legacy_node_records.py` бұрынғы Node нұсқасындағы `analyses` және `activity_logs` жазбаларын Django кестелеріне көшіреді.

## Жергілікті іске қосу

Python 3.13 орнатып, жоба қалтасында:

```powershell
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Браузерде `http://127.0.0.1:8000` ашыңыз. Әдепкіде жергілікті SQLite қолданылады.

## Render-ге жариялау

`render.yaml` Python сервисін, Django/Gunicorn іске қосылуын және health check-ті баптайды. Render Environment ішіндегі `DATABASE_URL` мәні Neon PostgreSQL қосылым жолы болуы керек, ал `DATABASE_REGION` аймақты сипаттайды. Құпия мәндерді репозиторийге қоспаңыз.

Deploy кезінде `python manage.py migrate` жаңа Django кестелерін жасайды және бұрынғы деректерді көшіреді. Render-дің бұрыннан бар Node сервисіне runtime ауысуы қолжетімсіз болса, Render-де Python үшін жаңа web service/Blueprint жасап, сол `DATABASE_URL` және `DATABASE_REGION` мәндерін қосыңыз. Ескі Node сервисін көшірілген сайт тексерілгенше өшірмеңіз.

Detectra моделінің файлы браузерге Hugging Face-тен (шамамен 44 МБ) жүктеледі. Интернет қажет; сурет серверге берілмейді. Render/Neon тегін жоспарының шектеулері болуы мүмкін.

## Нұсқалардың сақтық көшірмесі

- `backup-node-detectra/` — осы көшіру басталғанға дейінгі толық Node.js + Detectra нұсқасы.
- `backup-current-version/` — одан бұрынғы сақталған нұсқа.
