from openpyxl import load_workbook
from openpyxl.utils import get_column_letter as L
from apps.imports.supplies import read_grid, header_lookup, normalize

ws = load_workbook(r"test\test2.xlsx", data_only=True)["test2"]
grid = read_grid(ws)
lookup = header_lookup()

head_rows = [
    r for r, row in enumerate(grid[:30])
    if any(v is not None and lookup.get(normalize(v)) in ("op", "os") for v in row)
]
first, last = head_rows[0], max(head_rows)
cols = {"op": [], "os": []}
for c, v in enumerate(grid[first]):
    key = lookup.get(normalize(v)) if v is not None else None
    if key in cols:
        cols[key].append(c)

print("columnas OP:", [L(c + 1) for c in cols["op"]])
print("columnas OS:", [L(c + 1) for c in cols["os"]])
print("grupo de cada una:", {L(c + 1): grid[first - 1][c] for key in cols for c in cols[key]})

id_col = next(c for c, v in enumerate(grid[first]) if v is not None and lookup.get(normalize(v)) == "id")
for r in range(last + 1, min(last + 25, len(grid))):
    row = grid[r]
    if not any(v is not None for v in row):
        continue
    print("fila", r + 1, "ID", repr(row[id_col]))
    for key in ("op", "os"):
        print("   ", key, {L(c + 1): (str(row[c])[:30] if c < len(row) and row[c] is not None else None) for c in cols[key]})