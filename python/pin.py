# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Keep a pinned copy of a kit in another repository, and check that nobody has changed it.

  python3 -I pin.py copy <kit checkout> <vendor folder> [--txt]
  python3 -I pin.py check <vendor folder> [--holds <kit>/<file>=<page file>,<page file>]

copy puts the files that the kit's kit.json lists into <vendor folder>/<kit name>/ and records the version, the commit
and every file's sha256 in <vendor folder>/VERSIONS.json. The checkout must be exactly as committed. A commit that isn't
the version's own tag is recorded as version+commit. --txt also keeps a .py.txt twin of every .py, for a page that
publishes its build tools where .py files aren't served.
check compares the folder with VERSIONS.json: changed, missing and extra files, and twins that differ. --holds also
checks that page files which carry their own copy of a kit file have it word for word. It prints a PROBLEM line for
each and exits 1.
A pinned file is never edited in place: change the kit, tag a new version, and copy that in."""
import argparse, hashlib, json, os, shutil, subprocess, sys

VERSIONS = "VERSIONS.json"


def _sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _same(a, b):
    return os.path.isfile(a) and os.path.isfile(b) and _sha(a) == _sha(b)


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _files(folder):
    """every file under folder, with / between the parts on every system"""
    out = []
    for d, dirs, names in os.walk(folder):
        dirs[:] = [x for x in dirs if x != "__pycache__"]
        out += [os.path.relpath(os.path.join(d, n), folder).replace(os.sep, "/") for n in names if n != ".DS_Store"]
    return sorted(out)


def _git(folder, *args):
    r = subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True)
    if r.returncode:
        raise ValueError("git %s: %s" % (" ".join(args), r.stderr.strip()))
    return r.stdout.strip()


def copy(kit, vendor, txt=False):
    """returns the kit's entry in VERSIONS.json"""
    if _git(kit, "status", "--porcelain"):
        raise ValueError("%s has changes that aren't committed. Pin a commit, so the copy can be found again" % kit)
    about = _load(os.path.join(kit, "kit.json"))
    name, listed = about["name"], about["files"]
    missing = [f for f in listed if not os.path.isfile(os.path.join(kit, f))]
    if missing:
        raise ValueError("kit.json lists files that aren't there: " + ", ".join(missing))
    path = os.path.join(vendor, VERSIONS)
    versions = _load(path) if os.path.exists(path) else {}
    target = os.path.join(vendor, name)
    if os.path.isdir(target):
        extra = [p for p in problems(vendor) if p[1] == name]
        if name in versions and extra:
            raise ValueError("the copy there now was changed by hand (%s %s). Move that change into the kit first" % (extra[0][0], extra[0][2]))
        shutil.rmtree(target)
    for f in listed:
        to = os.path.join(target, f)
        os.makedirs(os.path.dirname(to), exist_ok=True)
        shutil.copyfile(os.path.join(kit, f), to)
        if txt and f.endswith(".py"):
            shutil.copyfile(to, to + ".txt")
    commit, version = _git(kit, "rev-parse", "HEAD"), about["version"]
    if version not in _git(kit, "tag", "--points-at", "HEAD").split():
        version += "+" + commit[:7]
    versions[name] = {"version": version, "commit": commit, "repo": about["repo"],
                      "files": {f: _sha(os.path.join(target, f)) for f in _files(target)}}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(versions, f, indent=1, sort_keys=True)
        f.write("\n")
    return versions[name]


def problems(vendor):
    """[(what is wrong, kit, file)] for everything under the vendor folder"""
    versions, out = _load(os.path.join(vendor, VERSIONS)), []
    there = {}
    for f in _files(vendor):
        kit, _, rel = f.partition("/")
        if rel:
            there.setdefault(kit, set()).add(rel)
        elif f != VERSIONS:
            out.append(("not in VERSIONS.json:", f, ""))
    for kit in sorted(set(there) | set(versions)):
        pinned, found = versions.get(kit, {}).get("files", {}), there.get(kit, set())
        twins = any(f.endswith(".py.txt") for f in found | set(pinned))
        for f in sorted(found | set(pinned)):
            path = os.path.join(vendor, kit, f)
            if f not in found:
                out.append(("missing:", kit, f))
            elif f not in pinned and not (f.endswith(".py.txt") and _same(path, path[:-4])):   # a true twin is no news
                out.append(("not in VERSIONS.json:", kit, f))
            elif f in pinned and _sha(path) != pinned[f]:
                out.append(("changed since it was pinned:", kit, f))
            if twins and f.endswith(".py") and f in found and not _same(path, path + ".txt"):
                out.append(("differs from its .txt copy:", kit, f))
    return out


def check(vendor, holds=()):
    """every problem as a line of text. holds: [(kit file under the vendor folder, page file)]"""
    lines = [" ".join((what, "/".join(filter(None, (kit, f))))) for what, kit, f in problems(vendor)]
    for block, page in holds:
        try:
            with open(os.path.join(vendor, block), encoding="utf-8") as a, open(page, encoding="utf-8") as b:
                if a.read() not in b.read():
                    lines.append("%s doesn't hold %s word for word" % (page, block))
        except OSError as e:
            lines.append("can't check %s against %s: %s" % (page, block, e.strerror))
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description="Keep a pinned copy of a kit in another repository.")
    sub = ap.add_subparsers(dest="do", required=True)
    c = sub.add_parser("copy", help="copy a kit in and record what was copied")
    c.add_argument("kit")
    c.add_argument("vendor")
    c.add_argument("--txt", action="store_true", help="keep a .py.txt twin of every .py")
    k = sub.add_parser("check", help="is the copy as it was pinned?")
    k.add_argument("vendor")
    k.add_argument("--holds", action="append", default=[], metavar="KIT/FILE=PAGE,PAGE")
    a = ap.parse_args(argv)
    try:
        if a.do == "copy":
            e = copy(a.kit, a.vendor, a.txt)
            print("pinned %s %s (%s), %d files" % (_load(os.path.join(a.kit, "kit.json"))["name"], e["version"], e["commit"][:7], len(e["files"])))
            return
        holds = [(h.partition("=")[0], page) for h in a.holds for page in h.partition("=")[2].split(",")]
        lines = check(a.vendor, holds)
    except (OSError, ValueError, KeyError) as e:
        sys.exit("pin: %s" % (e if not isinstance(e, KeyError) else "kit.json has no %s" % e))
    for line in lines:
        print("PROBLEM vendor: " + line)
    print("vendor: %s" % ("%d problems" % len(lines) if lines else "ok"))
    sys.exit(1 if lines else 0)


if __name__ == "__main__":
    main()
