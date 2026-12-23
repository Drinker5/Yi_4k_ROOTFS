# Сборки диагностики видео

Использовать SHA-256 **контейнера**. Один Build может обозначать разные файлы.
Сведения об установке основаны на сообщениях владельца. Readback отсутствует.
[Текущее состояние](../current-state.md) · [реестр правок](patches.md).

| Build | База | Что проверили |
|---|---|---|
| 2748r | psolyca 1.10.52 | [Исходный релиз](../build.md) и [поведение REC](../wiki/evidence/diag-2754r-prelock-status.md) |
| 2749r | производная 2748r | Установлена, [DirectShow не открыл граф](../experiments/089-install-2749r.md). |
| 2750d | 2749r | [Прототип двух попыток](../experiments/091-diagnostic-firmware-baseline.md), установка исключена. |
| 2749a | производная 2749r | [В пробе нет журнала](../../experiments/usb-mode/results/diag-text-append-offline-20261221.md). Суффикс нарушил чтение обновления. Владелец сообщил о возврате на 2748r. |
| 2751r | производная 2749r | [`uvcdiag`](../../experiments/usb-mode/results/diag-shell-command-offline-20261221.md): одна строка без USB. |
| 2752r | 2751r | [Серия `U`](../../experiments/usb-mode/results/diag-tick-u-2752r-offline-20261222.md) и [отдельные пробы Windows](../diagnostics/2752r-trials.md). |
| 2753r | 2752r | [Ранние метки](../../experiments/usb-mode/results/diag-early-markers-2753r-offline.md): вход REC49, нет sample. |
| 2754r | 2753r | [`V`](../../experiments/usb-mode/results/diag-rec49-outcome-2754r-trial.md): `LiveViewStop` вернул −1 до `localbusy`. |
| 2755r v1 | 2754r | [Исключена](../wiki/evidence/rec49-cold-2755r.md): пропущены шесть пар полей. Не устанавливалась. |
| 2755r v2 | 2754r | [Установлена](../../experiments/usb-mode/results/rec49-cold-2755r-v2-trial.md). `W`: проверка прошла, возврат start не записан, зависание. |
| 2756r | 2755r v2 | [Офлайн-кандидат](../../experiments/usb-mode/results/rec49-phase-2756r-offline.md), журнал X. Не установлен, допуска нет. |

## SHA-256 контейнеров

```text
2748r     d24ce6c53fa2811fe42a11290c23cffbf8f3a1e9b66789a3a04d30db19549c5b
2749r     b359b100831e3d888a87cd8afdbc333ab7eacd1404b8fc51a612c8f2c254a716
2750d     bd9482d932ab31b81ba2253c8919c64c1eb5e6257676f3e64137c3caaf65b5b1
2749a     26cdb3d50a08fba780c59e7d7554557639b00f8d1d052d04cd861df7ddb2fe85
2751r     072c2bb0f40a369f5e1ae43cc20b29ab992f1026cc554251766db37df29a4ccc
2752r     a7ec70465eb4931c6bfbd873f27d19f6944c3b3f90def786088cc54763c0b395
2753r     c8df39b055510387eba4b8d5cae51774516acabf4b2d7e0206457fa939342ff6
2754r     e9b546c2c2297bcbf25673da5bac81022a5137fc8f5317981c9c4c51bd8008da
2755r v1  2ff42196150dec4056e51b6bea7c63c88836bfdddba8591e85d8d2ccc09d959b
2755r v2  caccdb80ddfeb33238c30a547f07dcc914a8b7e197fa52b4aa391c41ce4f2b0a
2756r     e542e6bcfe9c39c5115162e2d399b6a99c03c2a958b4c0ca75df131fe0ab24d8
```

Для других производных 2749r см. [варианты размещения](../diagnostics/legacy-layouts.md).
Результат [080](../experiments/080-итог-проверки-памяти.md) применим только к конфигурации 429728b6.
Карточки содержат команды упаковки и распаковки. Крупные файлы хранятся локально
в `F:\TEMP\opencode\yi-preserved-20261219\`. Для двух 2755r хеши сверены
по `manifest.json` в `rec49-cold-2755r-package` и `rec49-cold-2755r-v2-package`.
