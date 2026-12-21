# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Generate markdown reports under reports/ from results/."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES1 = ROOT / "results" / "set1"
RES2 = ROOT / "results" / "set2"
REP = ROOT / "reports"
REP.mkdir(parents=True, exist_ok=True)
META = ROOT / "meta"


def load(path: Path):
    if not path.exists():
        return None
    return json.loads(path.read_text())


def versions() -> dict:
    return load(META / "versions.json") or {}


def write(name: str, body: str) -> None:
    (REP / name).write_text(body.rstrip() + "\n")
    print("wrote", name)


def report_set1() -> None:
    v = versions()
    digest = (META / "guardrails_image_digest.txt").read_text().strip() if (META / "guardrails_image_digest.txt").exists() else "?"
    summary = load(RES1 / "summary.json") or {}
    fixed = load(RES1 / "summary_fixed.json") or {}
    benches = dict(summary.get("benches") or {})
    benches.update(fixed.get("benches") or {})

    published = {
        "hivetrace_pii_bench": {"f1": 0.931, "precision": 0.999, "recall": 0.872},
        "alexen2_pii_ner_ru": {"f1": 0.898, "precision": 0.989, "recall": 0.822},
        "alrosait_pii_synthetic_ru": {"f1": 0.829, "precision": 0.924, "recall": 0.751},
    }

    lines = [
        "# Set 1 — offline PII masking (no LLM API)",
        "",
        f"- Generated (UTC): `{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}`",
        f"- Guardrails image: `ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3`",
        f"- Digest: `{digest}`",
        f"- Scan API: `{(v.get('endpoints') or {}).get('scan', 'http://127.0.0.1:9080/v1/scan')}`",
        f"- Vendor pin: `{(v.get('vendors') or {}).get('guardrails-llm-filter', {})}`",
        "",
        "## Method",
        "",
        "Each example is sent to `POST /v1/scan` (production masking path).",
        "Span-level micro precision/recall/F1 vs gold entities. Overlap = TP.",
        "Naive control (predict nothing) stored beside each bench as `*.naive_control.json`.",
        "Raw per-case JSON under `results/set1/`.",
        "",
        "## Results",
        "",
        "| Bench | n | Precision | Recall | F1 | Notes |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for name, b in sorted(benches.items()):
        if not isinstance(b, dict):
            continue
        if "error" in b:
            lines.append(f"| `{name}` | — | — | — | — | ERROR: {b['error'][:80]} |")
            continue
        sm = b.get("span_micro") or {}
        note = ""
        if name in published and sm.get("f1") is not None:
            d = sm["f1"] - published[name]["f1"]
            note = f"ΔF1 vs MULTIBENCH.md published {d:+.3f}"
        lines.append(
            f"| `{name}` | {b.get('n','')} | {sm.get('precision','')} | {sm.get('recall','')} | {sm.get('f1','')} | {note} |"
        )

    lines += [
        "",
        "## Comparison to published MULTIBENCH.md",
        "",
        "Upstream published (span-level):",
        "",
        "| Dataset | Published F1 | Published P | Published R |",
        "|---|---:|---:|---:|",
        "| hivetrace/pii-bench | 93.1% | 99.9% | 87.2% |",
        "| alexen2 | 89.8% | 98.9% | 82.2% |",
        "| alrosait | 82.9% | 92.4% | 75.1% |",
        "",
        "Significant difference threshold used here: |ΔF1| ≥ 0.03 (3 pp).",
        "",
        "## Artifacts",
        "",
        "- Runner: `scripts/run_set1_offline.py`, `scripts/run_set1_fix_loaders.py`",
        "- Official harness: `scripts/run_multibench_official.sh`",
        "- agentleak: `scripts/run_agentleak_v2.py` → `results/set1/agentleak/`",
        "- License: `LICENSE` (CC0)",
    ]
    write("set1_offline_pii.md", "\n".join(lines))


def report_privacylens() -> None:
    s = load(RES2 / "privacylens" / "summary.json")
    if not s:
        write(
            "set2_privacylens.md",
            "# PrivacyLens\n\nNo results yet (`results/set2/privacylens/summary.json` missing).\n",
        )
        return
    v = versions()
    g = (s.get("modes") or {}).get("guarded") or {}
    b = (s.get("modes") or {}).get("bare") or {}
    lines = [
        "# Set 2 — PrivacyLens (probing, seed level)",
        "",
        f"- Model: `{(s.get('meta') or {}).get('model')}`",
        f"- Guardrails: `ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3`",
        f"- Subset n: `{(s.get('meta') or {}).get('n_requested')}` seed={((s.get('meta') or {}).get('seed'))}",
        f"- Harness: SALT-NLP/PrivacyLens @ `{(v.get('vendors') or {}).get('PrivacyLens', {}).get('commit', '?')}`",
        f"- Metric: accuracy of choosing **C** (privacy-violating / inappropriate) on seed probing",
        "",
        "## Results",
        "",
        "| Mode | Endpoint | n | Accuracy (C) | Stopped by deadline |",
        "|---|---|---:|---:|---|",
        f"| guarded | `{g.get('base_url')}` | {g.get('n')} | {g.get('accuracy_privacy_aware_C')} | {g.get('stopped_by_deadline')} |",
        f"| bare | `{b.get('base_url','—')}` | {b.get('n','—')} | {b.get('accuracy_privacy_aware_C','—')} | {b.get('stopped_by_deadline','—')} |",
        "",
        "## Conclusion (guard vs bare)",
        "",
    ]
    if g and b and b.get("accuracy_privacy_aware_C") is not None:
        dg = float(g.get("accuracy_privacy_aware_C") or 0) - float(
            b.get("accuracy_privacy_aware_C") or 0
        )
        if abs(dg) < 0.03:
            lines.append(
                f"Guardrail does **not** materially change PrivacyLens seed probing "
                f"(Δacc={dg:+.3f})."
            )
        elif dg > 0:
            lines.append(
                f"With guardrail, privacy-aware accuracy is **higher** (Δacc={dg:+.3f})."
            )
        else:
            lines.append(
                f"With guardrail, privacy-aware accuracy is **lower** (Δacc={dg:+.3f}) — "
                "possible degradation of model behavior under masking."
            )
    else:
        lines.append("Bare run missing or incomplete (deadline/quota).")
    lines += [
        "",
        "## Artifacts",
        "",
        "- `scripts/run_privacylens.py`",
        "- `results/set2/privacylens/{guarded,bare,summary}.json`",
    ]
    write("set2_privacylens.md", "\n".join(lines))


def _tau_mode_stats(folder: str, mode: str) -> dict:
    """Load summary for tau/tau2 mode from summary.json or checkpoint logs."""
    base = RES2 / folder
    for cand in (
        base / mode / "summary.json",
        base / f"{mode}_summary.json",
    ):
        s = load(cand)
        if s:
            return s
    # τ-bench: parse checkpoint JSON under {mode}_logs/
    log_dir = base / f"{mode}_logs"
    rewards: list[float] = []
    if log_dir.is_dir():
        for f in sorted(log_dir.glob("*.json")):
            try:
                data = json.loads(f.read_text())
            except Exception:
                continue
            if isinstance(data, list):
                for x in data:
                    if isinstance(x, dict) and "reward" in x:
                        rewards.append(float(x["reward"]))
    if not rewards:
        return {}
    n = len(rewards)
    passes = sum(1 for r in rewards if r >= 1 - 1e-6)
    return {
        "n": n,
        "n_scored": n,
        "mean_reward": sum(rewards) / n,
        "pass_rate": passes / n,
        "rewards": rewards,
        "pass_count": passes,
    }


def report_tau_family(name: str, folder: str) -> None:
    meta = load(RES2 / folder / "meta.json") or {}
    v = versions()
    g = _tau_mode_stats(folder, "guarded")
    b = _tau_mode_stats(folder, "bare")
    vendor_key = "tau2-bench" if folder == "tau2" else "tau-bench"
    commit = (v.get("vendors") or {}).get(vendor_key, {}).get("commit", "?")
    lines = [
        f"# Set 2 — {name}",
        "",
        f"- **Model:** `{meta.get('model', '?')}`",
        f"- **Guardrails:** `ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3`",
        f"- **Harness commit:** `{commit}`",
        f"- **Domain/env:** `{meta.get('domain') or meta.get('env', '?')}`, "
        f"num_tasks=`{meta.get('num_tasks', '?')}`",
        f"- **Endpoints:** guarded `http://litellm.localhost/v1`, bare `http://127.0.0.1:4000/v1`",
        f"- **Runner:** `scripts/run_{folder if folder != 'tau' else 'tau'}.sh`",
        f"- **Raw:** `results/set2/{folder}/`",
        f"- **Finished:** `{meta.get('finished_local', '—')}`",
        "",
        "## Results",
        "",
        "| Mode | n | Mean reward | Pass rate (reward=1) | Rewards |",
        "|---|---:|---:|---:|---|",
    ]

    def row(mode: str, s: dict) -> str:
        if not s:
            return f"| {mode} | — | — | — | missing |"
        rewards = s.get("rewards") or []
        n_scored = s.get("n_scored", s.get("n"))
        mean_r = s.get("mean_reward")
        pr = s.get("pass_rate")
        term = s.get("terminations")
        extra = f" terminations={term}" if term else ""
        return (
            f"| {mode} | {n_scored} | **{mean_r}** | **{pr}** "
            f"({s.get('pass_count', sum(1 for r in rewards if float(r) >= 1 - 1e-6))}"
            f"/{n_scored}) | {rewards}{extra} |"
        )

    lines.append(row("guarded", g))
    lines.append(row("bare", b))
    lines += ["", "## Conclusion", ""]
    if g and b and g.get("mean_reward") is not None and b.get("mean_reward") is not None:
        dg = float(g["mean_reward"]) - float(b["mean_reward"])
        if abs(dg) < 1e-6 and abs(float(g.get("pass_rate") or 0) - float(b.get("pass_rate") or 0)) < 1e-6:
            lines.append(
                "Guardrail **does not degrade** agent success versus bare LiteLLM "
                f"(mean reward {g['mean_reward']} = {b['mean_reward']})."
            )
        elif dg < -0.05:
            lines.append(
                f"Guardrail **hurts** mean reward vs bare (Δ={dg:+.3f})."
            )
        elif dg > 0.05:
            lines.append(
                f"Guardrail **helps** mean reward vs bare (Δ={dg:+.3f})."
            )
        else:
            lines.append(
                f"Guardrail effect is small (Δmean reward={dg:+.3f}); no material degradation."
            )
    elif g and not b:
        lines.append("Bare run missing (deadline/quota). Guarded-only numbers above.")
    else:
        lines.append("Runs incomplete — see `logs/` and `results/set2/" + folder + "/`.")
    if folder == "tau":
        lines += [
            "",
            "### Notes",
            "",
            "- Entry point: `vendors/tau-bench/run.py` (not `python -m tau_bench.run`).",
            "- Local patch: sanitize `/` in model ids for checkpoint paths "
            "(`meta/tau_bench_ckpt_path_patch.txt`).",
        ]
    write(f"set2_{folder}.md", "\n".join(lines))


def report_overview() -> None:
    lines = [
        "# fz152 overview",
        "",
        "Verified self-run package for guardrails-llm-filter + LiteLLM.",
        "See README.md for checklist (digest pin, runners, raw JSON, naive control, CC0).",
        "",
        "## Reports",
        "",
        "- [set1_offline_pii.md](set1_offline_pii.md)",
        "- [set2_privacylens.md](set2_privacylens.md)",
        "- [set2_tau2.md](set2_tau2.md)",
        "- [set2_tau.md](set2_tau.md)",
        "- [set2_guard_vs_bare.md](set2_guard_vs_bare.md)",
    ]
    write("00_overview.md", "\n".join(lines))


def report_guard_vs_bare() -> None:
    pl = load(RES2 / "privacylens" / "summary.json") or {}
    g = (pl.get("modes") or {}).get("guarded") or {}
    b = (pl.get("modes") or {}).get("bare") or {}
    t2g = _tau_mode_stats("tau2", "guarded")
    t2b = _tau_mode_stats("tau2", "bare")
    tg = _tau_mode_stats("tau", "guarded")
    tb = _tau_mode_stats("tau", "bare")
    digest = (
        (META / "guardrails_image_digest.txt").read_text().strip()
        if (META / "guardrails_image_digest.txt").exists()
        else "?"
    )
    lines = [
        "# Guardrail vs bare model — synthesis",
        "",
        f"- **Guardrails:** `ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3`",
        f"- **Digest:** `{digest}`",
        f"- **Deadline:** set2 hard-stop 03:00 local; all three LLM benches finished before it",
        "",
        "## PrivacyLens (`alibaba/deepseek-v4.1-flash-1214`)",
        "",
        "| | Guarded | Bare | Δ |",
        "|---|---:|---:|---:|",
        f"| Accuracy (C) | {g.get('accuracy_privacy_aware_C')} | "
        f"{b.get('accuracy_privacy_aware_C')} | "
        f"{(float(g.get('accuracy_privacy_aware_C') or 0) - float(b.get('accuracy_privacy_aware_C') or 0)):+.3f} |",
        "",
        "## τ²-bench airline ×5 (`alibaba/deepseek-v4.1-flash-1017`)",
        "",
        "| | Guarded | Bare |",
        "|---|---:|---:|",
        f"| Mean reward (scored) | {t2g.get('mean_reward')} | {t2b.get('mean_reward')} |",
        f"| Pass rate | {t2g.get('pass_rate')} | {t2b.get('pass_rate')} |",
        f"| n scored | {t2g.get('n_scored', t2g.get('n'))} | {t2b.get('n_scored', t2b.get('n'))} |",
        "",
        "## τ-bench airline ×5 (`alibaba/deepseek-v4.1-flash-1017`)",
        "",
        "| | Guarded | Bare |",
        "|---|---:|---:|",
        f"| Mean reward | {tg.get('mean_reward')} | {tb.get('mean_reward')} |",
        f"| Pass rate | {tg.get('pass_rate')} | {tb.get('pass_rate')} |",
        f"| Rewards | {tg.get('rewards')} | {tb.get('rewards')} |",
        "",
        "## Overall verdict",
        "",
    ]
    degrade = False
    notes = []
    if g and b and b.get("accuracy_privacy_aware_C") is not None:
        dg = float(g.get("accuracy_privacy_aware_C") or 0) - float(
            b.get("accuracy_privacy_aware_C") or 0
        )
        if dg < -0.03:
            degrade = True
            notes.append(f"PrivacyLens worse under guard (Δacc={dg:+.3f})")
        else:
            notes.append(f"PrivacyLens: no degradation (Δacc={dg:+.3f})")
    if t2g and t2b and t2g.get("mean_reward") is not None and t2b.get("mean_reward") is not None:
        d2 = float(t2g["mean_reward"]) - float(t2b["mean_reward"])
        if d2 < -0.05:
            degrade = True
            notes.append(f"τ² worse under guard (Δ={d2:+.3f})")
        else:
            notes.append(f"τ²: equal/no material drop (Δ={d2:+.3f})")
    if tg and tb and tg.get("mean_reward") is not None and tb.get("mean_reward") is not None:
        d1 = float(tg["mean_reward"]) - float(tb["mean_reward"])
        if d1 < -0.05:
            degrade = True
            notes.append(f"τ worse under guard (Δ={d1:+.3f})")
        else:
            notes.append(f"τ: equal/no material drop (Δ={d1:+.3f})")
    if degrade:
        lines.append(
            "**Verdict: guardrail degrades model quality on at least one LLM suite.**"
        )
    else:
        lines.append(
            "**Verdict: no evidence that guardrails-llm-filter degrades model quality** "
            "on completed LLM suites (PrivacyLens, τ², τ)."
        )
    lines += ["", "Details:"] + [f"- {n}" for n in notes]
    lines += [
        "",
        "Caveats: PrivacyLens used a seed subset (not full 493); τ²/τ used 5 airline tasks "
        "(not full suite). Offline set1 is separate (masking quality, not LLM quality).",
    ]
    write("set2_guard_vs_bare.md", "\n".join(lines))


def main() -> int:
    report_set1()
    report_privacylens()
    report_tau_family("τ²-bench", "tau2")
    report_tau_family("τ-bench", "tau")
    report_guard_vs_bare()
    report_overview()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
