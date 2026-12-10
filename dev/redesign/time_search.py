# Times the search API function in-process against the seeded dev database.
# MALOJA_DATA_DIRECTORY=<dev data dir> MALOJA_SKIP_SETUP=yes uv run python <this file>
import statistics
import time

from maloja.apis import native_v1

queries = ["h", "ha", "han", "hana", "hana seo", "k", "ki", "kiln", "m", "ma", "mar", "e", "el", "elek", "夜", "윤", "the", "night"]
native_v1.search(query="warmup", max=5)
times = []
for q in queries:
	t0 = time.perf_counter()
	native_v1.search(query=q, max=5)
	times.append((time.perf_counter() - t0) * 1000)
print(f"{len(queries)} queries: median {statistics.median(times):.1f} ms, max {max(times):.1f} ms, all {[round(t, 1) for t in times]}")
