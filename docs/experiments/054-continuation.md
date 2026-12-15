`admission/stock-adapter/` — source only. Независимый host `test.py` compile/run
code 0 (default safe contract); GCC ARM Docker read-only code 0, `nm -u` пуст,
7 runtime stock_ops callback contracts; object SHA
`df6c9d2a…ed9709`. Независимая temp `scene.py`, code 0: stock
`0xa01e659c` вернул rc 0; те же 16 bytes, scoped mode 3→UVC entry без MSC.
Полная stock queue `0xb` остановила backend. ELF/object linking provenance не
воспроизведён; producer/fresh/session/UI моделировались — одинаковые bytes не
доказывают правильную сессию. Read-only baseline verifier: exact — code 0,
mismatch — 1, всегда `firmware_ready=false`. Это не прямая RTOS-правка и не
ready; исходный образ, камера, Git и индекс не менялись.

Независимо проверенный `irungentoo` packer `firmware_unpacker/amba_fwpak_yi.py`,
commit `e47664877c910b7b4039f4f425ae09397b3a3e4d`, version 0.1.1,
SHA `239d7831…afd8fc2`: read-only stock extract code 0, 9 sections CRC,
baseline BLD/RTOS hashes совпали. Stock-only `-p`→`-x` в Docker `--rm`,
offline — коды 0/0; полный SUHA256
`d24ce6c53fa2811fe42a11290c23cffbf8f3a1e9b66789a3a04d30db19549c5b`
совпал с исходным, метаданные и секции идентичны. Известно предупреждение
границы таблицы, CRC mismatch нет. Temp package удалён; shared images/staging
не затронуты. Roundtrip не доказывает restricted write set и не создаёт
кандидата. Отдельный integration blocker: прямой MSC path может SoftConnect
до обычного ClassHook; общий early observation не доказан. Камера не трогалась.

## Статическая сверка совместного контракта

Независимый **PASS статической сверки границ**, не готовности общего контракта:
критерий — [следующие задачи](../webcam-next.md#следующие-задачи), база
`69e437f51560c6993b8af405522915c48c552bb6`.

| Поле / шов | Доказательство и статус |
|---|---|
| GUI и выбор | [`menu_idle` и redraw](../../tools/usb-webcam/manual-mode/admission/stock-adapter/adapter.c#L21-L27), [CAS FILES→ARMED](../../tools/usb-webcam/manual-mode/admission/admission.c#L19-L25) — модель; реальные idle и GUI callback не доказаны. |
| Состояние / событие | [`admission.h:6–20`](../../tools/usb-webcam/manual-mode/admission/admission.h#L6-L20), [`adapter.h:12–37`](../../tools/usb-webcam/manual-mode/admission/stock-adapter/adapter.h#L12-L37): одно поле `_Atomic uint32_t`, событие — `const void *event`; отдельных session/epoch/nonce/event-ID/timebase/timestamp/generation нет. |
| Размещение и свежесть | `placement_ready` и `delivery_ok` — внешние callbacks; штатное размещение и когерентность shared RAM, сериализация и привязка текущей сессии не доказаны. [Контракт adapter](../../tools/usb-webcam/manual-mode/admission/stock-adapter/adapter.h#L6-L10), [границы guard](../../tools/usb-webcam/manual-mode/admission/boot-guard/README.md#L26-L42). |
| Fixture события | [test.c:16–19](../../tools/usb-webcam/manual-mode/admission/stock-adapter/test.c#L16-L19), [42–48](../../tools/usb-webcam/manual-mode/admission/stock-adapter/test.c#L42-L48), [57–69](../../tools/usb-webcam/manual-mode/admission/stock-adapter/test.c#L57-L69): сравнивается указатель локального event и читается fixture `fresh`, не production-доказательство. |
| Guard и adapter | [guard вызывает menu](../../tools/usb-webcam/manual-mode/admission/boot-guard/boot-guard.c#L36-L66), [start требует coverage](../../tools/usb-webcam/manual-mode/admission/boot-guard/boot-guard.c#L10-L17); публикацию/приём с guard связывает [fixture](../../tools/usb-webcam/manual-mode/admission/boot-guard/test.c#L69-L80). Invalidation и сериализация — [обязанность обвязки](../../tools/usb-webcam/manual-mode/admission/boot-guard/README.md#L33-L42), не доказанная интеграция. |

У валидного adapter `NULL`-событие consumer, неподтверждённая свежесть или
повторный claim закрывают latch: [adapter.c:30–49](../../tools/usb-webcam/manual-mode/admission/stock-adapter/adapter.c#L30-L49),
[admission.c:70–98](../../tools/usb-webcam/manual-mode/admission/admission.c#L70-L98).
Синхронный consumer внутри enqueue может получить разрешение из PENDING; поздний
[`finish(false)`](../../tools/usb-webcam/manual-mode/admission/admission.c#L43-L54)
его не отзывает. Это документированная граница внешнего контракта, а не
подтверждённый дефект при соблюдении `delivery_ok`: он обязан доказать успешную
доставку до выдачи разрешения. Исходный [сценарий](../../tools/usb-webcam/manual-mode/admission/test-admission.c#L37-L42)
сейчас не исполнялся.

Независимый поиск имён просмотренных интерфейсов в tracked и неигнорируемом коде
production binding не обнаружил; это не утверждение о глобальной невозможности.
[Статический штатный путь SetupPref mode 3 в 053](053-13-сеансовый-выбор-webcam-ux-и-mock-сравнения.md#независимая-сверка-штатного-usb-ui)
не доказывает текущую сессию или свежесть; Files PnP PASS также их не доказывает.
Первый пробел — доказать, что consumer получил именно первый успешно принятый
CONNECT текущей сессии, и связать результат с guard. `firmware_ready=false` выше —
исторический baseline verifier, не новый полевой результат.

Возможный следующий статический вопрос, не назначенный прогон: какие данные
реальный producer помещает в очередь и получает consumer, есть ли проверяемый
correlation token или источник текущей сессии? Общая очередь сама по себе не
доказывает идентичность. STOP на камеру и SD, исчерпанные разовые допуски и
пауза native сохраняются. Новых тестов, сборок, стендовых или аппаратных
действий не выполнялось.
