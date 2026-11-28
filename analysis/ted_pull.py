"""Pull notices from the public TED search API (v3) with scroll pagination."""
import json, sys, time, urllib.request
API = "https://api.ted.europa.eu/v3/notices/search"
FIELDS = ["publication-number","publication-date","notice-type","buyer-name","buyer-identifier","buyer-country",
  "classification-cpv","winner-name","winner-identifier","BT-36-Lot","contract-duration-start-date-lot",
  "contract-duration-end-date-lot","renewal-maximum-lot","renewal-description-lot","BT-759-LotResult","BT-760-LotResult",
  "contract-conclusion-date","total-value","total-value-cur","framework-agreement-lot","notice-title","procedure-type"]
def pull(query, out, fields=FIELDS):
    tok, n = None, 0
    with open(out, "w") as f:
        while True:
            body = {"query": query, "fields": fields, "limit": 250, "paginationMode": "ITERATION"}
            if tok: body["iterationNextToken"] = tok
            for attempt in range(5):
                try:
                    req = urllib.request.Request(API, json.dumps(body).encode(), {"Content-Type": "application/json"})
                    d = json.load(urllib.request.urlopen(req, timeout=120)); break
                except Exception as e:
                    print("retry", attempt, e, file=sys.stderr); time.sleep(5 * (attempt + 1))
            else: raise SystemExit("failed")
            for x in d.get("notices", []):
                x.pop("links", None); f.write(json.dumps(x, ensure_ascii=False) + "\n"); n += 1
            tok = d.get("iterationNextToken")
            print(out, n, "/", d.get("totalNoticeCount"), file=sys.stderr)
            if not tok or not d.get("notices"): break
    return n
if __name__ == "__main__":
    pull(sys.argv[1], sys.argv[2])
