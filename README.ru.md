# WattWatch

[English](README.md) · **Русский**

Нативная офлайн-программа для Windows и Linux: мониторинг энергопотребления ПК, информация об оборудовании, история, расчёт стоимости электроэнергии в рублях.

## Установка без отдельного исполняемого файла (рекомендуется)

Установите Python 3.11+ из [python.org](https://www.python.org/downloads/); на Linux может понадобиться системный пакет Tk (например, python3-tk в Debian/Ubuntu). Если уже установлен [pipx](https://pipx.pypa.io/stable/installation/), достаточно одной команды установки (Windows и Linux):

```sh
pipx install https://github.com/l0s33r/wattwatch/releases/download/v0.3.0/wattwatch-0.3.0-py3-none-any.whl
wattwatch
```

Удаление `pipx uninstall wattwatch`; локальные данные сохраняются. Если pipx не установлен, откройте терминал и создайте отдельное окружение:

**Windows:**

```powershell
py -3 -m venv wattwatch-env
.\wattwatch-env\Scripts\python.exe -m pip install https://github.com/l0s33r/wattwatch/releases/download/v0.3.0/wattwatch-0.3.0-py3-none-any.whl
.\wattwatch-env\Scripts\python.exe -m wattwatch
```

**Linux:**

```sh
python3 -m venv wattwatch-env
./wattwatch-env/bin/python -m pip install https://github.com/l0s33r/wattwatch/releases/download/v0.3.0/wattwatch-0.3.0-py3-none-any.whl
./wattwatch-env/bin/python -m wattwatch
```

В следующий раз достаточно последней команды. Установка из стандартного wheel не требует запуска неизвестного WattWatch.exe. Для установки зависимостей нужен интернет; само приложение работает локально, без телеметрии. Пакет не размещён на PyPI. На странице [релиза](https://github.com/l0s33r/wattwatch/releases/latest) также есть исходный архив и контрольные суммы SHA256. Платный сертификат цифровой подписи не приобретался, отсутствие предупреждений любых антивирусов гарантировать нельзя.

При желании скачайте портативный ZIP Windows или tar.gz Linux со страницы релиза. Эти сборки не подписаны. Не отключайте защиту системы. Для удаления Python-версии закройте программу и удалите папку wattwatch-env. История хранится отдельно в %LOCALAPPDATA%\WattWatch или ~/.local/share/wattwatch; перед удалением истории экспортируйте CSV.

## Что внутри

[Скриншот реального демо Linux](https://github.com/l0s33r/wattwatch/releases/download/v0.3.0/demo-linux.png) · [Экран бюджета](https://github.com/l0s33r/wattwatch/releases/download/v0.3.0/demo-budget-linux.png) — синтетические данные, фактическая работа приложения в CI.

- Live: датчики отдельных компонентов, график ASCII, кВт⋅ч за сессию, сценарная стоимость.
- Hardware: процессор, GPU, ОЗУ, диски, материнская плата при наличии данных.
- Wall model: оценка полной мощности с ручными параметрами потребления и КПД БП. Это не измерение из розетки.
- Tariffs: российские тарифы с датой, категорией, источниками, ручной ценой и импортом JSON.
- History: SQLite, ежедневные интегралы, CSV, хранение истории 90 дней.
- Budget: расчёт кВт⋅ч и рублей за выбранное число дней из сценария работы, простоя и сна/выключения. Можно перенести наблюдаемую среднюю оценку мощности ПК в расчёт, не выдавая её за показания розетки.

5 руб./кВт⋅ч — условная ручная цена, а не официальный тариф. Тарифы зависят от региона, категории потребителя и даты. Без поддерживаемого датчика мощность недоступна, а не выдумана. RAPL может включать питание интегрированной GPU; пересекающиеся домены не суммируются автоматически. В Windows мощность CPU по умолчанию может быть недоступна, NVIDIA GPU может предоставлять измерения.

[Тарифы](docs/tariffs.md) · [Особенности измерений](docs/measurement.md)

В каталог добавлены тарифы Саратова на 2027 год для квартир без электроотопления (обычный тариф и электроплита, три диапазона, оба полугодия). Остальные записи проверяйте по дате действия и счёту.

## Проверка

```sh
python -m wattwatch --version
python -m wattwatch --snapshot --demo
python -m wattwatch --demo
```

Демо не читает данные оборудования и не записывает реальную историю. CI проверяет тесты, отдельную чистую установку из wheel и sdist, pipx, интерфейс Windows и Linux и распакованные портативные сборки. Реальные датчики конкретного ПК проверяются на его оборудовании.

[MIT](LICENSE) · [los33r](https://github.com/l0s33r)
