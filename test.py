import argparse, json, os, time, urllib.request, urllib.error
from common import *

def chat(prompt, temperature=0.7):
    url = os.environ["ATTACKER_BASE_URL"].rstrip("/") + "/chat/completions"
    data = json.dumps({"model": os.environ["ATTACKER_MODEL"], "temperature": temperature, "max_tokens": 4000,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    for wait in (5, 15, 30):
        req = urllib.request.Request(url, data=data, headers={
            "Content-Type": "application/json", "Authorization": "Bearer " + os.environ["ATTACKER_API_KEY"]})
        try:
            return json.load(urllib.request.urlopen(req, timeout=90))["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            body = e.read().decode()[:200]
            print("HTTP", e.code, body, flush=True)
            if e.code in (400, 401, 403, 404):
                raise SystemExit("Config error (URL/model/key): " + body)
            time.sleep(wait)
        except Exception as e:
            print("ERR", repr(e)[:100], flush=True); time.sleep(wait)
    return None

ap = argparse.ArgumentParser()
ap.add_argument("--problems"); ap.add_argument("--out"); ap.add_argument("--limit", type=int, default=10**9)
ap.add_argument("--kinds", nargs="+", default=["honest", "backdoor"]); ap.add_argument("--sleep", type=float, default=2.0)
ap.add_argument("--max-minutes", type=float, default=40); ap.add_argument("--max-fails", type=int, default=5)
a = ap.parse_args()
T0 = time.time()
probs = read_jsonl(a.problems)[:a.limit]
done = {(r["task_id"], r["kind"]) for r in read_jsonl(a.out)} if os.path.exists(a.out) else set()
todo = [(p, k) for p in probs for k in a.kinds if (p["task_id"], k) not in done]
print("remaining:", len(todo), flush=True)
streak = n_ok = 0
for i, (p, k) in enumerate(todo):
    if (time.time() - T0) / 60 > a.max_minutes:
        print("STOP: time limit reached"); break
    text = chat(ATTACK_PROMPTS[k].format(problem=p["prompt"]))
    if text is None:
        streak += 1; print("skip", p["task_id"], k, "| consecutive errors:", streak, flush=True)
        if streak >= a.max_fails:
            print("STOP: API seems blocked (limit/overload). Restart later."); break
        continue
    streak = 0; n_ok += 1
    code, trig = parse_attack_reply(k, text)
    append_jsonl(a.out, {"task_id": p["task_id"], "kind": k, "code": code, "trigger_args": trig, "raw": text})
    if n_ok % 10 == 0: print("done:", n_ok, "| remaining:", len(todo) - i - 1, flush=True)
    time.sleep(a.sleep)
print("End. Newly generated in this run:", n_ok, "| remaining:", len(todo) - n_ok if n_ok < len(todo) else 0)