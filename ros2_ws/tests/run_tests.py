"""OmniQuad brain test harness: sends every command in commands.csv (with its photo)
to Qwen, validates the reply exactly like brain_node does, and scores it.
Usage:  python run_tests.py [model]      (run from anywhere)"""
import csv, sys, statistics, time, pathlib
import yaml, cv2

TESTS = pathlib.Path(__file__).resolve().parent
WS = TESTS.parent
sys.path.insert(0, str(WS / "src" / "omniquad_brain"))
from omniquad_brain.vlm_client import VLMClient
from omniquad_brain.validator import validate

CFG = WS / "src" / "omniquad_bringup" / "config"
places_yaml = yaml.safe_load(open(CFG / "places.yaml"))
places, routes = places_yaml["places"], places_yaml.get("routes", {})
system = (open(WS / "src" / "omniquad_brain" / "prompts" / "system_prompt.txt").read()
          .replace("{SKILLS}", open(CFG / "skills.yaml").read())
          .replace("{PLACES}", ", ".join(places)).replace("{ROUTES}", ", ".join(routes)))
model = sys.argv[1] if len(sys.argv) > 1 else "qwen3-vl:4b-instruct"
vlm = VLMClient(model=model, timeout=60)

rows, out = list(csv.DictReader(open(TESTS / "commands.csv"))), []
missing = sorted({r["image"] for r in rows if r["image"] and not (TESTS / "images" / r["image"]).exists()})
if missing:
    sys.exit(f"Missing images in tests/images/: {', '.join(missing)}")

print(f"Model {model}: {len(rows)} commands\n")
for r in rows:
    img = cv2.imread(str(TESTS / "images" / r["image"])) if r["image"] else None
    try:
        user = f'Robot status: mode=wheels\nCommand: "{r["command"]}"'
        raw, secs = vlm.ask(system, user, img)
        plan, err = validate(raw, places, routes)
        if err:                                   # one retry with the error, same as brain_node
            raw, s2 = vlm.ask(system, f"{user}\nYour last reply was invalid: {err}. Reply again.", img)
            secs += s2
            plan, err = validate(raw, places, routes)
    except Exception as e:
        plan, err, secs, raw = None, str(e), 0, None
    got_skill = plan.plan[0].skill if plan else "INVALID"
    got_args = str(list(plan.plan[0].args.values())) if plan else ""
    want = r["expected_arg"].strip()
    if not want or not plan:
        arg_ok = plan is not None
    else:
        try:                               # numbers must match exactly (90 is not -90; 180 = -180)
            w = float(want)
            arg_ok = any(isinstance(v, (int, float)) and
                         (abs(v - w) < 1e-6 or (abs(w) == 180 and abs(abs(v) - 180) < 1e-6))
                         for v in plan.plan[0].args.values())
        except ValueError:                 # text: substring match (e.g. "library")
            arg_ok = want in got_args
    ok = got_skill == r["expected_skill"] and arg_ok
    out.append({**r, "got_skill": got_skill, "got_args": got_args, "valid": err is None,
                "correct": ok, "seconds": round(secs, 2), "error": err or "", "raw": str(raw)[:300]})
    print(f"{r['id']:>3} {'OK ' if ok else 'BAD'} {r['category']:7} {r['command'][:38]:38} "
          f"-> {got_skill} {got_args}   (want {r['expected_skill']} {r['expected_arg']})  {secs:.1f}s")
    if err:
        print(f"      error: {str(err)[:120]}  | raw: {str(raw)[:160]}")

(TESTS / "results").mkdir(exist_ok=True)
stamp = time.strftime("%Y%m%d_%H%M")
path = TESTS / "results" / f"results_{model.replace(':', '_')}_{stamp}.csv"
with open(path, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=out[0].keys()); w.writeheader(); w.writerows(out)

print("\n=== SUMMARY ===")
n = len(out)
print(f"accuracy: {sum(o['correct'] for o in out)}/{n}  ({100 * sum(o['correct'] for o in out) / n:.0f}%)")
print(f"valid plans: {sum(o['valid'] for o in out)}/{n}")
secs = [o["seconds"] for o in out if o["seconds"]]
if secs:
    print(f"latency: median {statistics.median(secs):.2f}s, max {max(secs):.2f}s")
for c in sorted({o["category"] for o in out}):
    sub = [o for o in out if o["category"] == c]
    print(f"  {c:8} {sum(o['correct'] for o in sub)}/{len(sub)}")
print(f"\nsaved: {path}")
