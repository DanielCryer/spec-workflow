# Первый прогон: 20 минут

Цель — своими руками увидеть, как гейт ловит расхождение с кодом, и получить один `BLOCKED` от ревьюера. Ничего реального не трогаем: демо-репозиторий во временном каталоге.

Нужны: OpenCode с установленными разделами 2–3C из `INSTALL.md`, `git`, Python 3. Собирать демо-код не нужно: гейт читает исходники, а тесты запускает исполнитель, не гейт.

## 1. Демо-репозиторий кода

```sh
mkdir -p ~/projects/demo-calc/src ~/projects/demo-calc/tests
cd ~/projects/demo-calc
git init
```

`src/calc.hpp`:

```cpp
class Calculator
{
public:
    int Add(int a, int b);
};
```

`src/calc.cpp`:

```cpp
#include "calc.hpp"

int Calculator::Add(int a, int b)
{
    return a + b;
}
```

`tests/calc_test.cpp`:

```cpp
#include "calc.hpp"

TEST(Calc, Add)
{
    EXPECT_EQ(Calculator().Add(2, 3), 5);
}
```

```sh
git add -A && git commit -m "demo: calculator"
git rev-parse --short HEAD
```

Хеш из последней строки понадобится ниже — здесь он записан как `<hash>`.

## 2. Репозиторий спек

```sh
cp -r ~/src/spec-workflow/templates/specs-repo ~/projects/specs
cd ~/projects/specs && git init && git add -A && git commit -m "init specs"
rm -rf tasks/_example
mkdir -p tasks/demo-1
```

Windows: `setx SPECS_ROOT "$env:USERPROFILE\projects\specs"`, затем **перезапустить приложение** — сервис читает окружение при старте. Linux/macOS: `export SPECS_ROOT="$HOME/projects/specs"` в `~/.bashrc`/`~/.zshrc` и новый терминал.

## 3. Папка задачи

`tasks/demo-1/README.md`:

```markdown
---
task: DEMO-1
ids: [DEMO-1]
kind: problem
status: in-progress
repos: [demo-calc]
---

# Демо: сложение

## Скоуп

Проверить, что гейт сходится с кодом.
```

`tasks/demo-1/decisions.md`:

```markdown
# Решения

**Последняя ревизия:** 2026-11-03

## Действующие решения

- **D1** — вычисления отделены от ввода-вывода.

## D1. Вычисления отделены от ввода-вывода

- **Контекст:** демо, чтобы увидеть работу гейта.
- **Решение:** арифметика живёт в классе предметной области и не знает про ввод-вывод; пример — `Calculator`.
- **Альтернативы:** —
- **Последствия:** новые операции добавляются в тот же класс, а не в обработчик ввода.
- **Статус:** действует
- **Ссылки:** demo-calc@<hash>, `src/calc.cpp:3`
```

`tasks/demo-1/stages/calc/stage.md`:

```markdown
# Этап 1. Арифметика

**Эпик:** demo-1
**Код:** calc
**Статус:** in-progress

## Работы

- [x] Сложение в `Calculator`, тест `tests/calc_test.cpp`, коммит demo-calc@<hash>.
- [ ] Умножение в `Calculator`.
```

## 4. Гейт зелёный

```sh
python3 ~/src/spec-workflow/skills/spec-driven-development/scripts/spec_check.py \
  --spec ~/projects/specs/tasks/demo-1
```

Ожидаемо: `0 error(s), 0 warning(s)`.

## 5. Гейт красный

Поменяйте в `stages/calc/stage.md` имя класса на несуществующее:

```markdown
- [x] Сложение в `Calculatr`, тест `tests/calc_test.cpp`, коммит demo-calc@<hash>.
```

Тот же запуск теперь даёт:

```text
ERROR  symbols    stages/calc/stage.md:9  checked item names `Calculatr`, which is not in the code

1 error(s), 0 warning(s)
```

Это и есть смысл гейта: отмеченный пункт ссылается на то, чего в коде нет. Верните `Calculator` — снова ноль.

## 6. Один `BLOCKED` от ревьюера

Попросите агента:

> Найди субагента `code-checker` и проверь такой дифф по скиллу `spec-code-check`. Спека требует, чтобы тест проверял сложение.
>
> ```diff
> +TEST(Calc, Add)
> +{
> +    EXPECT_EQ(Calculator().Add(2, 3), Calculator().Add(2, 3));
> +}
> ```

Ожидаемая реакция — `BLOCKED` с находкой «тест проходит при пустой реализации». Это второй механизм: форма у гейта, смысл у ревьюера.

Если ревьюер ответил `PASS` или не смог загрузить скилл — установка раздела 3C неполная, вернитесь к `INSTALL.md`.

## 7. Дальше

- Сквозной пример настоящей задачи: [`walkthrough.md`](walkthrough.md).
- Почему всё так устроено: [`concept.md`](concept.md).
- Свой репозиторий спек: `templates/specs-repo/README.md`.
- Убрать за собой: `rm -rf ~/projects/demo-calc ~/projects/specs`.
