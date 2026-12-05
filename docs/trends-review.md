# Student evaluation worksheet

Each student writes 10 independent retrieval queries in their own words and records authorship before comparing lists. The existing 20-query fixture and its draft judgments are AI-generated and remain a CI regression gate. Preserve it separately from the student evaluation. Report the index and analysis IDs with review results.

| Student / query ID | Exact query and intent | Relevant canonical card or evidence ID | Grade 0–3 | Top five IDs per mode | Reason for judgment |
| --- | --- | --- | --- | --- | --- |
| | | | | | |

Use 0 for irrelevant, 1 for tangential, 2 for relevant and 3 for directly responsive. Compare keyword, vector and hybrid top-five results for each query. Pool and independently review their relevance judgments, reconcile disagreements with the original quotes, and record agreement and any unresolved judgments. Report MRR@5, nDCG@5 and observed coverage using the accepted labels. See the [M6 dataset workflow](knowledge-dataset.md).

| Student | Niche ID and source/date filters | Item, month or evidence ID | Judgment and reason | Follow-up |
| --- | --- | --- | --- | --- |
| | | | | |

Start with [the local M7 setup](../README.md#niche-analytics). From PowerShell, inspect a niche from inside the service container without forwarding credentials to the host command line.

```powershell
@'
import os
import httpx2

headers = {"Authorization": "Bearer " + os.environ["TRENDS_API_TOKEN"]}
with httpx2.Client(base_url="http://127.0.0.1:8000", headers=headers) as client:
    listing = client.get("/niches").raise_for_status().json()
    print(listing)
    niche = listing["niches"][0]["niche_id"]
    params = {"analysis_id": listing["analysis_id"], "scope_id": "student-review"}
    for route in ("", "/trends", "/gaps"):
        print(client.get(f"/niches/{niche}{route}", params=params).raise_for_status().json())
'@ | docker exec -i scd-phase2-trends-1 python -
```

To sample unresolved assignments from the local state file, run the following command with the same Compose project.

```powershell
@'
import json
import os
from pathlib import Path

data = json.loads(Path(os.environ["TRENDS_STATE_FILE"]).read_bytes())
for status in ("ambiguous", "outlier"):
    cards = [card for card in data["cards"] if card["membership"]["status"] == status]
    for card in cards[:5]:
        print(status, card["card_id"], card["name"], card["membership"], card["records"][0]["url"])
'@ | docker exec -i scd-phase2-trends-1 python -
```

1. Review representatives across small and large niches. Compare titles, terms and quotes with the niche scope. Sample unresolved assignments and record cases that should have a home or another label.
2. Select comparable and sparse months. Recount distinct card and record IDs from the pinned M6 export using UTC dates, check current-month handling and verify that npm updates never become publications. Compare the stated explanation with coverage and thresholds.
3. Use `GET /evidence/{evidence_id}` on M6 and check original quotes, URLs, canonical card IDs and independence groups. Record whether any repeated pain actually has unrelated sources on distinct products. Check abstention messages and document evidence that would change the conclusion.
4. Run `tests/smoke_trends.py` as shown in the handoff to check all live representative and exposed gap citations mechanically. Save manual findings separately with student and date.
