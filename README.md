# llm-price-compare

![tests](https://github.com/Andrey2704/llm-price-compare/actions/workflows/tests.yml/badge.svg)
![python](https://img.shields.io/badge/python-3.9%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)

CLI без зависимостей для сравнения цен LLM API по проверяемому снимку с публичными ссылками на источники.

Программа не обращается в сеть. Она рассчитывает стоимость по `prices.json` (USD за 1M токенов; снимок проверен **2026-12-26**). У каждой строки есть ссылка на прайс провайдера. Перед оплатой сверяйте цену и условия на исходной странице: бесплатные квоты, кэширование, batch и дополнительные инструменты могут менять итоговый счёт.

## Возможности

- **`list`** — таблица моделей с сортировкой по входу, выходу, стоимости под ваш объём, контексту или имени
- **`top`** — самые дешёвые варианты под конкретный объём токенов
- **`cost`** — построчный расчёт стоимости одной модели с примечанием провайдера
- **`compare`** — несколько моделей бок о бок, включая итоговую стоимость
- **`validate`** — проверка структуры, чисел, дат, источников и возраста снимка; устаревшие данные завершаются с кодом 1
- **Экспорт** `--format json|csv` для `list` и `compare` — удобно для скриптов и таблиц
- **Фильтры** `--free`, `--provider`, `--query`

## Установка

Нужен только Python 3.9+.

```bash
# как утилиту в PATH
pipx install git+https://github.com/Andrey2704/llm-price-compare

# или из локальной копии
git clone https://github.com/Andrey2704/llm-price-compare
cd llm-price-compare
pip install -e .
```

Без установки тоже работает — достаточно `python llm_price_compare.py <команда>`.

## Быстрый старт

```bash
llm-price-compare list
```

```
Модель                         Провайдер                     Вход     Выход  Контекст      Итого
------------------------------------------------------------------------------------------------
openai/gpt-oss-20b             GroqCloud                     $0.17     $0.36  131K          $0.35  free-tier
gemini-3.1-flash-lite          Google AI Studio              $0.25     $1.50  1.05M         $1.00  free-tier
deepseek-flash                 DeepSeek API                  $0.30     $1.20  1.05M         $0.90
openai/gpt-oss-120b            GroqCloud                     $0.33     $0.71  131K          $0.69  free-tier
```

Колонка «Итого» считается для объёма по умолчанию — 1M входных и 0.5M выходных токенов. Меняется флагами `--in` / `--out`.

```bash
# топ-3 под свой объём
llm-price-compare top -n 3 --in 2000000 --out 1000000

# только бесплатные варианты
llm-price-compare list --free

# точная стоимость одной модели
llm-price-compare cost --model gemini-3.1-flash-lite --in 500000 --out 200000

# сравнение и выгрузка в CSV
llm-price-compare compare deepseek-flash openai/gpt-oss-20b --format csv > prices.csv

# проверка данных (в CI падает с кодом 1, если что-то не так)
llm-price-compare validate --max-age-days 30
```

## Команды

| Команда | Что делает | Ключевые флаги |
|---|---|---|
| `list` | таблица моделей | `--sort input\|output\|blended\|context\|name`, `--free`, `--provider`, `--query`, `--format` |
| `top` | самые дешёвые под объём | `-n`, `--in`, `--out`, `--free` |
| `cost` | стоимость одной модели | `--model`, `--in`, `--out`, `--format table\|json` |
| `compare` | сравнение 2+ моделей | позиционные id, `--format` |
| `validate` | проверка `prices.json`; возвращает 1, если снимок устарел | `--max-age-days` (по умолчанию 30) |

Общий флаг `--data PATH` подставляет другой файл цен — удобно для экспериментов и тестов.

## Формат данных

`prices.json` — снимок цен, а не прайс-лист в реальном времени:

```json
{
  "updated": "2026-12-26",
  "currency": "USD",
  "unit": "per 1M tokens",
  "models": [
    {
      "id": "deepseek-flash",
      "provider": "DeepSeek API",
      "input": 0.3,
      "output": 1.2,
      "context_tokens": 1048576,
      "free_tier": false,
      "note": "Пиковая цена; вне пиковых часов тариф вдвое ниже.",
      "source": "https://api-docs.deepseek.com/quick_start/pricing/"
    }
  ]
}
```

Обязательные поля: `id`, `provider`, `input`, `output`, `context_tokens`, `source`. `free_tier` и `note` — опциональные. `context_tokens` хранит точное число токенов, цены должны быть конечными неотрицательными числами, а `updated` — дата `YYYY-MM-DD` не в будущем.

## Проверенные источники

Цены в снимке сверяются вручную по официальным прайс-страницам. Для моделей на Groq указана цена GroqCloud, а не цена самостоятельного запуска модели. Это не live feed и не гарантия доступности бесплатной квоты.

- [DeepSeek API pricing](https://api-docs.deepseek.com/quick_start/pricing/)
- [Google Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing)
- [Groq supported models and pricing](https://console.groq.com/docs/models)

## Разработка

```bash
python -m unittest discover -s . -p "test_*.py" -v
```

Тесты используют только стандартную библиотеку Python. CI запускает их на Python 3.9, 3.11 и 3.13, проверяет стиль и выполняет строгую проверку свежести цен. Ежедневный запуск CI обнаруживает истёкший снимок даже без новых коммитов.

## Дорожная карта

- [ ] автоматическая сверка цен с публичными прайс-страницами провайдеров
- [ ] учёт кэширования промптов (cached input) и батч-скидок
- [ ] сравнение с учётом лимитов RPM/TPM, а не только цены за токен
- [ ] конвертация валют по курсу на дату снимка

## Лицензия

MIT — см. [LICENSE](LICENSE).
