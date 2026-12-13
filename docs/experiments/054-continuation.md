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
