# Instrumentation consistency check

18 of 18 checks passed. Sources read back: 3 P&ID sheets (DXF), 18 loop sheets (DXF), instrument index (35 tags), I/O list (25 wired points + 3 node registers), PLC program (57 located variables), cell/iomap.py, cell/tags.py.

| Check | What is cross-checked | Items | Result |
|---|---|---|---|
| C01 | Instrument index: tags valid, unique, loop column matches the tag. | 35 | PASS |
| C02 | P&IDs -> index: every drawn bubble is in the index, and drawn only once. | 35 | PASS |
| C03 | Index -> P&IDs: every instrument is drawn on the sheet the index names. | 35 | PASS |
| C04 | Bubble symbol (plant / local panel / inside panel / PLC) matches the index location. | 67 | PASS |
| C05 | Equipment tags and line numbers drawn on their sheets; line list matches the drawings. | 17 | PASS |
| C06 | Interlock diamonds: each defined interlock drawn once, on its sheet; none undefined. | 4 | PASS |
| C07 | Loop sheets <-> index: each loop with wiring has a sheet showing exactly its members. | 18 | PASS |
| C08 | Loop sheet connection tables <-> I/O list: terminals, cables, card, tag and address agree. | 25 | PASS |
| C09 | I/O list <-> instrument index; no duplicate address, channel, terminal, pair or cable. | 25 | PASS |
| C10 | I/O list -> PLC program: each point declared AT the same address with the right type. | 28 | PASS |
| C11 | PLC program -> I/O list: no hardware I/O variable without an I/O list entry. | 28 | PASS |
| C12 | I/O list <-> remote I/O map used by the plant model and the HMI (cell/iomap.py). | 28 | PASS |
| C13 | HMI tags of each instrument exist in cell/tags.py and at the same %MW in the PLC program. | 24 | PASS |
| C14 | PLC function blocks named in the index exist; AI ranges = ST scaling = iomap full scale. | 3 | PASS |
| C15 | Alarm set, bits and trip class agree: plant.yaml, alarm list, cell/tags.py, PLC program. | 14 | PASS |
| C16 | Interlock terms in plant.yaml = terms of the ST expression; outputs really use them. | 4 | PASS |
| C17 | Committed lists, matrix and narrative equal a fresh build from plant.yaml and the PLC program. | 11 | PASS |
| C18 | Signal type, card, channel range and cable class agree for every I/O point. | 25 | PASS |
