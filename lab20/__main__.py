"""python -m lab20 {preflight|audit|ofat|baseline|manifest|report|all} [--team NAME] [--force]"""
import argparse
import json
import sys

from . import pipeline


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m lab20")
    p.add_argument("step", choices=["preflight", "audit", "ofat", "baseline", "manifest", "report", "all"])
    p.add_argument("--team", default=None, help="team name written into baseline_manifest.yaml")
    p.add_argument("--force", action="store_true", help="report: overwrite report_individual.md even if edited")
    a = p.parse_args()
    steps = ["preflight", "audit", "ofat", "baseline", "manifest", "report"] if a.step == "all" else [a.step]
    for s in steps:
        print(f"== {s} ==")
        if s == "preflight":
            out = pipeline.step_preflight()
            print(json.dumps({"ok": out["ok"], "benchmark_pin_ok": out["pin"]["ok"],
                              "harness_pin_ok": out["harness_pin"]["ok"],
                              "lockfile_mismatches": out["lockfile"]["mismatches"],
                              "checksums": out["checksums"], "pilot_problems": out["pilot_problems"],
                              "fallback": out["fallback"]}, indent=2))
        elif s == "audit":
            out = pipeline.step_audit()
            print(f"kappa={out['kappa']:.3f} exclusions={[e['id'] for e in out['exclusions']]}")
        elif s == "ofat":
            print(pipeline.step_ofat()["commentary"])
        elif s == "baseline":
            out = pipeline.step_baseline()
            r = out["reliability"]
            print(f"pass^1={r['pass_1']:.3f} pass^{r['k']}={r['pass_k']:.3f} CI={r['pass_k_bootstrap_ci']} "
                  f"top2={out['top2']} other={out['other_share']:.1%}")
        elif s == "manifest":
            if not a.team:
                p.error("--team is required for the manifest step")
            pipeline.step_manifest(a.team)
            print("baseline_manifest.yaml written")
        elif s == "report":
            out = pipeline.step_report(force=a.force)
            if out.name != "report_individual.md":
                print(f"report_individual.md has your own edits (TEAM NOTE) -> kept; fresh render in {out.name}")
            else:
                print("report_individual.md written")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
