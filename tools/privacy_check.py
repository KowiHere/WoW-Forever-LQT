#!/usr/bin/env python3
"""Blokuje commit, jeśli w dodawanych plikach są dane osobiste.

Sprawdza pliki przygotowane do commita (git diff --cached), a z argumentem --all wszystkie
śledzone pliki. Wykrywa:
  * adresy e-mail (poza adresami noreply GitHuba i Anthropic),
  * ścieżki z dysku Windows (np. C:\\...) i katalogi domowe,
  * folder konta Battle.net (np. 12345678#1),
  * zawartość pliku SavedVariables addonu (dane postaci),
  * własne wzorce z pliku .privacy-patterns.local (jeden regex na linię; plik nie trafia do repo).
Użycie: python3 tools/privacy_check.py [--all]
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True).stdout.strip())
CHECKS = [
    ("adres e-mail", re.compile(r"[A-Za-z0-9._%+-]+@(?!users\.noreply\.github\.com|anthropic\.com)[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")),
    ("ścieżka z dysku Windows", re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:\\\\?[A-Za-z0-9 _.()-]+")),
    ("katalog domowy", re.compile(r"(?:/Users/|/home/|C:\\\\?Users\\\\?)[A-Za-z0-9._-]+")),
    ("folder konta Battle.net", re.compile(r"\b\d{5,}#\d\b")),
    ("dane postaci (SavedVariables)", re.compile(r"^FQTSyncDB\s*=\s*\{", re.M)),
]
# Pliki, które z definicji opisują te wzorce (sam checker)
SKIP = {"tools/privacy_check.py"}


def local_patterns():
    f = ROOT / ".privacy-patterns.local"
    if not f.exists():
        return []
    out = []
    for line in f.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            out.append(("dane z .privacy-patterns.local", re.compile(line, re.I)))
    return out


def files(all_files):
    cmd = ["git", "ls-files"] if all_files else ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"]
    return [p for p in subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines() if p]


def content(path, all_files):
    if all_files:
        return (ROOT / path).read_bytes()
    return subprocess.run(["git", "show", f":{path}"], cwd=ROOT, capture_output=True, check=True).stdout


def main():
    all_files = "--all" in sys.argv
    checks = CHECKS + local_patterns()
    problems = []
    for path in files(all_files):
        if path in SKIP:
            continue
        if re.search(r"(^|/)(WTF|SavedVariables)(/|$)", path) or re.search(r"(wow-forever-postep-.*|WoWForeverLQT-tracker.*)\.json$", path):
            problems.append((path, "plik z danymi gry/postępu", path))
            continue
        try:
            text = content(path, all_files).decode("utf-8")
        except UnicodeDecodeError:
            continue  # pliki binarne
        for label, rx in checks:
            for m in rx.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                problems.append((f"{path}:{line}", label, m.group(0)[:60]))
    if problems:
        print("STOP – wykryto możliwe dane osobiste, commit zablokowany:\n")
        for where, label, sample in problems[:50]:
            print(f"  {where}: {label}: {sample!r}")
        print("\nUsuń je z pliku. Jeśli to fałszywy alarm, zmień zapis (np. <folder gry> zamiast prawdziwej ścieżki).")
        return 1
    print(f"privacy_check: OK ({'wszystkie pliki' if all_files else 'zmiany do commita'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
